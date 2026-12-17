import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createRequire} from 'node:module';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, a, b, importId, importIds, deleteId, folder, engine, baseline, storageLaunch, storageImport, storageDelete} = JSON.parse(raw);
const origins = new Set([front,api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const playwright = createRequire(import.meta.url)(modulePath);
const browser = await playwright[engine].launch();
const url = front+'/?backend='+api;
const sessions = api+'/api/sessions';
const checkpoint = sid => readFile(join(folder,'session_dir',sid+'.json'));

async function reloadAfterReaderPoll(page, sid) {
  // The reader intentionally polls while open. Wait for one completed read
  // from the selected archive so reload does not interrupt it mid-response.
  const poll = await page.waitForEvent('requestfinished', request =>
    request.method()==='GET' && request.url()===`${sessions}/${sid}/progress`);
  assert((await poll.response())?.ok());
  await page.reload({waitUntil:'domcontentloaded'});
}

async function reloadPendingReceipt(page, sid, verifyUnavailableHelper=false) {
  if (baseline) return reloadAfterReaderPoll(page,sid);
  const before = page.url();
  const mainAsset = endpoint => endpoint.origin===front && /^\/assets\/index-[^/]+\.(?:js|css)$/.test(endpoint.pathname);
  const blocked = [];
  const unavailable = async route => {
    blocked.push(new URL(route.request().url()).pathname);
    await route.fulfill({status:404,body:'QA: startup asset unavailable'});
  };
  await page.route(mainAsset,unavailable);
  const launch = page.getByTestId('startup-fallback').getByRole('link',{name:'重新载入页面',exact:true});
  try {
    await reloadAfterReaderPoll(page,sid);
    await launch.waitFor();
    assert(blocked.some(path=>path.endsWith('.js')) && blocked.some(path=>path.endsWith('.css')));
    assert.equal(page.url(),before);
    if (verifyUnavailableHelper) {
      const helper = endpoint => endpoint.origin===front && endpoint.pathname==='/startup-reload.js';
      await page.route(helper,route=>route.fulfill({status:404,body:'QA: reload helper unavailable'}));
      try {
        await page.reload({waitUntil:'domcontentloaded'});
        await page.getByTestId('startup-fallback').getByText(/可使用浏览器刷新/).waitFor();
        assert(!await launch.isVisible() && page.url()===before);
      } finally {
        await page.unroute(helper);
      }
      await page.reload({waitUntil:'domcontentloaded'});
      await launch.waitFor();
    }
  } finally {
    await page.unroute(mainAsset,unavailable);
  }
  await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),launch.press('Enter')]);
  await page.waitForLoadState('domcontentloaded');
  assert.equal(page.url(),before,'The startup recovery link must preserve the pending receipt and the full address');
  assert.equal(await page.evaluate(()=>performance.getEntriesByType('navigation')[0]?.type),'reload');
  return true;
}

async function workspace(storageFault = false, bothUnavailable = false) {
  const context = await browser.newContext({viewport:{width:1200,height:850}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  if (storageFault) await context.addInitScript(({origin,blockHistory,storageFault})=>{
    if (location.origin!==origin) return;
    for (const method of ['getItem','setItem','removeItem']) {
      const original=Storage.prototype[method];
      Storage.prototype[method]=function(key,...args) {
        const denied=storageFault==='import' ? key.startsWith('gentactix-fixed-import:') :
          storageFault==='delete' ? key.startsWith('gentactix-fixed-deletions:') :
          /^gentactix-(fixed|documentary)-launch:/.test(key);
        if (this===window.sessionStorage && denied)
          throw new DOMException('QA tab storage denied','SecurityError');
        return original.call(this,key,...args);
      };
    }
    if (blockHistory) {
      history.replaceState = () => {throw new DOMException('QA history state denied','SecurityError');};
    }
  },{origin:front,blockHistory:bothUnavailable,storageFault});
  const page = await context.newPage();
  const errors=[], writes=[];
  page.on('pageerror',e=>errors.push(storageFault ? {name:e.name,message:e.message,stack:e.stack?.slice(0,800)} : e.name));
  page.on('console',m=>{
    if (m.type()==='error' && /TypeError|\.enabled|rag is null/.test(m.text())) errors.push(m.text());
  });
  page.on('request',r=>{
    if (r.url().startsWith(sessions) && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  const selected = () => page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const ticket = kind => page.evaluate(({kind,api})=>JSON.parse(sessionStorage.getItem('gentactix-'+kind+':'+api)),{kind,api});
  const entry = n => page.locator('.workspace-clock').getByText(`史料事件 ${n}`,{exact:true});
  const nav = page.getByRole('navigation',{name:'工作台菜单'});
  const useMenu = async name => {
    if (!await nav.isVisible()) await page.getByTestId('top-controls').click();
    await nav.getByRole('button',{name,exact:true}).click();
  };
  const distort = (matcher, field, nested=false) => page.route(matcher,async route=>{
    const response = await route.fetch();
    assert(response.ok());
    const json = await response.json();
    const snapshot = nested ? json.snapshot : json;
    assert(snapshot[field] != null && snapshot.archive_identity);
    snapshot[field] = null;
    await route.fulfill({status:200,json,headers:{'Access-Control-Allow-Origin':front}});
  },{times:1});
  const healthy = r => r.status()===200;
  const loaded = predicate => page.waitForResponse(r=>healthy(r) && predicate(r));

  await page.goto(url);
  const recent = page.getByRole('tab',{name:/已保存战局/});
  const savedArchive = page.locator('[data-session-id="'+a+'"]').locator('.open-battle');
  await page.evaluate(() => {
    document.addEventListener('click', event => {
      const target = event.target instanceof Element ? event.target.closest('button,a') : null;
      document.documentElement.dataset.qaStartupClick = target?.id || target?.getAttribute('class') || '';
    }, {capture:true,once:true});
  });
  try {
    await recent.click();
    await savedArchive.click();
  } catch (cause) {
    const observed = await page.evaluate(id => {
      const tab=document.getElementById('launch-tab-recent');
      const panel=document.getElementById('launch-panel-recent');
      return {firstClick:document.documentElement.dataset.qaStartupClick || null,
              selected:tab?.getAttribute('aria-selected') ?? null, display:panel ? getComputedStyle(panel).display : null,
              archiveRowPresent:!!panel?.querySelector('[data-session-id="'+id+'"]'),
              active:document.activeElement?.id || document.activeElement?.tagName || null};
    }, a).catch(()=>null);
    await page.screenshot({path:join(folder,'saved-tab-startup-failed.png'),timeout:2500}).catch(()=>{});
    await context.close();
    throw new Error('Saved archive list did not open during fixture setup '+JSON.stringify(observed),{cause});
  }
  await entry(3).waitFor();
  assert.equal(await selected(),a);
  return {page,context,errors,writes,selected,ticket,entry,useMenu,distort,loaded};
}

async function imported() {
  const env = await workspace();
  const {page,context,errors,writes,selected,ticket,entry,useMenu,distort,loaded}=env;
  try {
    const address=sessions+'/'+importId;
    const saved=await page.request.get(address+'/export?compact=true');
    assert(saved.ok());
    const file={name:'public-document.json',mimeType:'application/json',buffer:await saved.body()};
    assert((await page.request.delete(address)).ok());
    await useMenu('导入战局');
    const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
    const confirm=dialog.getByTestId('import-confirm');
    const check=dialog.getByTestId('import-check-receipt');
    const error=dialog.getByTestId('import-error').filter({hasText:'战局已导入，暂时无法打开'});
    const snapshot=url=>url.origin===api && url.pathname==='/api/sessions/'+importId &&
      url.searchParams.has('expected_archive_instance');
    const waitRead=()=>loaded(r=>snapshot(new URL(r.url())));
    await dialog.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(file);
    await dialog.getByTestId('import-replay-details').waitFor();
    await distort(snapshot,'rag');
    await Promise.all([waitRead(),confirm.click()]);
    const bytes=await checkpoint(importId);
    if (baseline) {
      await dialog.waitFor({state:'hidden'});
      await page.waitForFunction(id=>localStorage.getItem('gentactix-session')===id,importId);
      assert(await ticket('fixed-import') && await entry(3).isVisible());
      return {closedWithoutOpening:true,replacedLastSelection:true};
    }
    await error.waitFor();
    assert.equal(await selected(),a);
    assert(await entry(3).isVisible() && (await ticket('fixed-import')).session_id===importId);
    assert.equal((await confirm.textContent()).trim(),'重试打开已导入战局');
    await page.waitForFunction(()=>document.activeElement===document.querySelector('[data-testid=import-confirm]'));

    await page.reload({waitUntil:'domcontentloaded'});
    await entry(3).waitFor();
    await useMenu('导入战局');
    await distort(snapshot,'chat_messages');
    await Promise.all([waitRead(),check.click()]);
    await error.waitFor();
    assert.equal(await selected(),a);
    assert((await checkpoint(importId)).equals(bytes));

    await confirm.click();
    await dialog.waitFor({state:'hidden'});
    await entry(2).waitFor();
    assert.equal(await selected(),importId);
    await page.waitForFunction(api=>!sessionStorage.getItem('gentactix-fixed-import:'+api),api);
    assert((await checkpoint(importId)).equals(bytes));
    assert.equal(writes.length,2); // one preview and one actual import
    assert.equal(writes.filter(r=>r.url()===sessions+'/import').length,1);
    assert.deepEqual(errors,[]);
    return {onlyOneImport:true,readOnlyAfterReload:true,originalPositionPreserved:true,checkpointUnchanged:true};
  } finally { await context.close(); }
}

async function launched(kind) {
  const {page,context,errors,writes,selected,ticket,entry,useMenu,distort,loaded}=await workspace();
  try {
    const path=sessions+'/'+kind;
    const check=page.getByTestId('fixed-launch-check');
    await chooseArchive(page,useMenu,kind);
    await distort(path,'rag');
    const [first]=await Promise.all([loaded(r=>r.url()===path),page.getByTestId('launch-start').click()]);
    const launchId=first.request().postDataJSON().launch_id;
    const sid=launchId.slice(0,12);
    const bytes=await checkpoint(sid);
    if (baseline) {
      await page.waitForFunction(id=>localStorage.getItem('gentactix-session')===id,sid);
      assert(!await check.isVisible() && !await entry(1).isVisible() && (await ticket(kind)).launch_id===launchId);
      return {hidRecoveryAction:true,replacedLastSelection:true};
    }

    await check.waitFor();
    assert.equal(await selected(),a);
    assert.equal((await ticket(kind)).launch_id,launchId);
    await page.reload({waitUntil:'domcontentloaded'});
    await check.waitFor();
    const status=path+'/'+launchId;
    await distort(status,'history',true);
    await Promise.all([loaded(r=>r.url()===status),check.click()]);
    await page.getByTestId('fixed-launch-feedback').filter({hasText:'暂时无法核对'}).waitFor();
    assert.equal(await selected(),a);
    assert((await checkpoint(sid)).equals(bytes));
    await check.click();
    await entry(1).waitFor();
    assert.equal(await selected(),sid);
    assert.equal(await ticket(kind),null);
    assert((await checkpoint(sid)).equals(bytes));
    assert.equal(writes.length,1);
    assert.equal(writes[0].url(),path);
    assert.deepEqual(errors,[]);
    return {onlyOneLaunch:true,readOnlyAfterReload:true,checkpointUnchanged:true};
  } finally { await context.close(); }
}

async function chooseArchive(page, useMenu, kind) {
  await useMenu('想定管理');
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().click();
  if (kind==='fixed-launch') {
    await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
  } else {
    await page.getByRole('button',{name:/继续配置/}).click();
    await page.locator('#draft-mode').selectOption('analysis');
    await page.getByTestId('execution-backend').selectOption('narrative');
  }
  await page.locator('#replay-source-version').selectOption('1.4.0');
}

async function launchWithoutTabStorage(kind) {
  const {page,context,errors,writes,selected,entry,useMenu}=await workspace(true);
  const path=sessions+'/'+kind;
  const check=page.getByTestId('fixed-launch-check');
  let launchId;
  try {
    await chooseArchive(page,useMenu,kind);
    await page.evaluate(()=>history.replaceState({independentMarker:'retained'},'','#classroom-guide'));
    await page.route(path,async route=>{
      launchId=route.request().postDataJSON().launch_id;
      assert((await route.fetch({maxRetries:0})).ok());
      await route.abort();
    },{times:1});
    await page.getByTestId('launch-start').click();
    await check.waitFor();
    const sid=launchId.slice(0,12);
    const bytes=await checkpoint(sid);
    if (!baseline) {
      const nav=await page.evaluate(()=>({hash:location.hash,state:history.state}));
      assert.match(nav.hash,/^#classroom-guide&gentactix-open=[a-f0-9]{32}$/);
      assert(!nav.hash.includes(sid));
      assert.deepEqual(nav.state,{independentMarker:'retained'});
    }
    const startupLinkPreservedReceipt = await reloadPendingReceipt(page,a,kind==='fixed-launch');
    if (baseline) {
      await entry(3).waitFor();
      assert(!await check.isVisible());
      await chooseArchive(page,useMenu,kind);
      const response=page.waitForResponse(r=>r.url()===path && r.request().method()==='POST');
      await page.getByTestId('launch-start').click();
      const duplicate=await response;
      assert(duplicate.ok());
      const second=duplicate.request().postDataJSON().launch_id;
      assert.notEqual(second,launchId);
      await entry(1).waitFor();
      assert.equal(await selected(),second.slice(0,12));
      assert((await checkpoint(sid)).equals(bytes));
      assert.equal(writes.length,2);
      return {lostRecovery:true,separateArchives:2,onlyOneLaunch:false};
    }
    await check.waitFor();
    assert.equal(await selected(),a);
    const read=page.waitForResponse(r=>r.url()===path+'/'+launchId && r.request().method()==='GET');
    await check.click();
    assert((await read).ok());
    await entry(1).waitFor();
    assert.equal(await selected(),sid);
    assert((await checkpoint(sid)).equals(bytes));
    await page.waitForFunction(()=>location.hash==='#classroom-guide' &&
      !Object.keys(localStorage).some(key=>key.startsWith('gentactix-archive-launch-fallback:')));
    await page.getByTestId('execution-kind').waitFor();
    await reloadAfterReaderPoll(page,sid);
    await entry(1).waitFor();
    assert.equal(await selected(),sid);
    assert(!await check.isVisible() && (await checkpoint(sid)).equals(bytes));
    assert.equal(writes.length,1);
    assert.deepEqual(errors,[]);
    return {onlyOneLaunch:true,readOnlyAfterReload:true,checkpointUnchanged:true,fallbackCleared:true,
      unrelatedNavigationPreserved:true,opaquePointer:true,startupLinkPreservedReceipt,
      ...(kind==='fixed-launch' && {noUnsafeLinkWithoutHelper:true}),providerFixture:kind==='documentary-launch'};
  } finally {await context.close();}
}

async function neitherStore() {
  const {page,context,errors,writes,selected,entry,useMenu}=await workspace(true,true);
  try {
    await chooseArchive(page,useMenu,'fixed-launch');
    await page.getByTestId('launch-start').click();
    await page.getByTestId('fixed-launch-feedback').filter({hasText:'未创建档案'}).waitFor();
    assert(await page.evaluate(()=>!Object.keys(localStorage).some(key=>key.startsWith('gentactix-archive-launch-fallback:'))));
    const beforeReload=await selected();
    await reloadAfterReaderPoll(page,a);
    await entry(3).waitFor();
    assert.equal(beforeReload,a);
    assert.equal(await selected(),a);
    assert.equal(writes.length,0);
    assert.deepEqual(errors,[]);
    return {noUnrecoverableLaunch:true,existingArchiveRestored:true};
  } finally {await context.close();}
}

async function importWithoutTabStorage(reader, noFallback = false) {
  const {page,context,errors,writes,selected,entry,useMenu}=await workspace('import',noFallback);
  const sid=importIds[reader];
  const address=sessions+'/'+sid;
  const post=sessions+'/import';
  const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
  const confirm=dialog.getByTestId('import-confirm');
  const check=dialog.getByTestId('import-check-receipt');
  const fileInput=dialog.getByLabel('战局 JSON 文件',{exact:true});
  try {
    const backup=await page.request.get(address+'/export?compact=true');
    assert(backup.ok());
    const file={name:'isolated-classroom-archive.json',mimeType:'application/json',buffer:await backup.body()};
    assert((await page.request.delete(address)).ok());
    await useMenu('导入战局');
    const unrelated='0123456789abcdef0123456789abcdef';
    if (!noFallback) {
      await page.evaluate(marker=>history.replaceState({independentMarker:'retained'},'',
        '#classroom-guide&gentactix-open='+marker),unrelated);
    }
    await fileInput.setInputFiles(file);
    await dialog.getByTestId('import-replay-details').waitFor();
    let requestId, restoredTurn;
    if (!noFallback) await page.route(post,async route=>{
      requestId=route.request().postDataJSON().import_request_id;
      const reply=await route.fetch({maxRetries:0});
      assert(reply.ok());
      const result=await reply.json();
      assert.equal(result.session_id,sid);
      restoredTurn=result.turn_count+1;
      await route.abort();
    },{times:1});
    await confirm.click();
    const importWrites=()=>writes.filter(r=>r.url()===post).length;
    if (noFallback) {
      await dialog.getByTestId('import-error').filter({hasText:'未提交导入'}).waitFor();
      assert(await confirm.isEnabled());
      assert.notEqual(await fileInput.inputValue(),'');
      assert.equal(await selected(),a);
      assert.equal(importWrites(),0);
      assert.equal((await page.request.get(address)).status(),404);
      assert.deepEqual(errors,[]);
      return {noUploadWithoutRecovery:true,fileSelectionPreserved:true,existingArchivePreserved:true};
    }
    await check.waitFor();
    const bytes=await checkpoint(sid);
    if (!baseline) {
      const state=await page.evaluate(()=>({fragment:location.hash,value:history.state}));
      assert.match(state.fragment,new RegExp('^#classroom-guide&gentactix-open='+unrelated+'&gentactix-import=[a-f0-9]{32}$'));
      assert(!state.fragment.includes(sid) && !state.fragment.includes(requestId));
      assert.deepEqual(state.value,{independentMarker:'retained'});
    }
    const startupLinkPreservedReceipt = await reloadPendingReceipt(page,a);
    await entry(3).waitFor();
    await useMenu('导入战局');
    if (baseline) {
      assert(!await check.isVisible() && await fileInput.isEnabled());
      assert.equal(await selected(),a);
      assert((await checkpoint(sid)).equals(bytes));
      assert.equal(importWrites(),1);
      return {committedArchiveExists:true,receiptCheckLost:true,dialogRequiresNewFileSelection:true};
    }
    await check.waitFor();
    assert.equal(await selected(),a);
    assert.equal(await fileInput.inputValue(),'');
    const lookup=page.waitForResponse(r=>r.url()===`${post}/receipts/${sid}/${requestId}` && r.request().method()==='GET');
    await check.click();
    assert((await lookup).ok());
    await dialog.waitFor({state:'hidden'});
    await entry(restoredTurn).waitFor();
    assert.equal(await selected(),sid);
    await page.waitForFunction(prefix=>location.hash===prefix &&
        !Object.keys(localStorage).some(key=>key.startsWith('gentactix-archive-import-fallback:')),
      '#classroom-guide&gentactix-open='+unrelated);
    assert((await checkpoint(sid)).equals(bytes));
    assert.equal(importWrites(),1);
    assert.deepEqual(errors,[]);
    return {onlyOneUpload:true,readOnlyAfterReload:true,checkpointUnchanged:true,clearedOwnRecoveryPointer:true,
      existingLocationPreserved:true,opaquePointer:true,startupLinkPreservedReceipt};
  } finally {await context.close();}
}

async function deleteWithoutTabStorage(noFallback=false) {
  const {page,context,errors,writes,selected,entry,useMenu}=await workspace('delete',noFallback);
  const tab=page.getByRole('tab',{name:/已保存战局/});
  const library=async()=>{await useMenu('想定管理');await tab.click();};
  const row=sid=>page.locator(`[data-session-id="${sid}"]`);
  const dialog=page.getByRole('dialog',{name:'删除已保存战局'});
  const confirm=dialog.getByRole('button',{name:'确认删除',exact:true});
  const status=dialog.getByRole('button',{name:'核对删除结果',exact:true});
  const tray=page.getByTestId('pending-fixed-deletions');
  const target=sid=>tray.getByRole('button',{name:`核对 ${sid}`,exact:true});
  const count=()=>writes.filter(r=>r.method()==='DELETE').length;
  const remove=sid=>row(sid).getByRole('button',{name:`删除战局 ${sid}`,exact:true}).click();
  const check=async(sid,expected)=>{
    await target(sid).click();
    const [response]=await Promise.all([page.waitForResponse(r=>r.request().method()==='GET' &&
      r.url()===`${sessions}/${sid}/progress?check=deletion`),status.click()]);
    assert.equal(response.status(),expected);
  };
  const selectedBefore=await checkpoint(a);
  try {
    await library();
    if (noFallback) {
      await remove(a);
      await confirm.click();
      await dialog.getByRole('alert').filter({hasText:'未提交删除'}).waitFor();
      assert(await confirm.isEnabled());
      assert.equal(count(),0);
      assert(await row(a).isVisible() && selectedBefore.equals(await checkpoint(a)));
      assert.equal(await selected(),a);
      assert.deepEqual(errors,[]);
      return {noDeleteWithoutRecovery:true,existingArchivePreserved:true};
    }
    const unrelated='0123456789abcdef0123456789abcdef';
    await page.evaluate(marker=>history.replaceState({independentMarker:'retained'},'',
      '#reader&gentactix-import='+marker),unrelated);
    const originalUrl=`${sessions}/${deleteId}`;
    const [snapshot, exported]=await Promise.all([page.request.get(originalUrl),page.request.get(originalUrl+'/export?compact=true')]);
    assert(snapshot.ok() && exported.ok());
    const original=(await snapshot.json()).archive_identity.instance, file=await exported.text();
    for (const sid of [deleteId,b]) {
      const matches=url=>url.origin===api && url.pathname===`/api/sessions/${sid}` && url.searchParams.has('delete_request_id');
      await page.route(matches,async route=>{
        if (route.request().method()!=='DELETE') return route.continue();
        const actual=await route.fetch({maxRetries:0});
        assert(actual.ok(),`Fixture guard rejected deletion: HTTP ${actual.status()}`);
        await route.abort();
      });
      await remove(sid);
      await confirm.click();
      await status.waitFor();
      await dialog.getByRole('button',{name:'关闭',exact:true}).click();
      assert.equal((await page.request.get(`${sessions}/${sid}`)).status(),404);
    }
    await tray.getByText('有 2 项删除结果待核对。核对不会再次删除。').waitFor();
    if (!baseline) {
      const nav=await page.evaluate(()=>({hash:location.hash,state:history.state}));
      assert.match(nav.hash,new RegExp('^#reader&gentactix-import='+unrelated+'&gentactix-delete=[a-f0-9]{32}$'));
      assert(!nav.hash.includes(deleteId) && !nav.hash.includes(b));
      assert.deepEqual(nav.state,{independentMarker:'retained'});
    }
    const startupLinkPreservedReceipt = await reloadPendingReceipt(page,a);
    await entry(3).waitFor();
    await library();
    if (baseline) {
      assert(!await tray.isVisible());
      assert.equal(count(),2);
      assert(selectedBefore.equals(await checkpoint(a)));
      return {twoArchivesActuallyDeleted:true,readsUnavailableAfterRefresh:true};
    }
    await tray.getByText('有 2 项删除结果待核对。核对不会再次删除。').waitFor();
    const replacement=await page.request.post(sessions+'/import',{data:{document_json:file}});
    assert(replacement.ok());
    assert.notEqual((await replacement.json()).archive_identity.instance,original);
    const replacementBytes=await checkpoint(deleteId);
    await check(deleteId,200);
    await dialog.getByRole('alert').filter({hasText:'此存档已替换'}).waitFor();
    await dialog.getByRole('button',{name:'取消',exact:true}).click();
    await tray.getByText('有 1 项删除结果待核对。核对不会再次删除。').waitFor();
    await reloadAfterReaderPoll(page,a);
    await entry(3).waitFor();
    await library();
    await tray.getByText('有 1 项删除结果待核对。核对不会再次删除。').waitFor();
    assert.equal(await target(deleteId).count(),0);
    await check(b,404);
    await dialog.waitFor({state:'hidden'});
    await tray.waitFor({state:'hidden'});
    await page.waitForFunction(prefix=>location.hash===prefix &&
      !Object.keys(localStorage).some(k=>k.startsWith('gentactix-archive-delete-fallback:')), '#reader&gentactix-import='+unrelated);
    assert.equal(await selected(),a);
    assert(replacementBytes.equals(await checkpoint(deleteId)) && selectedBefore.equals(await checkpoint(a)));
    assert.equal(count(),2);
    assert.deepEqual(errors,[]);
    return {bothPendingAfterRefresh:true,readonlyChecks:2,explicitDeletes:2,replacementPreserved:true,
      otherReceiptRetainedAfterCheck:true,clearedOwnRecoveryPointer:true,independentArchiveUnchanged:true,opaquePointer:true,
      startupLinkPreservedReceipt};
  } finally {await context.close();}
}

try {
  const result=storageLaunch
    ? {engine,fixed:await launchWithoutTabStorage('fixed-launch'),documentary:await launchWithoutTabStorage('documentary-launch'),
        ...(!baseline && {neitherStore:await neitherStore()})}
    : storageImport
      ? {engine,fixed:await importWithoutTabStorage('fixed'),documentary:await importWithoutTabStorage('documentary'),
          ...(!baseline && {neitherStore:await importWithoutTabStorage('fixed',true)})}
      : storageDelete
        ? {engine,deleted:await deleteWithoutTabStorage(),...(!baseline && {neitherStore:await deleteWithoutTabStorage(true)})}
        : {engine,import:await imported(),fixed:await launched('fixed-launch'),documentary:await launched('documentary-launch')};
  process.stdout.write(JSON.stringify(result));
} finally {
  await browser.close();
}
