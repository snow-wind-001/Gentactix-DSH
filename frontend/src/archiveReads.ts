import { api, ApiError } from './api';
import { matchesArchive, parseResumeSelection } from './resumeSelection';
import type { ArchivalEventPreview, ArchivalParentReviewIndex, ArchivalReviewSourceIndex,
  FixedArchiveIdentity, HistoricalInitialSnapshot, HistoryReplay, Snapshot } from './types';

export const ARCHIVAL_READ_TIMEOUT = 8000;
export type ArchiveReadInvalidation = 'missing' | 'replaced';

export class InvalidSavedSnapshot extends Error {
  constructor() { super('无法读取此存档的已保存状态。'); }
}

function record(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : undefined;
}

function sameFrozenValue(left: unknown, right: unknown): boolean {
  if (left === right) return true;
  if (Array.isArray(left) || Array.isArray(right))
    return Array.isArray(left) && Array.isArray(right) && left.length === right.length &&
      left.every((value, i) => sameFrozenValue(value,right[i]));
  const a = record(left), b = record(right);
  if (!a || !b) return false;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every(key => Object.hasOwn(b,key) && sameFrozenValue(a[key],b[key]));
}

function archiveEntryMatches(payload: unknown, opened: HistoryReplay, cursor: number): boolean {
  const replay = record(payload);
  const event = record(replay?.event);
  if (!replay || replay.dataset_hash !== opened.dataset_hash || replay.cursor !== cursor ||
      replay.total !== opened.total || replay.version !== opened.version || replay.battle !== opened.battle ||
      !event || typeof event.event !== 'string' || typeof event.date_label !== 'string' ||
      typeof event.precision !== 'string' || !Array.isArray(event.sources) ||
      !Array.isArray(replay.forces) || !Array.isArray(replay.figures) || !Array.isArray(replay.geo_references)) return false;

  // The snapshot's frozen source owns the actual entry, including citations.
  // Matching an envelope and cursor does not make a different article correct.
  const frozen = opened.source_snapshot?.events[cursor];
  return !frozen || sameFrozenValue(event,frozen);
}

export function archivePreviewMatches(payload: unknown, opened: HistoryReplay, cursor: number): payload is ArchivalEventPreview {
  const value = record(payload);
  return value?.readonly === true && typeof value.committed_cursor === 'number' &&
    Number.isSafeInteger(value.committed_cursor) && value.committed_cursor >= 0 && value.committed_cursor < opened.total &&
    archiveEntryMatches(value.replay,opened,cursor);
}

export function archiveReviewSourcesMatch(payload: unknown, sid: string, opened: HistoryReplay,
  instance?: string): payload is ArchivalReviewSourceIndex {
  const value = archiveIndexForSession(payload,sid,opened.dataset_hash,instance);
  if (!value ||
      (value.archive_review_unavailable !== undefined && value.archive_review_unavailable !== true) ||
      !Array.isArray(value.entries) || value.entries.length > opened.total) return false;
  const seen = new Set<number>();
  for (const entry of value.entries) {
    const row = record(entry), cursor = row?.cursor;
    if (!row || typeof cursor !== 'number' || !Number.isSafeInteger(cursor) || cursor < 0 || cursor >= opened.total ||
        seen.has(cursor) || !Array.isArray(row.terms) || !row.terms.every(term => typeof term === 'string')) return false;
    seen.add(cursor);
  }
  return true;
}

function indexArchiveIdentity(value: Record<string, unknown>, digest: string) {
  const identity = record(value.archive_identity);
  return identity && typeof identity.instance === 'string' && /^[a-f0-9]{32}$/.test(identity.instance) &&
    identity.dataset_hash === digest ? identity.instance : undefined;
}

export function archivePreviewIdentityMatches(payload: ArchivalEventPreview, digest: string, instance?: string) {
  // A legacy backend can omit the field. An explicit null or malformed
  // registration does not establish that the preview belongs to this archive.
  if (payload.archive_identity === undefined) return true;
  const reported = indexArchiveIdentity(record(payload) ?? {},digest);
  return !!reported && (!instance || reported === instance);
}

export function confirmArchivePreviewInvalidation(payload: ArchivalEventPreview, sid: string, digest: string,
  instance: string | undefined, signal: AbortSignal) {
  const value = record(payload);
  return confirmArchiveReadInvalidation(sid,digest,instance,value && indexArchiveIdentity(value,digest),signal);
}

function archiveIndexForSession(payload: unknown, sid: string, digest: string, instance?: string) {
  const value = record(payload);
  if (!value || value.readonly !== true || value.dataset_hash !== digest ||
      (value.session_id !== undefined && value.session_id !== sid)) return undefined;
  const received = indexArchiveIdentity(value,digest);
  if ((instance && received !== instance) || (value.archive_identity != null && !received)) return undefined;
  return value;
}

export function confirmArchiveIndexInvalidation(payload: unknown, sid: string, digest: string,
  instance: string | undefined, signal: AbortSignal) {
  const value = archiveIndexForSession(payload,sid,digest);
  return confirmArchiveReadInvalidation(sid,digest,instance,value && indexArchiveIdentity(value,digest),signal);
}

async function confirmArchiveReadInvalidation(sid: string, digest: string, instance: string | undefined,
  reported: string | undefined, signal: AbortSignal): Promise<ArchiveReadInvalidation | undefined> {
  if (!instance || !reported || reported === instance) return;
  return confirmGuardedArchiveInvalidation(sid,digest,instance,signal);
}

export async function confirmGuardedArchiveInvalidation(sid: string, digest: string, instance: string,
  signal: AbortSignal): Promise<ArchiveReadInvalidation | undefined> {
  if (signal.aborted) return;
  // A successful body could have been routed to the wrong archive. Confirm
  // replacement through the lightweight, guarded position read before closing.
  try { await api.archivalPosition(sid,digest,signal,instance); }
  catch (error) { if (!signal.aborted) return readInvalidation(error,sid); }
}

export function archiveParentReviewsMatch(payload: unknown, sid: string, digest: string,
  initial: HistoricalInitialSnapshot, instance?: string): payload is ArchivalParentReviewIndex {
  const value = archiveIndexForSession(payload,sid,digest,instance);
  const entries = record(value?.entries);
  if (!value || !entries || value.parent_review_unavailable !== undefined ||
      ((value.definition_hash !== undefined || value.review_state_by_parent !== undefined) &&
        value.definition_hash !== initial.definition_hash)) return false;
  const units = new Set(initial.definition.units.map(unit=>unit.id));
  const states = record(value.review_state_by_parent);
  if (value.review_state_by_parent !== undefined && !states) return false;
  const text = (value: unknown): value is string => typeof value === 'string' && !!value.trim();
  const reference = (source: Record<string,unknown>, external = false) => {
    if (!text(source.source_id) || !text(source.locator) || !text(source.title) || typeof source.url !== 'string') return false;
    if (external) return text(source.url);
    const frozen = Object.hasOwn(initial.definition.sources,source.source_id) && initial.definition.sources[source.source_id];
    return !!frozen && source.title === frozen.title && source.url === frozen.url;
  };
  const expected = new Map<string, 'scope_reviewed' | 'source_uncertain'>();
  for (const [id, payload] of Object.entries(entries)) {
    const note = record(payload);
    if (!units.has(id) || !note || !reference(note) || !text(note.finding) ||
        (note.source_uncertain !== undefined && note.source_uncertain !== true)) return false;
    if (note.supplementary_evidence !== undefined && (!Array.isArray(note.supplementary_evidence) ||
        !note.supplementary_evidence.every(payload=>{
          const source = record(payload);
          return !!source && text(source.scope) && (source.external === undefined || source.external === true) &&
            (source.archive_document_id === undefined || text(source.archive_document_id)) && reference(source,source.external===true);
        }))) return false;
    expected.set(id,note.source_uncertain ? 'source_uncertain' : 'scope_reviewed');
  }
  return !states || Object.entries(states).every(([id,state])=>units.has(id) && state===(expected.get(id) ?? 'unreviewed')) &&
    [...expected.keys()].every(id=>Object.hasOwn(states,id));
}

export function savedArchiveFrameMatches(payload: unknown, opened: HistoryReplay, cursor: number) {
  if (!archiveEntryMatches(payload,opened,cursor)) return false;
  const frozen = opened.source_snapshot;
  // This is a full saved frame, not the small preview/position envelope.
  // Replacing the workspace with an incomplete source list removes its search and citations.
  return !frozen || sameFrozenValue(record(payload)?.source_snapshot,frozen);
}

export function requireSavedSnapshot(payload: unknown, sid: string): Snapshot {
  // An HTTP 200 alone is not a usable workspace. Check the fields that the
  // shell needs before replacing its selection or exposing the snapshot.
  const value = record(payload);
  if (!value || value.session_id !== sid || !record(value.war_state) ||
      typeof value.scenario !== 'string' || typeof value.time_step !== 'string' ||
      typeof value.turn_count !== 'number' || !Number.isSafeInteger(value.turn_count) || value.turn_count < 0 ||
      typeof record(value.adjudication)?.enabled !== 'boolean' || typeof record(value.rag)?.enabled !== 'boolean' ||
      !record(value.integrity) || !record(value.review) || !Array.isArray(value.history) ||
      !Array.isArray(value.chat_messages) || !Array.isArray(value.notices) ||
      (value.archive_identity != null && !parseResumeSelection({id:sid,archiveIdentity:value.archive_identity}))) {
    throw new InvalidSavedSnapshot();
  }
  return payload as Snapshot;
}

export async function readRecoverySnapshot(sid: string, expected: FixedArchiveIdentity | undefined,
  signal: AbortSignal): Promise<Snapshot> {
  const loaded = requireSavedSnapshot(await api.get(sid,signal),sid);
  signal.throwIfAborted();
  if (!expected || matchesArchive(expected,loaded.archive_identity)) return loaded;
  // A successful reply can come from another registration or from an older
  // endpoint that omitted the binding. Retry against the original selection.
  const guarded = requireSavedSnapshot(await api.openImportedSession(sid,expected,signal),sid);
  signal.throwIfAborted();
  if (!matchesArchive(expected,guarded.archive_identity)) throw new InvalidSavedSnapshot();
  return guarded;
}

export function isConfirmedMissingSession(reason: unknown, sid: string): boolean {
  if (!(reason instanceof ApiError) || reason.status !== 404 || reason.code !== 'saved_session_missing') return false;
  // Older implementations named the missing ID only in the standard text.
  // Never use that fallback if an explicit identity was sent but is invalid.
  return reason.sessionId === undefined ? reason.message === `会话不存在：${sid}` : reason.sessionId === sid;
}

export function readInvalidation(reason: unknown, sid: string): ArchiveReadInvalidation | undefined {
  if (!(reason instanceof ApiError)) return;
  if (isConfirmedMissingSession(reason,sid)) return 'missing';
  if (reason.status === 409 && reason.code === 'archive_identity_changed') return 'replaced';
}

