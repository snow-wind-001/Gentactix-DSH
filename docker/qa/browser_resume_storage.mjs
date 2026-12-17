import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const [modulePath, raw] = process.argv.slice(2);
const { engine, origin, archives } = JSON.parse(raw);
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(origin));
assert(archives.length === 2 && archives.every(id => /^[a-f0-9]{12}$/.test(id)));
const [first, second] = archives;
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const scope = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const mirrorKey = `gentactix-session-binding:${origin}`;
const writes = [];
const errors = [];
scope.setDefaultTimeout(15000);
await scope.route(url => url.origin !== origin, route => route.abort());
scope.on('page', page => page.on('pageerror', error => errors.push(error.message)));
scope.on('request', request => {
  const url = new URL(request.url());
  if (url.origin === origin && url.pathname.startsWith('/api/') && !['GET', 'OPTIONS'].includes(request.method())) {
    writes.push([request.method(), url.pathname]);
  }
});

const savedTab = page => page.getByRole('tab', { name: /已保存战局/ });
const workbench = page => page.getByTestId('map-workbench');
const firstEntry = page => page.locator('.workspace-clock').getByText('史料事件 1', { exact: true });

async function expectStorage(page, durableId, mirrorId = durableId) {
  const value = await page.waitForFunction(async ({ origin, mirrorKey, durableId, mirrorId }) => {
    const durable = await new Promise((resolve, reject) => {
      const opening = indexedDB.open('gentactix-web-resume', 1);
      opening.onerror = () => reject(opening.error);
      opening.onsuccess = () => {
        const db = opening.result;
        try {
          const request = db.transaction('active', 'readonly').objectStore('active').get(origin);
          request.onsuccess = () => { db.close(); resolve(request.result); };
          request.onerror = () => { db.close(); reject(request.error); };
        } catch (error) {
          db.close();
          reject(error);
        }
      };
    });
    const mirror = JSON.parse(localStorage.getItem(mirrorKey));
    return durable?.selection?.id === durableId && mirror?.selection?.id === mirrorId && { durable, mirror };
  }, { origin, mirrorKey, durableId, mirrorId });
  const records = await value.jsonValue();
  for (const [name, id] of [['durable', durableId], ['mirror', mirrorId]]) {
    const record = records[name];
    assert.equal(record?.selection?.id, id, name);
    assert.match(record.selection.archiveIdentity.instance, /^[a-f0-9]{32}$/);
    assert(Number.isSafeInteger(record.revision.sequence) && record.revision.sequence > 0);
  }
  if (durableId === mirrorId) assert.deepEqual(records.durable, records.mirror);
  return records;
}

async function openSaved(page, id) {
  await savedTab(page).press('Enter');
  await page.locator(`[data-session-id="${id}"]`).getByRole('button', { name: /打开战局/ }).press('Enter');
  await firstEntry(page).waitFor();
}

async function returnToLibrary(page) {
  const action = page.getByRole('navigation', { name: '工作台菜单' }).getByRole('button', { name: '想定管理', exact: true });
  if (!await action.isVisible()) await page.getByTestId('top-controls').press('Enter');
  await action.press('Enter');
  await savedTab(page).waitFor();
}

async function autoRestore(page, id, navigate) {
  const opened = new Set();
  const recordOpen = request => {
    const url = new URL(request.url());
    const match = /^\/api\/sessions\/([a-f0-9]{12})$/.exec(url.pathname);
    if (request.method() === 'GET' && url.origin === origin && match) opened.add(match[1]);
  };
  page.on('request', recordOpen);
  const response = page.waitForResponse(value => new URL(value.url()).pathname === `/api/sessions/${id}` && value.ok());
  try {
    const [, selected] = await Promise.all([navigate(), response]);
    await firstEntry(page).waitFor();
    const restored = await selected.json();
    const records = await expectStorage(page, id);
    assert.equal(restored.settings.history_source_only, true);
    assert.deepEqual(records.durable.selection.archiveIdentity, restored.archive_identity);
    assert.deepEqual([...opened], [id]);
  } finally {
    page.off('request', recordOpen);
  }
}

try {
  const source = await scope.newPage();
  await source.goto(origin + '/');
  await source.waitForFunction(() => window.gentactix?.backendUrl === location.origin);
  assert(await source.evaluate(() => !window.gentactix.readResumeId && !window.gentactix.writeResumeId));
  await openSaved(source, first);
  await expectStorage(source, first);

  const other = await scope.newPage();
  await autoRestore(other, first, () => other.goto(origin + '/'));
  await returnToLibrary(other);
  await other.evaluate(() => {
    const original = IDBDatabase.prototype.transaction;
    IDBDatabase.prototype.transaction = function(stores, mode, ...options) {
      if (this.name === 'gentactix-web-resume' && mode === 'readwrite') throw new DOMException('QA write rejected', 'InvalidStateError');
      return original.call(this, stores, mode, ...options);
    };
  });
  await openSaved(other, second);
  const newerMirror = await expectStorage(other, first, second);
  assert(newerMirror.mirror.revision.sequence > newerMirror.durable.revision.sequence);
  await autoRestore(source, second, () => source.reload());

  // The reloaded document has no IndexedDB fault.
  await returnToLibrary(source);
  await source.evaluate(key => {
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = function(name, value) {
      if (this === localStorage && name === key) throw new DOMException('QA mirror write rejected', 'QuotaExceededError');
      return original.call(this, name, value);
    };
  }, mirrorKey);
  await openSaved(source, first);
  const newerDurable = await expectStorage(source, first, second);
  assert(newerDurable.durable.revision.sequence > newerDurable.mirror.revision.sequence);
  await autoRestore(other, first, () => other.reload());
  assert(await workbench(other).isVisible());
  assert.deepEqual(writes, []);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ engine, sameOrigin: true, ipcAbsent: true, newerMirrorUsed: true,
    newerIndexedDBUsed: true, healedBothStores: true, onlyChosenArchiveRead: true,
    tabs: 2, archiveWrites: writes.length, pageErrors: errors }));
} finally {
  await browser.close();
}
