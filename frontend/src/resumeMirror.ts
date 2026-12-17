import { parseResumeSelection, resumeId, type ResumeSelection } from './resumeSelection';
import { decodeWebResume, encodeWebResume, type ResumeRevision } from './webResumeRevision';

const scopedPrefix = 'gentactix-session-binding:';
const legacyKey = 'gentactix-session';
const legacyOwner = 'gentactix-session-backend';

function legacyCanBelongTo(storage: Storage, backend: string) {
  const owner = storage.getItem(legacyOwner);
  if (owner !== null) return owner === backend;
  // Older standalone profiles had just one unscoped id. Allow its migration
  // only when there isn't already a record tied to a different backend.
  for (let i = 0; i < storage.length; i++) {
    const key = storage.key(i);
    if (key?.startsWith(scopedPrefix) && key !== scopedPrefix + backend) return false;
  }
  return true;
}

function decodeScopedMirror(raw: string) {
  try { return decodeWebResume(JSON.parse(raw)); }
  catch { return undefined; }
}

export function readScopedResumeMirror(storage: Storage, backend: string) {
  const raw = storage.getItem(scopedPrefix + backend);
  return raw === null ? undefined : decodeScopedMirror(raw);
}

export function hasUnreadableResumeMirror(storage: Storage, backend: string): boolean {
  const raw = storage.getItem(scopedPrefix + backend);
  return raw !== null && decodeScopedMirror(raw) === undefined;
}

export function readResumeMirror(storage: Storage, backend: string): ResumeSelection | null {
  const raw = storage.getItem(scopedPrefix + backend);
  // An existing but damaged binding cannot authorize an ID-only restore.
  // The legacy ID omits the registration and may now identify a different file.
  if (raw !== null) return decodeScopedMirror(raw)?.selection ?? null;
  if (!legacyCanBelongTo(storage, backend)) return null;
  const id = parseResumeSelection(storage.getItem(legacyKey));
  return typeof id === 'string' ? id : null;
}

export function writeResumeMirror(storage: Storage, backend: string, selection: ResumeSelection | null,
  revision: ResumeRevision | null = null) {
  // One record per backend, including an explicit clear. The old ID is only
  // a compatibility mirror and cannot supersede a scoped record.
  storage.setItem(scopedPrefix + backend, JSON.stringify(encodeWebResume({selection,revision})));
  if (selection === null) {
    if (!legacyCanBelongTo(storage, backend)) return;
    storage.removeItem(legacyKey);
  } else {
    storage.setItem(legacyKey, resumeId(selection));
  }
  storage.setItem(legacyOwner, backend);
}
