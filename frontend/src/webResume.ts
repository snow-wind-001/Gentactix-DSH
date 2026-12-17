import { sameResumeSelection, type ResumeSelection } from './resumeSelection';
import { compareResumeRevision, decodeWebResume, encodeWebResume, latestWebResume,
  type ResumeRevision, type WebResumeRecord } from './webResumeRevision';

// Record the chosen registration, not the archive data or reading progress.
const database = 'gentactix-web-resume';
const storeName = 'active';
const storageBudgetMs = 1500;

function access<T>(mode: 'readonly' | 'readwrite',
  operation: (store: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  return new Promise(resolve => {
    let db: IDBDatabase | undefined;
    let transaction: IDBTransaction | undefined;
    let settled = false;
    const timer = setTimeout(() => {
      try { transaction?.abort(); } catch { /* It might have committed just before this timer. */ }
      finish();
    }, storageBudgetMs);
    function finish(value?: T) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      db?.close();
      resolve(value);
    }

    try {
      const opening = indexedDB.open(database, 1);
      opening.onupgradeneeded = () => opening.result.createObjectStore(storeName);
      opening.onblocked = opening.onerror = () => finish();
      opening.onsuccess = () => {
        db = opening.result;
        if (settled) { db.close(); return; }
        try {
          transaction = mode === 'readwrite'
            ? db.transaction(storeName, mode, {durability:'strict'})
            : db.transaction(storeName, mode);
          const request = operation(transaction.objectStore(storeName));
          transaction.oncomplete = () => finish(request.result);
          transaction.onabort = transaction.onerror = () => finish();
        } catch {
          finish();
        }
      };
    } catch {
      finish(); // Storage-restricted browsers can still use the existing mirror.
    }
  });
}

let pendingWrite = Promise.resolve();
export function saveWebResume(backend: string, record: WebResumeRecord): Promise<void> {
  // Preserve ordering if two user actions select or clear an archive quickly.
  pendingWrite = pendingWrite.then(async () => {
    await access('readwrite', store => {
      const read = store.get(backend);
      read.onsuccess = () => {
        if (latestWebResume(decodeWebResume(read.result), record) === record)
          store.put(encodeWebResume(record), backend);
      };
      return read;
    });
  });
  return pendingWrite;
}

export function clearWebResumeIfSelected(backend: string, selection: ResumeSelection,
  revision?: ResumeRevision | null): Promise<void> {
  pendingWrite = pendingWrite.then(async () => {
    // Both the comparison and the write must be in the same transaction.
    // Another tab might have already selected a different archive.
    await access('readwrite', store => {
      const read = store.get(backend);
      read.onsuccess = () => {
        const current = decodeWebResume(read.result);
        const order = compareResumeRevision(revision,current?.revision);
        if ((revision && order > 0) ||
            ((!revision || order === 0) && sameResumeSelection(current?.selection, selection))) {
          store.put(encodeWebResume({selection:null,revision:revision ?? current?.revision ?? null}), backend);
        }
      };
      return read;
    });
  });
  return pendingWrite;
}

export async function readWebResume(backend: string): Promise<WebResumeRecord | undefined> {
  return decodeWebResume(await access('readonly', store => store.get(backend)));
}
