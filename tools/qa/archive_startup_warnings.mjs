import assert from 'node:assert/strict';
import {rename} from 'node:fs/promises';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, debug, folder, store = path.join(folder, 'session_dir'), sid, pid, engine, files} = JSON.parse(raw);
const origins = new Set(debug ? [api] : [front, api]);
assert([...origins].every(origin => /^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
assert(!debug || (engine === 'chromium' && /^http:\/\/127\.0\.0\.1:\d+$/.test(debug)));
assert.deepEqual(files, ['adf000000bad.json', 'old-backup.json']);
const browserType = createRequire(import.meta.url)(modulePath)[engine];
const browser = debug ? await browserType.connectOverCDP(debug) : await browserType.launch();
try {
  const page = debug
    ? browser.contexts()[0]?.pages().find(candidate => candidate.url().startsWith('file://'))
    : await (await browser.newContext({viewport: {width: 390, height: 844}})).newPage();
  assert(page, 'No desktop renderer from the local package');
  if (debug) {
    assert.equal(await page.evaluate(() => window.gentactix?.backendUrl), api);
  } else {
    await page.route(url => !origins.has(url.origin), route => route.abort());
  }
  const errors = [], writes = [];
  let mainNavigations = 0;
  page.on('pageerror', error => errors.push(error.message));
  page.on('framenavigated', frame => { if (frame === page.mainFrame()) mainNavigations++; });
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET', 'OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  if (!debug) await page.goto(front + '/?backend=' + encodeURIComponent(api));
  await page.getByRole('tab', {name: /已保存战局/}).press('Enter');
  const original = page.locator(`[data-session-id="${sid}"]`);
  await original.waitFor();
  const warning = page.locator('details').filter({hasText: /本次启动有.*份存档未能恢复/});
  const refresh = page.getByRole('button', {name: '刷新存档列表', exact: true});
  const search = page.getByRole('searchbox', {name:'搜索已保存战局'});
  const searched = page.locator('.saved-filter .saved-filter-count').first();
  const unavailableNumber = files[0].slice(0,-5).toUpperCase();
  assert(/^[A-F0-9]{12}$/.test(unavailableNumber));
  await search.fill(unavailableNumber);
  await searched.getByText(/1 份编号匹配的存档暂无法读取/).waitFor();
  await warning.locator('summary').press('Enter');
  for (const file of files) await warning.getByText(file, {exact: true}).waitFor();
  const refreshAfterMoving = async file => {
    await rename(path.join(store, file), path.join(folder, 'quarantine', file));
    const [response] = await Promise.all([
      page.waitForResponse(value => value.url() === api + '/api/sessions' && value.status() === 200), refresh.press('Enter'),
    ]);
    await page.waitForFunction(() => document.activeElement?.textContent?.trim() === '刷新存档列表' &&
      document.activeElement.getAttribute('aria-disabled') === 'false');
    return await response.json();
  };
  const first = await refreshAfterMoving(files[0]);
  assert.deepEqual(first.startup_restore_errors, [files[1]]);
  await warning.getByText(files[1], {exact: true}).waitFor();
  assert.equal(await warning.getByText(files[0], {exact: true}).count(), 0);
  await page.screenshot({path: path.join(folder, 'one-warning-remains.png')});
  const last = await refreshAfterMoving(files[1]);
  assert.deepEqual(last.startup_restore_errors, []);
  assert.deepEqual(last.startup_restore_reasons, {});
  await warning.waitFor({state: 'detached'});
  assert.equal(await search.inputValue(),unavailableNumber);
  await searched.getByText('没有匹配的已保存战局。',{exact:true}).waitFor();
  await page.getByRole('button',{name:'清除存档搜索',exact:true}).press('Enter');
  await original.getByRole('button', {name: /打开战局/}).press('Enter');
  await page.locator('.workspace-clock').getByText('史料事件 2', {exact: true}).waitFor();
  assert.equal(await page.locator('.workspace-important-notices')
    .getByText(/战局检查点无法恢复/).count(), 0, 'Workspace repeated an already-cleared startup warning');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert.equal(health.build.pid, pid);
  assert.equal(mainNavigations, debug ? 0 : 1);
  assert.deepEqual(writes, []);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({engine, warnings: [2, 1, 0], unreadableSearchDistinguished:true, savedEntry: 2, sameBackend: true,
    refreshKeptFocus: true, staleWorkspaceWarnings: 0, pageReloads: 0, fileRenderer: Boolean(debug),
    writes: writes.length, pageErrors: errors}));
} finally {
  if (!debug) await browser.close();
}
// The lifecycle runner still owns the Electron process and closes its window.
if (debug) process.exit(0);
