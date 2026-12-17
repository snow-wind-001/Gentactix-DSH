import { resumeBackendAddress } from './api';
import { archiveReceiptFallback } from './archiveReceiptFallback';
import { compareResumeRevision, nextResumeRevision, type ResumeRevision } from './webResumeRevision';

export interface FixedImportTicket {
  session_id: string;
  request_id: string;
  dataset_hash: string;
  reader?: 'dsh'; // Existing three-field tickets belong to the fixed reader.
  revision?: ResumeRevision;
}

function parseRevision(raw: unknown): ResumeRevision | undefined {
  if (!raw || typeof raw !== 'object' || Object.keys(raw).length !== 2) return;
  const {sequence,tie} = raw as Partial<ResumeRevision>;
  if (Object.hasOwn(raw,'sequence') && typeof sequence === 'number' && Number.isSafeInteger(sequence) &&
      sequence > 0 && sequence < Number.MAX_SAFE_INTEGER && Object.hasOwn(raw,'tie') &&
      typeof tie === 'string' && /^[a-f0-9]{16}$/.test(tie)) return {sequence,tie};
}
function parseTicket(value: unknown): FixedImportTicket | undefined {
  if (typeof value !== 'object' || value === null) return;
  const {session_id,request_id,dataset_hash,reader,revision} = value as Partial<FixedImportTicket>;
  const hasReader = Object.hasOwn(value,'reader');
  const hasRevision = Object.hasOwn(value,'revision');
  const order = parseRevision(revision);
  if (Object.keys(value).length !== 3 + Number(hasReader) + Number(hasRevision) ||
      (hasReader && reader !== 'dsh') || (hasRevision && !order) ||
      !['session_id','request_id','dataset_hash'].every(name=>Object.hasOwn(value,name))) return;
  if (typeof session_id === 'string' && /^[a-f0-9]{12}$/.test(session_id) &&
      typeof request_id === 'string' && /^[a-f0-9]{32}$/.test(request_id) &&
      typeof dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(dataset_hash))
    return {session_id,request_id,dataset_hash,...(reader ? {reader} : {}),...(order ? {revision:order} : {})};
}

const key = 'gentactix-fixed-import:' + resumeBackendAddress;
const settledKey = 'gentactix-import-settled:' + resumeBackendAddress;
const identity = (ticket: FixedImportTicket) => `${ticket.session_id}:${ticket.request_id}`;
const fallback = archiveReceiptFallback<FixedImportTicket>('import',{parse:parseTicket,identity});
// Don't present a settled request again while the native marker is being
// removed. A delayed native read may still return that request after removal.
const retired = new Set<string>();
let nativeCopy: FixedImportTicket | undefined;
let latestSeen: ResumeRevision | undefined;
let settledThrough: ResumeRevision | undefined;
function readable<T>(read: () => T) {
  try { return read(); } catch { return undefined; }
}
function localTicket() {
  const raw = sessionStorage.getItem(key);
  return raw === null ? undefined : parseTicket(JSON.parse(raw));
}
function browserCopies() {
  return {tab:readable(localTicket), alternate:readable(() => fallback.read(window,resumeBackendAddress))};
}
function newer(a?: ResumeRevision,b?: ResumeRevision) {
  return compareResumeRevision(a,b) >= 0 ? a : b;
}
function settledRevision() {
  settledThrough = newer(settledThrough,readable(() => parseRevision(JSON.parse(sessionStorage.getItem(settledKey) ?? 'null'))));
  return settledThrough;
}
function observe(...copies: Array<FixedImportTicket | undefined>) {
  for (const copy of copies) latestSeen = newer(latestSeen,copy?.revision);
}

export async function readFixedImportTicket() {
  try {
    nativeCopy = parseTicket(await window.gentactix?.readPendingFixedImport?.());
  } catch { /* The renderer may still have a tab-scoped copy. */ }
  const {tab,alternate} = browserCopies();
  const settled = settledRevision();
  const copies = [nativeCopy,alternate,tab];
  observe(...copies);
  let latest: FixedImportTicket | undefined;
  for (const copy of copies) {
    if (!copy || retired.has(identity(copy)) || (settled && compareResumeRevision(copy.revision,settled) <= 0)) continue;
    // Pre-upgrade copies have no ordering metadata. Keep their prior
    // precedence until the next explicitly recorded request has a revision.
    if (!latest || compareResumeRevision(copy.revision,latest.revision) > 0) latest = copy;
  }
  return latest;
}

export async function saveFixedImportTicket(ticket: FixedImportTicket) {
  const {tab,alternate} = browserCopies();
  observe(nativeCopy,tab,alternate);
  const previous = [nativeCopy,tab,alternate].find(copy => copy && identity(copy) === identity(ticket));
  ticket.revision ??= previous?.revision ?? nextResumeRevision(newer(latestSeen,settledRevision()));
  observe(ticket);
  let browserRecorded = false, desktopRecorded = false;
  try { sessionStorage.setItem(key,JSON.stringify(ticket)); browserRecorded = true; }
  catch {
    try { browserRecorded = fallback.save(window,resumeBackendAddress,ticket); }
    catch { /* The desktop can still persist the request. */ }
  }
  try {
    desktopRecorded = await window.gentactix?.writePendingFixedImport?.(ticket) === true;
    if (desktopRecorded) nativeCopy = ticket;
  }
  catch { /* Use the browser record when available. */ }
  return browserRecorded || desktopRecorded;
}

export async function clearFixedImportTicket(ticket: FixedImportTicket) {
  const retiredId = identity(ticket);
  retired.add(retiredId);
  const {tab,alternate} = browserCopies();
  function obsolete(copy?: FixedImportTicket): copy is FixedImportTicket {
    return !!copy && (identity(copy) === retiredId ||
      (!!ticket.revision && compareResumeRevision(copy.revision,ticket.revision) < 0));
  }
  if (ticket.revision) {
    settledThrough = newer(settledRevision(),ticket.revision);
    // A later reload must not resurrect an older copy if one of the stores
    // refused its deletion. The tab marker stores ordering only, not an ID.
    try { sessionStorage.setItem(settledKey,JSON.stringify(settledThrough)); }
    catch { /* Other copies can still be cleared independently. */ }
  }
  if (obsolete(tab)) {
    retired.add(identity(tab));
    try { sessionStorage.removeItem(key); }
    catch { /* Check the native marker separately. */ }
  }
  if (obsolete(alternate)) {
    retired.add(identity(alternate));
    try { fallback.clear(window,resumeBackendAddress,identity(alternate)); }
    catch { /* A surviving browser marker only allows read-only reconciliation. */ }
  }
  const owned = obsolete(nativeCopy) ? nativeCopy : ticket;
  retired.add(identity(owned));
  try {
    if (await window.gentactix?.clearPendingFixedImport?.(owned.session_id,owned.request_id) &&
        nativeCopy && identity(nativeCopy) === identity(owned)) nativeCopy = undefined;
  }
  catch { /* A surviving browser marker only allows read-only reconciliation. */ }
}
