type ReceiptKind = 'open' | 'import' | 'delete' | 'annotation';
interface TicketFormat<T> { parse: (value: unknown) => T | undefined; identity: (ticket: T) => string }

const prefix: Record<ReceiptKind, string> = {
  open: 'gentactix-archive-launch-fallback:',
  import: 'gentactix-archive-import-fallback:',
  delete: 'gentactix-archive-delete-fallback:',
  annotation: 'gentactix-archive-annotation-fallback:',
};
const pattern = (kind: ReceiptKind) => new RegExp(`(^#|&)gentactix-${kind}=([a-f0-9]{32})(?=&|$)`);
const key = (kind: ReceiptKind, backend: string, token: string) => `${prefix[kind]}${backend}:${token}`;

export function archiveReceiptFallback<T>(kind: ReceiptKind, {parse,identity}: TicketFormat<T>) {
  function read(browser: Window, backend: string) {
    const marker = pattern(kind).exec(browser.location.hash);
    if (!marker) return;
    const raw = browser.localStorage.getItem(key(kind,backend,marker[2]));
    if (raw !== null) return parse(JSON.parse(raw));
  }

  function save(browser: Window, backend: string, ticket: T) {
    const url = new URL(browser.location.href);
    const prior = pattern(kind).exec(url.hash);
    let previous: T | undefined;
    if (prior) {
      try { previous = read(browser,backend); }
      catch { /* This operation can replace an unreadable record of its own kind. */ }
      if (previous && identity(previous) === identity(ticket)) return true;
    }
    const token = Array.from(browser.crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2,'0')).join('');
    const storage = browser.localStorage, stored = key(kind,backend,token);
    const pointer = `gentactix-${kind}=${token}`;
    if (prior) url.hash = url.hash.replace(pattern(kind),`${prior[1]}${pointer}`);
    else url.hash += `${url.hash ? '&' : '#'}${pointer}`;
    // A fragment survives reload, but contains no archive ID, request ID, or file content.
    storage.setItem(stored,JSON.stringify(ticket));
    try {
      browser.history.replaceState(browser.history.state,'',url.href);
    } catch (reason) {
      storage.removeItem(stored);
      throw reason;
    }
    const recorded = read(browser,backend);
    if (!recorded || identity(recorded) !== identity(ticket)) return false;
    if (prior && previous) {
      try { storage.removeItem(key(kind,backend,prior[2])); }
      catch { /* The replaced record no longer has an active pointer. */ }
    }
    return true;
  }

  function clear(browser: Window, backend: string, expected: string) {
    const url = new URL(browser.location.href);
    const marker = pattern(kind).exec(url.hash);
    if (!marker) return;
    const recorded = read(browser,backend);
    if (!recorded || identity(recorded) !== expected) return;
    const rest = url.hash.slice(marker.index + marker[0].length);
    url.hash = url.hash.slice(0,marker.index) + (marker.index === 0 && rest.startsWith('&') ? '#' + rest.slice(1) : rest);
    browser.history.replaceState(browser.history.state,'',url.href);
    browser.localStorage.removeItem(key(kind,backend,marker[2]));
  }
  return {read,save,clear};
}
