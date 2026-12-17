import { archiveReceiptFallback } from './archiveReceiptFallback';

type Receipt = {hash: string; id: string};
const isReceipt = (row: unknown): row is Receipt => {
  if (!row || typeof row !== 'object' || Object.keys(row).length !== 2) return false;
  const {hash,id} = row as Partial<Receipt>;
  return typeof hash === 'string' && /^[a-f0-9]{64}$/.test(hash) &&
    typeof id === 'string' && /^[a-f0-9]{32}$/.test(id);
};
const identity = (rows: Receipt[]) => rows.map(row => `${row.hash}:${row.id}`).sort().join(',');
const fallback = archiveReceiptFallback<Receipt[]>('annotation',{
  parse: value => Array.isArray(value) && value.every(isReceipt) ? value : undefined,
  identity,
});

export function readDocumentaryRetryId(backend: string, key: string | null, hash: string | null) {
  if (hash) {
    try {
      const id = fallback.read(window,backend)?.find(row => row.hash === hash)?.id;
      if (id) return id;
    } catch { /* The normal tab record can still be available. */ }
  }
  if (key) {
    try {
      const id = sessionStorage.getItem(key);
      if (id && /^[a-f0-9]{32}$/.test(id)) return id;
    } catch { /* The desktop can still have its own record. */ }
  }
}

export function storeDocumentaryRetryId(backend: string, key: string | null, hash: string | null, id: string) {
  if (!key) return false;
  try {
    if (sessionStorage.getItem(key) !== id) sessionStorage.setItem(key,id);
    return true;
  }
  catch {
    if (!hash) return false;
    try {
      const previous = fallback.read(window,backend) ?? [];
      return fallback.save(window,backend,[...previous.filter(row => row.hash !== hash),{hash,id}]);
    } catch { return false; }
  }
}

export function clearDocumentaryRetryId(backend: string, key: string | null, hash: string | null, id: string) {
  try {
    if (key && sessionStorage.getItem(key) === id) sessionStorage.removeItem(key);
  } catch { /* The browser backup and the desktop record are separate. */ }
  if (!hash) return;
  try {
    const previous = fallback.read(window,backend);
    if (!previous) return;
    const remaining = previous.filter(row => row.hash !== hash || row.id !== id);
    if (remaining.length === previous.length) return;
    if (remaining.length) fallback.save(window,backend,remaining);
    else fallback.clear(window,backend,identity(previous));
  } catch { /* A surviving token can still be checked against the archive. */ }
}
