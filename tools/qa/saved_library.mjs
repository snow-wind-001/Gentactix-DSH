import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';
import {inflateSync} from 'node:zlib';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, engine, ids, long, short, out, baseline} = JSON.parse(raw);
assert([front, api].every(origin => /^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
assert(ids.every(id => /^[a-f0-9]{12}$/.test(id)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const width = 390;
const context = await browser.newContext({viewport:{width,height:844},acceptDownloads:true});
context.setDefaultTimeout(16000);
await context.route(url => ![front,api].includes(url.origin), route => route.abort());
const page = await context.newPage();
const panel = page.getByRole('tabpanel', {name:/已保存战局/});
const rows = panel.locator('[data-session-id]');
const row = id => panel.locator('[data-session-id="'+id+'"]');
const search = panel.getByRole('searchbox',{name:'搜索已保存战局'});
const clear = panel.getByRole('button',{name:'清除存档搜索',exact:true});
const writes = [], failures = [], batches = [];
const listing = api+'/api/sessions';
const start = Date.now();
const pause = !baseline;
let releasePolling;
const hold = new Promise(resolve => {releasePolling = resolve;});
let requested = 0;
page.on('pageerror', error => failures.push(error.message));
page.on('request', request => {
  if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
});
await page.route(listing, async route => {
  if (route.request().method() !== 'GET') return route.continue();
  if (++requested === 2 && pause) await hold;
  return route.continue();
});
page.on('response', async response => {
  if (response.url() !== listing || response.request().method() !== 'GET') return;
  if (!response.ok()) return failures.push('Saved library HTTP '+response.status());
  try {
    const body = await response.json();
    assert.deepEqual(body.startup_restore_errors, []);
    assert.deepEqual(body.checkpoint_issues, {});
    batches.push({count:body.sessions.length,remaining:body.remaining_restore_count,ms:Date.now()-start});
  } catch (error) {failures.push(String(error));}
});
const count = value => page.waitForFunction(value =>
  document.querySelectorAll('#launch-panel-recent [data-session-id]').length === value,value,{timeout:45000});
try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  const tab = page.getByRole('tab',{name:/已保存战局/});
  await page.getByRole('tab',{name:/战役资料库/}).press('End');
  await page.waitForFunction(()=>document.activeElement?.id==='launch-tab-recent');
  assert.equal(await tab.getAttribute('aria-selected'),'true');
  await rows.first().waitFor();
  assert(batches[0]?.remaining > 0 && batches[0]?.count > 0, 'Cold list was not restored in multiple batches');
  const firstRowMs = Date.now()-start;
  if (baseline) {
    await count(ids.length);
    assert.equal(await search.count(),0, 'Old build already has saved-library search');
    assert.deepEqual((await rows.evaluateAll(items => items.map(e=>e.dataset.sessionId))).sort(),[...ids].sort());
    await page.screenshot({path:path.join(out,'old-unfiltered-library.png')});
    assert.deepEqual(writes,[]);
    assert.deepEqual(failures,[]);
    console.log(JSON.stringify({engine,width,firstRowMs,batches,noLibrarySearch:true,rows:ids.length,writes:0,pageErrors:[]}));
  } else {
    await page.keyboard.press('Tab');
    assert(await search.evaluate(input=>input===document.activeElement),'Tab did not focus the saved search');
    // A query with no possible matches must not look final while the real second HTTP request is held.
    await search.fill('找不到的验收短语');
    await count(0);
    await panel.getByText(/当前已核验的存档中没有匹配项/).waitFor();
    const confirmedEmpty = panel.getByText('没有匹配的已保存战局。',{exact:true});
    assert.equal(await confirmedEmpty.count(),0);
    releasePolling();
    await confirmedEmpty.waitFor({timeout:45000});
    const allListedMs = Date.now()-start;
    assert(batches.some(batch=>batch.remaining===0 && batch.count===ids.length),'Full library did not reach the browser');
    await search.fill('受降总览　1.4.0');
    await count(36);
    assert(await row(short).isVisible());
    const listingRequestsBeforeFilter = requested;
    await search.fill('  '+long.toUpperCase()+'  ');
    await count(1);
    assert(await row(long).isVisible() && !await row(short).count(),'ID search selected a different archive');
    assert.equal(requested,listingRequestsBeforeFilter,'Local search requested another server scan');
    await page.screenshot({path:path.join(out,'matched-id.png')});
    await page.keyboard.press('Tab');
    assert(await clear.evaluate(button=>button===document.activeElement));
    await page.keyboard.press('Enter');
    await count(ids.length);
    assert(await search.evaluate(input=>input===document.activeElement && input.value===''),'Clear lost focus or left the filter active');
    assert.deepEqual((await rows.evaluateAll(items => items.map(e=>e.dataset.sessionId))).sort(),[...ids].sort());

    await search.fill(long);
    await count(1);
    const refresh = page.getByRole('button',{name:'刷新存档列表',exact:true});
    const refreshed = page.waitForResponse(r=>r.ok() && r.url()===listing && r.request().method()==='GET');
    await refresh.press('Enter');
    await refreshed;
    assert.equal(await search.inputValue(),long);
    await count(1);
    const saved = row(long);
    await saved.getByRole('button',{name:'删除战局 '+long,exact:true}).press('Enter');
    const dialog = page.getByRole('dialog',{name:'删除已保存战局'});
    await dialog.getByText(long,{exact:false}).first().waitFor();
    await dialog.getByRole('button',{name:'取消',exact:true}).press('Enter');
    await dialog.waitFor({state:'hidden'});
    await saved.getByRole('button',{name:/打开战局/}).press('Enter');
    const savedPosition = page.locator('.workspace-clock').getByText('史料事件 67',{exact:true});
    await savedPosition.waitFor();
    assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),long);
    const history = page.getByTestId('history-replay');
    if (!await history.isVisible()) await page.getByRole('tab',{name:'史料事件与来源',exact:true}).press('Enter');
    const figures = history.getByTestId('history-figures');
    const figureHeading = figures.locator(':scope > summary');
    await figureHeading.getByText(/关联统计（6 条）/).waitFor();
    await figureHeading.press('Enter');
    const allFigures = figures.getByRole('checkbox',{name:/显示全档统计/});
    await allFigures.press('Space');
    await figureHeading.getByText(/史料统计（12 条）/).waitFor();
    await allFigures.press('Space');
    await figureHeading.getByText(/关联统计（6 条）/).waitFor();
    await allFigures.press('Space');
    const related = figures.locator('.figure-list details').filter({
      has:page.locator('button.figure-document-button:not([style*="display: none"])'),
    }).first();
    await related.locator('summary').press('Enter');
    await related.getByRole('button',{name:'查看关联文书',exact:true}).press('Enter');
    await history.getByText('只读预览 · 第 3 条',{exact:true}).waitFor();
    assert(await savedPosition.isVisible());
    await history.getByRole('button',{name:'返回已保存位置',exact:true}).press('Enter');
    await history.getByText('只读预览 · 第 3 条',{exact:true}).waitFor({state:'hidden'});
    assert(await savedPosition.isVisible());
    const actions = page.getByRole('button',{name:'阅读操作',exact:true});
    if (await actions.getAttribute('aria-expanded') !== 'true') await actions.press('Enter');
    const [download, exportResponse] = await Promise.all([
      page.waitForEvent('download',{timeout:35000}),
      page.waitForResponse(r=>r.ok() && r.url().startsWith(listing+'/'+long+'/export?'),{timeout:35000}),
      page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导出紧凑史料存档',exact:true}).press('Enter'),
    ]);
    const backup = path.join(out,'library-selected-backup.json');
    await download.saveAs(backup);
    const bytes = readFileSync(backup);
    const headers = exportResponse.headers();
    assert.equal(createHash('sha256').update(bytes).digest('hex'),headers['x-gentactix-archive-sha256']);
    assert.equal(headers['x-gentactix-archive-identity'].split(':',1)[0],long);
    const payload = JSON.parse(bytes);
    assert(['gentactix-session-v2','gentactix-session-v3'].includes(payload.format));
    let item = payload.session;
    if (payload.format === 'gentactix-session-v3') {
      const wire = inflateSync(Buffer.from(payload.session_zlib,'base64'));
      assert.equal(createHash('sha256').update(wire).digest('hex'),payload.session_digest);
      item = JSON.parse(wire);
    }
    assert.equal(item.id,long);
    assert.equal(item.turn_count,66);
    assert.equal(item.war_state.history_replay.status,'completed');
    assert(!Object.hasOwn(item,'_local_archive_instance'));
    assert.deepEqual(writes,[]);
    assert.deepEqual(failures,[]);
    console.log(JSON.stringify({engine,width,firstRowMs,allListedMs,batches,rows:ids.length,titleAndVersionMatches:36,
      partialAndFinalEmptyDistinguished:true,idSearch:true,localFilter:true,clearRestoredFocus:true,
      filterSurvivedRefresh:true,cancelledDelete:true,openedEntry:67,linkedFigurePreviewPreservedEntry:true,
      backupIdMatches:true,writes:0,pageErrors:[]}));
  }
} catch (error) {
  console.error(JSON.stringify({batches,requested,writes,failures}));
  await page.screenshot({path:path.join(out,'failed.png'),timeout:3000}).catch(()=>{});
  throw error;
} finally {
  releasePolling();
  await context.close();
  await browser.close();
}
