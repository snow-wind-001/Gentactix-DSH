import type { FixedArchiveIdentity } from './types';

export type ResumeSelection = string | { id: string; archiveIdentity: FixedArchiveIdentity };

export function parseResumeSelection(value: unknown): ResumeSelection | null | undefined {
  if (value === null) return null;
  const validId = (id: unknown): id is string => typeof id === 'string' && /^[a-f0-9]{12}$/.test(id);
  if (validId(value)) return value;
  const record = value as { id?: unknown; archiveIdentity?: Partial<FixedArchiveIdentity> } | undefined;
  const identity = record?.archiveIdentity;
  if (!validId(record?.id) || typeof identity?.instance !== 'string' || !/^[a-f0-9]{32}$/.test(identity.instance) ||
      typeof identity.dataset_hash !== 'string' || !/^[a-f0-9]{64}$/.test(identity.dataset_hash)) return undefined;
  return {id:record.id,archiveIdentity:{instance:identity.instance,dataset_hash:identity.dataset_hash}};
}

export function resumeId(selection: ResumeSelection) {
  return typeof selection === 'string' ? selection : selection.id;
}

export function resumeSelectionFor(id: string, identity?: FixedArchiveIdentity | null): ResumeSelection {
  // Carry plain data through IndexedDB and desktop IPC, even from a reactive snapshot.
  return identity ? {id,archiveIdentity:{instance:identity.instance,dataset_hash:identity.dataset_hash}} : id;
}

export function matchesArchive(expected: FixedArchiveIdentity, actual?: FixedArchiveIdentity | null) {
  return expected.instance === actual?.instance && expected.dataset_hash === actual.dataset_hash;
}

export function sameResumeSelection(a: ResumeSelection | null | undefined, b: ResumeSelection) {
  if (!a) return false;
  if (typeof a === 'string' || typeof b === 'string') return a === b;
  return a.id === b.id && matchesArchive(a.archiveIdentity,b.archiveIdentity);
}
