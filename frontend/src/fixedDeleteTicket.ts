import { resumeBackendAddress } from './api';
import { archiveReceiptFallback } from './archiveReceiptFallback';
import type { SavedSession } from './savedSession';

export interface FixedDeleteTicket {
  session_id: string;
  instance: string;
  dataset_hash: string;
  label: string;
}

function isTicket(value: unknown): value is FixedDeleteTicket {
  if (typeof value !== 'object' || value === null || Object.keys(value).length !== 4) return false;
  const {session_id,instance,dataset_hash,label} = value as Partial<FixedDeleteTicket>;
  return typeof session_id === 'string' && /^[a-f0-9]{12}$/.test(session_id) &&
    typeof instance === 'string' && /^[a-f0-9]{32}$/.test(instance) &&
    typeof dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(dataset_hash) &&
    typeof label === 'string' && label.length <= 400;
}

export function fixedDeleteTicket(saved: SavedSession): FixedDeleteTicket | undefined {
  const identity = saved.archive_identity;
  if (!identity) return;
  const ticket = {session_id:saved.session_id,instance:identity.instance,dataset_hash:identity.dataset_hash,
    label:saved.scenario.slice(0,400)};
  if (isTicket(ticket)) return ticket;
}

export function rowForFixedDelete(ticket: FixedDeleteTicket): SavedSession {
  return {session_id:ticket.session_id,scenario:ticket.label,turn_count:0,
    archive_identity:{instance:ticket.instance,dataset_hash:ticket.dataset_hash}};
}

export function sameFixedDelete(a: FixedDeleteTicket, b: FixedDeleteTicket) {
  return a.session_id === b.session_id && a.instance === b.instance && a.dataset_hash === b.dataset_hash;
}

const key = 'gentactix-fixed-deletions:' + resumeBackendAddress;
const fallbackIdentity = (tickets: FixedDeleteTicket[]) => tickets.map(ticket =>
  `${ticket.session_id}:${ticket.instance}:${ticket.dataset_hash}`).sort().join(',');
const fallback = archiveReceiptFallback<FixedDeleteTicket[]>('delete',{
  parse: value => Array.isArray(value) && value.every(isTicket) ? value : undefined,
  identity: fallbackIdentity,
});
function localTickets() {
  const raw = sessionStorage.getItem(key);
  const tickets: unknown = raw ? JSON.parse(raw) : [];
  return Array.isArray(tickets) ? tickets.filter(isTicket) : [];
}
function updateLocal(next: (previous: FixedDeleteTicket[]) => FixedDeleteTicket[]) {
  try { sessionStorage.setItem(key,JSON.stringify(next(localTickets()))); }
  catch { return false; }
  return true;
}

export async function readFixedDeleteTickets() {
  let local: FixedDeleteTicket[] = [], browserFallback: FixedDeleteTicket[] = [], desktop: FixedDeleteTicket[] = [];
  try { local = localTickets(); }
  catch { /* Read the other stores independently. */ }
  try { browserFallback = fallback.read(window,resumeBackendAddress) ?? []; }
  catch { /* The normal browser or desktop copy can still be readable. */ }
  try {
    const saved = await window.gentactix?.readPendingFixedDeletes?.();
    if (Array.isArray(saved)) desktop = saved.filter(isTicket);
  } catch { /* Use the browser copies when available. */ }
  const combined: FixedDeleteTicket[] = [];
  for (const ticket of [...desktop,...local,...browserFallback]) {
    if (!combined.some(item => sameFixedDelete(item,ticket))) combined.push(ticket);
  }
  return combined;
}

export async function saveFixedDeleteTicket(ticket: FixedDeleteTicket) {
  const append = (previous: FixedDeleteTicket[]) => [...previous.filter(item => !sameFixedDelete(item,ticket)),ticket];
  let browserRecorded = updateLocal(append), desktopRecorded = false;
  if (!browserRecorded) {
    try {
      const previous = fallback.read(window,resumeBackendAddress) ?? [];
      browserRecorded = fallback.save(window,resumeBackendAddress,append(previous));
    } catch { /* The desktop can still persist the request. */ }
  }
  try { desktopRecorded = await window.gentactix?.writePendingFixedDelete?.(ticket) === true; }
  catch { /* Use the browser record when available. */ }
  return browserRecorded || desktopRecorded;
}

export async function clearFixedDeleteTicket(ticket: FixedDeleteTicket) {
  const remove = (previous: FixedDeleteTicket[]) => previous.filter(item => !sameFixedDelete(item,ticket));
  updateLocal(remove);
  try {
    const previous = fallback.read(window,resumeBackendAddress);
    if (previous) {
      const remaining = remove(previous);
      if (remaining.length !== previous.length) {
        if (remaining.length) fallback.save(window,resumeBackendAddress,remaining);
        else fallback.clear(window,resumeBackendAddress,fallbackIdentity(previous));
      }
    }
  } catch { /* A surviving browser marker only offers a read-only lookup. */ }
  try { await window.gentactix?.clearPendingFixedDelete?.(ticket); }
  catch { /* A surviving marker only offers a read-only lookup. */ }
}
