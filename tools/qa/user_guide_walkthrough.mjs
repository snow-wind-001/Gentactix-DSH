import assert from 'node:assert/strict';
import path from 'node:path';
import {createRequire} from 'node:module';

const [module, raw] = process.argv.slice(2);
const {engine, front, source, target, out, phase, sid: previous} = JSON.parse(raw);
const origins = [front, source, ...(target ? [target] : [])];
assert(origins.every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(module)[engine].launch();
const writes = [], errors = [];
let currentPage;
const button = (scope, name) => scope.getByRole('button', {name, exact: true});
const library = page => page.getByRole('tab', {name: /已保存战局/});
const savedSearch = page => page.getByRole('searchbox', {name:'搜索已保存战局',exact:true});
const entry = (page, number) => page.locator('.workspace-clock').getByText(`史料事件 ${number}`, {exact: true});
const row = (page, sid) => page.locator(`.saved-battle[data-session-id="${sid}"]`);
const menu = page => page.getByRole('navigation', {name:'工作台菜单'});
async function open(api) {
  const context = await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true});
  context.setDefaultTimeout(15000);
  await context.route(url => !origins.includes(url.origin), route => route.abort());
  const page = await context.newPage();
  currentPage = page;
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.origin === api && url.pathname.startsWith('/api/') && !['GET','OPTIONS'].includes(request.method()))
      writes.push({origin: api, method:request.method(), path:url.pathname});
  });
  await page.goto(front + '/?backend=' + encodeURIComponent(api));
  return page;
}
async function read(page, api, endpoint) {
  const response = await page.request.get(api + endpoint);
  assert(response.ok(), endpoint);
  return response.json();
}
async function gotoLibrary(page) {
  await openDrawer(page, '阅读操作');
  // The newly imported reader can still be checking an earlier operation.
  const manage = button(menu(page), '想定管理').and(page.locator('button:enabled'));
  await manage.press('Enter');
  await page.getByRole('navigation',{name:'应用菜单'}).waitFor();
  await library(page).press('Enter');
}
async function searchSavedId(page, sid) {
  await library(page).focus();
  await page.keyboard.press('Tab');
  const search = savedSearch(page);
  assert(await search.evaluate(input => input === document.activeElement), 'U06/U07 Tab did not reach the archive search');
  await search.fill(sid.toUpperCase());
  await search.press('Enter');
  await row(page,sid).waitFor();
}
async function findAndOpen(page, sid) {
  await library(page).press('Enter');
  await button(page, '刷新存档列表').waitFor();
  await searchSavedId(page, sid);
  await row(page, sid).getByRole('button', {name:/打开战局/}).press('Enter');
  await entry(page, 2).waitFor();
}
async function openDrawer(page, name) {
  const control = button(page, name);
  if (await control.getAttribute('aria-expanded') !== 'true') await control.press('Enter');
  await control.and(page.locator('[aria-expanded="true"]')).waitFor();
}

try {
  const reader = await open(source);
  if (phase === 'cold' || phase === 'target-cold') {
    assert(/^[0-9a-f]{12}$/.test(previous));
    await findAndOpen(reader, previous);
    assert.deepEqual(writes, []);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({U07:true, restoredEntry:2, foundArchiveByUppercaseId:true, writes:0, pageErrors:errors}));
  } else if (phase === 'target-cleanup') {
    assert(/^[0-9a-f]{12}$/.test(previous));
    const migrated = await open(target);
    await library(migrated).press('Enter');
    await searchSavedId(migrated, previous);
    await button(migrated, '清除存档搜索').press('Enter');
    assert.equal(await savedSearch(migrated).inputValue(), '');
    assert(await savedSearch(migrated).evaluate(input => input === document.activeElement));
    await savedSearch(migrated).fill(previous.toUpperCase());
    const remove = button(row(migrated, previous), `删除战局 ${previous}`);
    const deleting = migrated.getByRole('dialog', {name:'删除已保存战局'});
    await remove.press('Enter');
    await deleting.getByText(previous, {exact:false}).first().waitFor();
    await button(deleting, '取消').press('Enter');
    await deleting.waitFor({state:'hidden'});
    assert.equal((await read(migrated,target,'/api/sessions')).sessions.length, 1);
    assert.deepEqual(writes, []);
    await remove.press('Enter');
    await button(deleting, '确认删除').press('Enter');
    await row(migrated, previous).waitFor({state:'detached'});
    assert.equal((await read(migrated,target,'/api/sessions')).sessions.length, 0);
    await findAndOpen(reader, previous);
    assert.deepEqual(writes, [{origin:target, method:'DELETE', path:`/api/sessions/${previous}`}]);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({U06:true,U13:true, searchClearedAndFocused:true, cancelPreservedTarget:true,
      confirmedTargetDeleteOnly:true, sourceReopenedEntry:2, writes:1, pageErrors:errors}));
  } else {
    assert.equal(phase, 'manual');
    const initial = await read(reader,source,'/api/health');
    assert(!initial.harness_started && !initial.runtime.enabled && initial.session_count === 0);

    const search = reader.getByRole('textbox', {name:'搜索战役'});
    const catalog = reader.locator('.battle-list .battle-option');
    await search.fill('1945');
    await catalog.filter({hasText:'受降总览'}).waitFor();
    const asciiYear = await catalog.allTextContents();
    await search.fill('　１９４５　');
    assert.deepEqual(await catalog.allTextContents(),asciiYear,'U01 full-width years must find the same archives');
    assert.equal(await search.inputValue(),'　１９４５　');
    assert.deepEqual(writes,[]);
    await search.fill('万家岭');
    await reader.locator('.battle-option').first().press('Enter');
    await button(reader,'阅读固定史料').press('Enter');
    const executor = reader.getByLabel('执行方式',{exact:true});
    assert.equal(await executor.inputValue(),'source');
    const edition = reader.getByLabel('回溯史料版本',{exact:true});
    await reader.waitForFunction(() => !!document.getElementById('replay-source-version')?.value);
    const version = await edition.inputValue();
    const [reply] = await Promise.all([
      reader.waitForResponse(r => r.url() === source+'/api/sessions/fixed-launch' && r.request().method()==='POST'),
      button(reader,'进入回溯分析').press('Enter'),
    ]);
    assert(reply.ok());
    const {session_id:sid} = await reply.json();
    assert(/^[0-9a-f]{12}$/.test(sid));
    await entry(reader,1).waitFor();

    const advance = button(reader,'推进下一史料事件').and(reader.locator('button:enabled'));
    await advance.waitFor();
    await advance.press('Enter');
    await entry(reader,2).waitFor();
    const history = reader.getByTestId('history-replay');
    const rail = reader.getByRole('tab',{name:'史料事件与来源'});
    if (!await history.isVisible()) await rail.press('Enter');
    await history.getByText('查找史料条目',{exact:true}).press('Enter');
    const chosen = button(history,'查看第 5 条史料');
    await chosen.press('Enter');
    await history.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
    await entry(reader,2).waitFor();
    await button(history,'返回已保存位置').press('Enter');
    await history.getByText(/史料重现 · 2/).waitFor();

    await button(reader,'专注地图').press('Enter');
    const layers = button(reader,'地图图层');
    await layers.press('Enter');
    const offline = button(reader.getByTestId('top-panel'),'离线轮廓');
    if (await offline.getAttribute('aria-pressed') !== 'true') await offline.press('Enter');
    await reader.waitForFunction(() => [...document.querySelectorAll('button')].some(b =>
      b.textContent?.trim() === '离线轮廓' && b.getAttribute('aria-pressed') === 'true'));
    await layers.press('Enter');
    const full = button(reader,'展开全屏地图');
    await full.press('Enter');
    const exit = button(reader,'退出全屏地图');
    const fullscreen = await exit.waitFor({timeout:7000}).then(() => true, () => false);
    if (fullscreen) {
      await exit.press('Enter');
      await reader.waitForFunction(() => !document.fullscreenElement);
      await full.waitFor();
    }
    else await reader.getByText(/未能切换全屏|暂未切换全屏/).waitFor();
    await entry(reader,2).waitFor();

    // U05 exports the saved position even while a different entry is on screen.
    if (!await history.isVisible()) await rail.press('Enter');
    await history.waitFor();
    const finder = history.getByText('查找史料条目',{exact:true});
    if (!await chosen.isVisible()) await finder.press('Enter');
    await chosen.press('Enter');
    await history.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
    await entry(reader,2).waitFor();
    await openDrawer(reader, '阅读操作');
    const [download] = await Promise.all([
      reader.waitForEvent('download'), button(menu(reader),'导出紧凑史料存档').press('Enter'),
    ]);
    const backup = path.join(out, 'manual-backup.json');
    await download.saveAs(backup);
    const migrated = await open(target);
    const launcher = migrated.getByRole('navigation',{name:'应用菜单'});
    await button(launcher,'导入战局').press('Enter');
    const importing = migrated.getByRole('dialog',{name:'导入已保存战局'});
    await importing.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(backup);
    const preview = importing.getByRole('region',{name:'导入预览'});
    await preview.getByText(/第 2 条 \/ 共/).waitFor();
    await preview.getByText(sid,{exact:false}).waitFor();
    await preview.getByText(version,{exact:true}).waitFor();
    assert.equal((await read(migrated,target,'/api/sessions')).sessions.length,0);
    // U13 permits reviewing a backup, closing it, and selecting it again before any write.
    await button(importing,'取消').press('Enter');
    await importing.waitFor({state:'hidden'});
    assert.equal((await read(migrated,target,'/api/sessions')).sessions.length,0);
    await library(migrated).press('Enter');
    await savedSearch(migrated).fill(sid);
    await button(migrated,'刷新存档列表').waitFor();
    await row(migrated,sid).waitFor({state:'detached'});
    await button(launcher,'导入战局').press('Enter');
    assert(!await preview.isVisible());
    await importing.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(backup);
    await preview.getByText(/第 2 条 \/ 共/).waitFor();
    await preview.getByText(version,{exact:true}).waitFor();
    await preview.getByText(sid,{exact:false}).waitFor();
    await button(importing,'确认导入并打开').press('Enter');
    await entry(migrated,2).waitFor();

    await gotoLibrary(migrated);
    // U05 conflict must block the confirmation button but allow a safe exit.
    await button(launcher,'导入战局').press('Enter');
    await importing.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(backup);
    await importing.getByRole('alert').filter({hasText:'该 ID 已存在，不能导入'}).waitFor();
    assert(await button(importing,'确认导入并打开').isDisabled());
    await button(importing,'取消').press('Enter');
    await importing.waitFor({state:'hidden'});
    assert.equal((await read(migrated,target,'/api/sessions')).sessions.length,1);

    await button(launcher,'模型配置').press('Enter');
    const settings = migrated.getByRole('dialog',{name:'DSH · LLM配置'});
    const url = settings.getByLabel('API Base URL',{exact:true});
    const timeout = settings.getByLabel('超时（秒）',{exact:true});
    const save = button(settings,'保存配置');
    const configPath = '/api/llm/config';
    const submitSettings = async () => {
      const [reply] = await Promise.all([
        migrated.waitForResponse(r => r.url() === target + configPath && r.request().method() === 'PUT'),
        save.press('Enter'),
      ]);
      return reply.status();
    };
    await timeout.fill('69');
    const test = button(settings,'测试当前连接');
    assert(await test.isDisabled());
    assert.equal(await submitSettings(),200);
    await settings.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
    const configured = await read(migrated,target,configPath);
    assert.equal(configured.timeout_seconds,69);
    assert(!('api_key' in configured));
    const invalidAddress = 'http://127.0.0.1:0/v1';
    await url.fill(invalidAddress);
    await timeout.fill('70');
    assert(await test.isDisabled());
    assert.equal(await submitSettings(),422);
    await settings.getByRole('alert').filter({hasText:'端口须为1–65535'}).waitFor();
    assert.equal(await url.inputValue(),invalidAddress);
    assert.equal(await timeout.inputValue(),'70');
    assert.deepEqual(await read(migrated,target,configPath),configured);
    assert(await test.isDisabled());
    await url.fill(configured.base_url);
    assert.equal(await submitSettings(),200);
    await settings.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
    const corrected = await read(migrated,target,configPath);
    assert.equal(corrected.timeout_seconds,70);
    assert.notEqual(corrected.configuration_revision,configured.configuration_revision);
    await migrated.route(target + '/api/llm/test', route => route.fulfill({status:502,
      headers:{'access-control-allow-origin':front},json:{detail:'测试夹具：服务暂时无法连接'}}), {times:1});
    await test.press('Enter');
    await settings.getByRole('alert').filter({hasText:'服务暂时无法连接'}).waitFor();
    await button(settings,'完成').press('Enter');
    assert(!(await read(migrated,target,'/api/health')).harness_started);
    assert.deepEqual(writes.filter(w=>w.origin===source).map(w=>w.path),['/api/sessions/fixed-launch',`/api/sessions/${sid}/next`]);
    assert.deepEqual(writes.filter(w=>w.origin===target).map(({method,path})=>[method,path]),[
      ['POST','/api/sessions/import/preview'],['POST','/api/sessions/import/preview'],
      ['POST','/api/sessions/import'],['POST','/api/sessions/import/preview'],
      ['PUT',configPath],['PUT',configPath],['PUT',configPath],['POST','/api/llm/test'],
    ]);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({U01:true,U02:true,U03:true,U05:true,U08:true,fullWidthYearMatches:true,
      sid,version,fullscreen,localModelConfigSaved:true,invalidPortRejected:true,configurationUnchangedOnRejection:true,
      correctedDraftSaved:true,connectionFailureInjected:true,providerRequests:0,pageErrors:errors,
      exportedSavedEntryFromPreview:true,duplicateImportBlocked:true,previewCancelKeptTargetEmpty:true}));
  }
} catch (error) {
  if (currentPage) await currentPage.screenshot({path:path.join(out, `${phase}-failure.png`)}).catch(() => {});
  throw error;
} finally {
  await browser.close();
}
