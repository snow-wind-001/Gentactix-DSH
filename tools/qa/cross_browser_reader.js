// Exercise only fixed-source reading in three browser engines.
import {readFileSync, writeFileSync, statSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import path from 'node:path';
import {transferFixedArchive} from './cross_browser_archive_transfer.js';
import {verifyPausedReceipt} from './fixed_reader_pause_browser.js';
import {trackResumeProgress,verifyResumeMirror} from './archive_resume_mirror_browser.js';
import {verifySavedListRetry} from './saved_list_retry_browser.js';
import {verifySavedListStall} from './saved_list_stall_browser.js';
import {verifyMapBaseKeyboard} from './map_base_keyboard_browser.js';
import {verifyMapBaseFallback} from './map_base_fallback_browser.js';
import {verifyNarrowMapFocus} from './narrow_map_focus_browser.js';
import {verifyExportIdentity} from './archive_export_identity_browser.js';
import {verifyImportPreviewBinding} from './archive_import_preview_binding_browser.js';
import {verifyDeleteReceiptBinding} from './archive_delete_receipt_binding_browser.js';
import {verifyMissingSessionIdentity} from './archive_missing_session_identity_browser.js';
import {verifyAdvanceResponseBinding} from './archive_advance_response_binding_browser.js';
import {verifyProgressSessionBinding} from './archive_progress_session_binding_browser.js';

const [playwrightPath, origin, api, evidence, phase, engines] = process.argv.slice(2);
const playwright = createRequire(import.meta.url)(playwrightPath);
const readFlow = new Function('return (' +
  readFileSync(new URL('./full_fixed_reader_browser.js',import.meta.url),'utf8') + ')')();
const assert = (ok, message) => { if (!ok) throw Error(message); };
const allowed = new Set([origin,api]);
assert([...allowed].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)), 'Use an isolated loopback reader');

async function main(browserName) {
  const browser = await playwright[browserName].launch({headless:true});
  const state = path.join(evidence,browserName+'-state.json');
  const expected = path.join(evidence,browserName+'-open.json');
  const before = phase==='restored' ? JSON.parse(readFileSync(expected,'utf8')) : undefined;
  const viewport = before ? {width:1440,height:950} : {width:390,height:844};
  try {
    const context = await browser.newContext({viewport,storageState:before?state:undefined});
    await context.route(url=>!allowed.has(url.origin),route=>route.abort());
    const page = await context.newPage();
    const waitForQuiet = phase==='resume-mirror' ? await trackResumeProgress(page,api) : undefined;
    const errors = [], writes = [];
    const standaloneCore=url=>url.origin===origin && /^\/assets\/(LaunchScreen|HistoryReplayPanel|MapWorkbench|ImportSession)-[^/]+\.(js|css)$/.test(url.pathname);
    const startupAsset=url=>url.origin===origin && /^\/assets\/index-[^/]+\.(js|css)$/.test(url.pathname);
    const blocked=[];
    const rejectAsset=route=>{blocked.push(new URL(route.request().url()).pathname);return route.abort();};
    const deniedStartup=[];
    const captureRetries=[];
    const captureStartupEvidence=async name=>{
      for(let attempt=0;;attempt++) {
        await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
        try {
          return await page.screenshot({path:path.join(evidence,browserName+'-'+name+'.png')});
        } catch(error) {
          if(browserName!=='chromium' || attempt===2 || !error.message.includes('Unable to capture screenshot')) throw error;
          captureRetries.push(name);
        }
      }
    };
    const rejectStartup=route=>{deniedStartup.push(new URL(route.request().url()).pathname);return route.abort();};
    if(phase==='history-panel-load'){
      await page.route(standaloneCore,rejectAsset);
      await page.route(startupAsset,rejectStartup);
    }
    page.on('pageerror',error=>errors.push(error.message));
    page.on('request',request=>{
      if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) {
        writes.push(new URL(request.url()).pathname);
      }
    });
    await page.goto(origin+'/?backend='+encodeURIComponent(api));
    if(phase==='history-panel-load') {
      const fallback=page.getByTestId('startup-fallback');
      const relaunch=fallback.getByRole('link',{name:'重新载入页面',exact:true});
      await relaunch.waitFor();
      assert(deniedStartup.some(asset=>asset.endsWith('.js')) && deniedStartup.some(asset=>asset.endsWith('.css')) &&
        (await relaunch.evaluate(link=>new URL(link.href).searchParams.get('backend')))===api && !writes.length,
        'Static launch recovery was not available without assets or did not preserve the backend choice');
      await captureStartupEvidence('startup-assets-unavailable');
      await page.unroute(startupAsset,rejectStartup);
      await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),relaunch.press('Enter')]);
      await page.getByRole('navigation',{name:'应用菜单'}).waitFor();
      assert(!await fallback.count() && !writes.length,'Reload did not restore the launch screen cleanly');
    }
    const focus = locator=>locator.evaluate(element=>element===document.activeElement);
    const entry = n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
    const heading = page.getByTestId('archival-preview-heading');
    const version = browser.version();
    if(before) {
      const savedEntry = before.entry ?? 3;
      const restored = before.completed || savedEntry===67 ? await (async ()=>{
        const complete = page.getByRole('button',{name:'固定史料已读完',exact:true});
        await complete.waitFor();
        const selector = new URLSearchParams({dataset_hash:before.identity.dataset_hash,
          expected_archive_instance:before.identity.instance});
        const proof = await page.evaluate(async ({api,id,selector})=>{
          const [status,position] = await Promise.all([
            fetch(api+'/api/health',{cache:'no-store'}),
            fetch(api+'/api/sessions/'+id+'/history-position?'+selector,{cache:'no-store'}),
          ]);
          if(!status.ok || !position.ok) throw Error('Unable to confirm the restored archive');
          return {health:await status.json(),record:await position.json(),id:localStorage.getItem('gentactix-session')};
        },{api,id:before.id,selector:selector.toString()});
        assert(proof.id===before.id && proof.record.committed_cursor===savedEntry-1 && proof.record.readonly &&
          proof.record.archive_identity.instance===before.identity.instance &&
          proof.health.runtime?.enabled===false && !proof.health.harness_started && await complete.isDisabled(),
          'The restored download changed the archive or exposed another advance');
        return {pid:proof.health.build.pid};
      })() : await readFlow(page,{phase:'saved',...before,entry:savedEntry,width:1440});
      assert(restored.pid!==before.pid && !writes.length && !errors.length && !await heading.count(),
        'Cold reopen did not use the saved archive with no preview or writes');
      await page.getByTestId('fixed-archive-map-entry').getByText(`地图为已保存第 ${savedEntry} 条`,{exact:true}).waitFor();
      await page.screenshot({path:path.join(evidence,browserName+'-1440.png')});
      return {engine:browserName,version,entry:savedEntry,pid:restored.pid,writes:0,pageErrors:errors};
    }
    if(['transfer','expanded','interrupted','expanded-interrupted'].includes(phase)){
      const fixture = JSON.parse(readFileSync(path.join(evidence,'transfer-fixtures.json'),'utf8'))[browserName];
      const health = await (await page.request.get(api+'/api/health')).json();
      assert(health.runtime?.enabled===false && !health.harness_started,'Use an isolated fixed reader');
      const outcome = await transferFixedArchive(page,fixture,{api,origin,evidence,browserName,writes,errors,
        expanded:phase.startsWith('expanded'),interrupt:phase.endsWith('interrupted')});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({id:outcome.id,identity:outcome.identity,pid:health.build.pid,entry:67})+'\n');
      return {engine:browserName,version,...outcome,pid:health.build.pid};
    }
    if(phase==='paused-receipt'){
      const result=await verifyPausedReceipt(page,{api,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({id:result.id,identity:result.identity,pid:result.pid,
        entry:result.entry,completed:true})+'\n');
      return {engine:browserName,version,...result};
    }
    const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
    const openImport=menu=>page.getByRole('navigation',{name:menu})
      .getByRole('button',{name:'导入战局',exact:true}).click();
    const checkImportDialog=async()=>{
      await dialog.waitFor();
      const picker=dialog.getByLabel('战局 JSON 文件',{exact:true});
      await picker.setInputFiles({name:'invalid-reader-file.json',mimeType:'application/json',buffer:Buffer.from('[]')});
      await dialog.getByTestId('import-error').filter({hasText:'JSON 顶层必须是对象'}).waitFor();
      assert(await dialog.getByTestId('import-confirm').isDisabled(),'Invalid JSON enabled import');
      await page.keyboard.press('Escape');
      await dialog.waitFor({state:'hidden'});
    };
    if(phase==='history-panel-load'){
      await openImport('应用菜单');
      await checkImportDialog();
      assert(!writes.length && !errors.length,'Opening the launch import dialog caused a write or browser error');
    }
    const opened = await readFlow(page,{phase:'begin',inventoryRetry:phase==='inventory',archiveComparison:phase==='comparison'});
    const scope = {id:opened.id,identity:opened.identity,pid:opened.pid};
    if(phase==='resume-mirror'){
      const repaired = await verifyResumeMirror(page,{...scope,api,origin,evidence,browserName,writes,errors,waitForQuiet});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,identity:repaired.identity,entry:1})+'\n');
      return {engine:browserName,version,...scope,...repaired,entry:1};
    }
    if(phase==='saved-list-retry'){
      const controls=await verifySavedListRetry(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...controls,entry:1};
    }
    if(phase==='saved-list-stall'){
      const controls=await verifySavedListStall(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...controls,entry:1};
    }
    if(phase==='map-base-keyboard'){
      const controls=await verifyMapBaseKeyboard(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...controls,entry:1};
    }
    if(phase.startsWith('map-base-fallback-')){
      const proof=await verifyMapBaseFallback(page,{...scope,evidence,browserName,writes,errors,
        baseline:phase.endsWith('-baseline')});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...proof,entry:1};
    }
    if(phase.startsWith('narrow-map-focus-')){
      const proof=await verifyNarrowMapFocus(page,{...scope,evidence,browserName,writes,errors,
        baseline:phase.endsWith('-baseline')});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...proof,entry:1};
    }
    if(phase==='export-identity'){
      const controls=await verifyExportIdentity(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...controls,entry:1};
    }
    if(phase==='import-preview-binding'){
      const proof=await verifyImportPreviewBinding(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,...proof,entry:1})+'\n');
      return {engine:browserName,version,...scope,...proof,entry:1};
    }
    if(phase==='delete-receipt-binding'){
      const proof=await verifyDeleteReceiptBinding(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...proof,entry:1};
    }
    if(phase==='missing-session-identity'){
      const proof=await verifyMissingSessionIdentity(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,...proof,entry:1};
    }
    if(phase==='advance-response-binding'){
      const proof=await verifyAdvanceResponseBinding(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:proof.entry})+'\n');
      return {engine:browserName,version,...scope,...proof};
    }
    if(phase==='progress-session-binding'){
      const proof=await verifyProgressSessionBinding(page,{...scope,api,origin,evidence,browserName,writes,errors});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,...proof,entry:1})+'\n');
      return {engine:browserName,version,...scope,...proof,entry:1};
    }
    if(phase==='inventory' || phase==='comparison'){
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:1})+'\n');
      return {engine:browserName,version,...scope,entry:1,inventory:opened.inventory,comparison:opened.comparison};
    }
    if(phase==='reflow'){
      const proof = await readFlow(page,{phase:'reflow',...scope,screenshot:path.join(evidence,browserName+'-320-busy.png')});
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:2})+'\n');
      return {engine:browserName,version,...scope,entry:2,...proof};
    }
    if(phase==='complete'){
      const since=Date.now();
      const advanced=await readFlow(page,{phase:'pages',...scope,from:1,to:67,keyboardLast:true});
      const seconds=(Date.now()-since)/1000;
      const complete=await readFlow(page,{phase:'complete',...scope,screenshot:path.join(evidence,browserName+'-complete-390.png')});
      assert(advanced.advances===66 && advanced.durations.every((r,i)=>r.entry===i+2) && complete.completed,
        'The browser did not complete all entries of the same fixed archive');
      assert(advanced.keyboardLastFocus,'The final keyboard advance did not hand focus to the reading actions');
      await page.keyboard.press('Enter');
      const menu=page.getByRole('navigation',{name:'工作台菜单'});
      const action=menu.getByRole('button',{name:'导出紧凑史料存档',exact:true});
      const address=api+'/api/sessions/'+opened.id;
      const [response,download]=await Promise.all([
        page.waitForResponse(r=>r.ok()&&r.url().startsWith(address+'/export?compact=true&')),
        page.waitForEvent('download'),action.press('Enter'),
      ]);
      const bytes=Number(await response.headerValue('content-length'));
      const digest=await response.headerValue('x-gentactix-archive-sha256');
      const saved=path.join(evidence,browserName+'-complete-backup.json');
      await download.saveAs(saved);
      assert(bytes>20*1024*1024 && statSync(saved).size===bytes && !await download.failure() &&
        createHash('sha256').update(readFileSync(saved)).digest('hex')===digest,'The completed archive did not produce a valid backup');
      const expectedWrites=['/api/sessions/fixed-launch',...Array(66).fill(new URL(address).pathname+'/next')];
      assert(JSON.stringify(writes)===JSON.stringify(expectedWrites) && !errors.length,
        'Finishing and exporting wrote extra state or caused a browser exception');
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:67})+'\n');
      return {engine:browserName,version,...scope,entry:67,seconds,advanced,complete,backup:{bytes,digest},writes:writes.length,pageErrors:errors};
    }
    const advanced = await readFlow(page,{phase:'pages',...scope,from:1,to:3});
    if(phase==='history-panel-load'){
      const history=page.getByTestId('history-replay');
      const rail=page.getByTestId('analysis-tab-history');
      const workbench=page.getByTestId('map-workbench');
      const checkpoint=path.join(evidence,'sessions',opened.id+'.json');
      const fingerprint=()=>createHash('sha256').update(readFileSync(checkpoint)).digest('hex');
      const before=fingerprint();
      const frontendAsset=url=>url.origin===origin && url.pathname.startsWith('/assets/') && /\.(js|css)$/.test(url.pathname);
      await page.route(frontendAsset,rejectAsset);
      try {
        await workbench.waitFor();
        if(!await history.isVisible()) await rail.press('Enter');
        assert(!blocked.length,'The reader requested a separate history asset after the application loaded');
        await history.waitFor();
        await history.getByText('查找史料条目',{exact:true}).press('Enter');
        const result=history.getByRole('button',{name:'查看第 5 条史料',exact:true});
        await result.press('Enter');
        await heading.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
        await page.getByTestId('top-controls').press('Enter');
        await openImport('工作台菜单');
        await checkImportDialog();
        assert(await entry(3).isVisible() && !blocked.length && !errors.length && fingerprint()===before,
          'Asset loss prevented a read-only preview or changed the saved entry');
        await captureStartupEvidence('history-without-assets');
      } finally { await page.unroute(frontendAsset,rejectAsset); }
      await page.reload();
      await entry(3).waitFor();
      if(!await history.isVisible()) await rail.press('Enter');
      await history.waitFor();
      assert(fingerprint()===before && writes.length===3 && !errors.length,
        'Reloading the panel changed the stored position, repeated a write, or raised an uncaught error');
      await context.storageState({path:state});
      writeFileSync(expected,JSON.stringify({...scope,entry:3})+'\n');
      return {engine:browserName,version,...scope,entry:3,openedWithoutAdditionalAssets:true,previewedEntry:5,
        startupFallbackRendered:true,keyboardReloadRestoredLauncher:true,deniedStartup,captureRetries,
        importOnLaunch:true,importInWorkspace:true,blockedFrontendAssets:blocked,pageErrors:errors,sameCheckpoint:true,noExtraWrites:true};
    }
    const archive = api+'/api/sessions/'+opened.id;
    const history = page.getByTestId('history-replay');
    const historyRail=page.getByTestId('analysis-tab-history');
    if(!await history.isVisible()) await historyRail.press('Enter');
    await history.waitFor();
    const search = history.getByRole('searchbox',{name:'查找史料事件'});
    if(!await search.isVisible()) await history.getByText('查找史料条目',{exact:true}).press('Enter');
    await search.fill('文书');
    const imeEscape=[];
    for(const mode of ['composition','legacy']){
      await search.focus();
      const signal=await search.evaluate((input,mode)=>{
        const event=new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true,isComposing:mode==='composition'});
        if(mode==='legacy') Object.defineProperty(event,'keyCode',{value:229});
        return {uncancelled:input.dispatchEvent(event),composing:event.isComposing,keyCode:event.keyCode};
      },mode);
      const drawerOpen=await history.isVisible();
      const keptFocus=drawerOpen && await focus(search);
      imeEscape.push({mode,...signal,drawerOpen,keptFocus});
      assert(signal.uncancelled && drawerOpen && keptFocus,'IME Escape was handled as a drawer shortcut');
      assert(await search.inputValue()==='文书','Handling the composition event replaced the query');
    }
    await search.fill('');
    await search.press('Escape');
    await history.waitFor({state:'hidden'});
    await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='analysis-tab-history');
    await page.keyboard.press('Enter');
    await search.waitFor();
    await search.fill('5');
    const searchStyle = await search.evaluate(input=>{
      const style = getComputedStyle(input);
      return {appearance:style.appearance,color:style.color,background:style.backgroundColor};
    });
    assert(await search.inputValue()==='5','The archive search did not retain the typed value');
    await search.screenshot({path:path.join(evidence,browserName+'-search.png')});
    const kind = history.getByRole('combobox',{name:'史料条目类型'});
    await kind.selectOption('document');
    await page.waitForFunction(()=>{
      const categories = [...document.querySelectorAll('.archive-results .archive-result-kind')];
      return categories.length>0 && categories.every(category=>category.textContent.startsWith('文书史料'));
    });
    const filterStyle = await kind.evaluate(select=>{
      const style = getComputedStyle(select);
      return {appearance:style.appearance,color:style.color,background:style.backgroundColor};
    });
    assert(filterStyle.appearance==='none','The archive filter reverted to native light painting');
    await kind.screenshot({path:path.join(evidence,browserName+'-type-filter.png')});
    const dateRole = history.getByRole('combobox',{name:'文书日期口径'});
    const dateResults = history.getByRole('list',{name:'史料查找结果'});
    const dateDocument = dateResults.getByRole('button',{name:'查看第 67 条史料',exact:true});
    const exactDate = async (query,role,match) => {
      await search.fill(query);
      assert(await dateRole.isVisible(),`Valid date ${query} did not expose document date roles`);
      await dateRole.selectOption(role);
      const ids=await dateResults.getByRole('button').evaluateAll(nodes=>nodes.map(node=>node.getAttribute('aria-label')));
      if(match) {
        assert(JSON.stringify(ids)===JSON.stringify(['查看第 67 条史料']),`Unexpected date results for ${query}/${role}`);
        const other=role==='entry'?'reported':'entry';
        assert(await dateDocument.getByTestId(`archive-result-${role}-date`).isVisible() &&
          !await dateDocument.getByTestId(`archive-result-${other}-date`).count(), 'Date badges mixed the entry and reported days');
      } else assert(!ids.length && !await dateResults.isVisible(),`Wrong date role matched ${query}/${role}`);
    };
    await exactDate('1938-10-31','entry',true);
    await exactDate('1938-09-30','reported',true);
    await exactDate('1938年10月31日','entry',true);
    await exactDate('１９３８ 年 ９ 月 ３０ 日','reported',true);
    await exactDate('1938年9月30日','entry',false);
    await exactDate('1938年10月31日','reported',false);
    await exactDate('1938-9-30','reported',true);
    const readDateHint=await search.getAttribute('aria-describedby');
    assert(await history.locator(`#${readDateHint}`).isVisible(),'The search field did not describe accepted date formats');
    await page.setViewportSize({width:1440,height:950});
    await exactDate('1938年10月31日','entry',true);
    await page.setViewportSize({width:390,height:844});
    for(const query of ['1938年2月30日','1938年9月','1938年9月30日至1938年10月20日','0000年9月30日']) {
      await search.fill(query);
      assert(!await dateRole.isVisible(),`Invalid or incomplete date ${query} was treated as a single day`);
    }
    await search.fill('1938-10-31');
    assert(await dateRole.inputValue()==='any' && await entry(3).isVisible(),'Leaving exact date search changed saved progress or retained the old date role');
    await search.fill('5');
    const result = history.getByRole('button',{name:'查看第 5 条史料',exact:true});
    const delayedReadFailure = async requestPath=>{
      let release, seen;
      const gate=new Promise(resolve=>{release=resolve;});
      const started=new Promise(resolve=>{seen=resolve;});
      await page.route(url=>url.origin===api && url.pathname===requestPath,async route=>{
        seen();
        await gate;
        await route.fulfill({status:503,json:{detail:'Isolated QA read unavailable'},
          headers:{'access-control-allow-origin':origin}});
      },{times:1});
      return {started,release};
    };
    const eventPath = new URL(archive+'/history-events/4').pathname;
    const positionPath = new URL(archive+'/history-position').pathname;
    const cancelRead = history.getByRole('button',{name:'取消读取史料条目',exact:true});
    const failPreview=async whileLoading=>{
      const failure=await delayedReadFailure(eventPath);
      try {
        await result.press('Enter');
        await failure.started;
        await whileLoading();
      } finally { failure.release(); }
      await history.getByRole('alert').filter({hasText:'Isolated QA read unavailable'}).waitFor();
      await cancelRead.waitFor({state:'hidden'});
      assert(!await heading.isVisible() && await entry(3).isVisible(),'A failed read opened a preview or advanced the archive');
    };
    const focusCancel = async()=>{
      await cancelRead.focus();
      assert(await focus(cancelRead),'The reader could not focus the in-flight cancel button');
    };
    await failPreview(focusCancel);
    await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='查看第 5 条史料');
    await failPreview(async()=>{
      await search.fill('没有匹配项的键盘测试');
      await result.waitFor({state:'hidden'});
      await focusCancel();
    });
    await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='查找史料事件');
    await search.fill('5');
    await failPreview(async()=>{await kind.focus();});
    assert(await focus(kind),'A background read failure stole focus from a different control');
    const preview = async () => {
      const replied = page.waitForResponse(r=>r.request().method()==='GET' && r.url().split('?')[0]===archive+'/history-events/4');
      await result.press('Enter');
      const response = await replied;
      const data = await response.json();
      assert(response.ok() && data.readonly===true && data.committed_cursor===2 && data.replay.cursor===4 &&
        data.archive_identity.dataset_hash===scope.identity.dataset_hash, 'Preview differs from the selected archive');
      await heading.waitFor();
      await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='archival-preview-heading');
      await history.getByRole('heading',{name:'文书地点（3 处）',exact:true}).waitFor();
      const locations = await history.getByRole('list',{name:'文书所载地点',exact:true}).locator(':scope > li')
        .evaluateAll(rows=>rows.map(row=>({
          name:row.querySelector(':scope > strong')?.textContent.trim(),
          citations:[...row.querySelectorAll(':scope > ul[aria-label="地点出处"] .publication-link > :first-child')]
            .map(source=>source.textContent.trim()),
        })));
      const archived = data.replay.document_places.map(place=>({name:place.name,citations:place.sources.map(source=>source.title)}));
      assert(archived.length===3 && !archived.some(place=>!place.citations.length) &&
        JSON.stringify(locations)===JSON.stringify(archived) && await entry(3).isVisible(),
        'Document place or citation display differs from the archive, or the saved position changed');
    };
    await preview();
    await page.screenshot({path:path.join(evidence,browserName+'-390.png')});
    const returnToSaved = history.getByRole('button',{name:'返回已保存位置',exact:true});
    const pendingReturn = history.getByRole('button',{name:'正在同步已保存位置…',exact:true});
    let returnRequests=0;
    page.on('request',request=>{if(request.method()==='GET' && new URL(request.url()).pathname===positionPath) returnRequests++;});
    const beforeFailure=returnRequests;
    const returnFailure=await delayedReadFailure(positionPath);
    try {
      await returnToSaved.press('Enter');
      await returnFailure.started;
      await pendingReturn.waitFor();
      assert(await focus(pendingReturn) && await pendingReturn.getAttribute('aria-disabled')==='true',
        'The pending position check lost keyboard focus or remained actionable');
      await page.keyboard.press('Enter');
    } finally { returnFailure.release(); }
    await history.getByRole('alert').filter({hasText:'暂时无法核对已保存位置'}).waitFor();
    assert(await heading.isVisible() && await entry(3).isVisible() && returnRequests===beforeFailure+1,
      'An unavailable return read discarded the preview, changed the saved position, or automatically retried');
    assert(await focus(returnToSaved),'The failed position check lost the retry focus');
    await page.keyboard.press('Enter');
    await heading.waitFor({state:'hidden'});
    await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='查看第 5 条史料');
    assert(await focus(result), 'Returning to the saved position lost the keyboard focus');
    async function holdSuccessfulRead(requestPath, button, whileWaiting) {
      let release, served;
      const gate=new Promise(resolve=>{release=resolve;});
      const ready=new Promise(resolve=>{served=resolve;});
      await page.route(url=>url.origin===api && url.pathname===requestPath,async route=>{
        try {
          const response=await route.fetch();
          served(response.status());
          await gate;
          await route.fulfill({response});
        } catch { served(0); await route.abort().catch(()=>{}); }
      },{times:1});
      try {
        await button.press('Enter');
        assert(await ready===200,'The delayed read did not reach the real archive API');
        await whileWaiting();
      } finally { release(); }
    }
    await holdSuccessfulRead(eventPath,result,async()=>{
      await cancelRead.waitFor();
      await search.focus();
      await page.keyboard.press('Home');
    });
    await heading.waitFor();
    await cancelRead.waitFor({state:'hidden'});
    const previewPreservedSearchFocus=await focus(search) && await search.inputValue()==='5';
    await holdSuccessfulRead(positionPath,returnToSaved,async()=>{
      await pendingReturn.waitFor();
      await kind.focus();
    });
    await heading.waitFor({state:'hidden'});
    const returnPreservedFilterFocus=await focus(kind) && await kind.inputValue()==='document';
    assert(previewPreservedSearchFocus && returnPreservedFilterFocus,
      `Successful read stole focus after user moved it (preview=${previewPreservedSearchFocus}, return=${returnPreservedFilterFocus})`);
    await preview();
    await page.reload();
    const restored = await readFlow(page,{phase:'saved',...scope,entry:3});
    const expectedWrites = ['/api/sessions/fixed-launch',...Array(2).fill('/api/sessions/'+opened.id+'/next')];
    assert(restored.pid===opened.pid && !await heading.count() &&
      JSON.stringify(writes)===JSON.stringify(expectedWrites) && !errors.length,
      'Unexpected writes, restored preview or page exception');
    await context.storageState({path:state});
    writeFileSync(expected,JSON.stringify(scope)+'\n');
    return {engine:browserName,version,...scope,entry:3,keyboardAdvances:advanced.keyboardFocus,
      returnedFocus:true,refreshDismissedPreview:true,previewedDocument:5,searchStyle,filterStyle,imeEscape,
      ordinaryEscapeStillClosesDrawer:true,
      failureFocus:{readFailureToResult:true,readFailureToSearchWhenResultRemoved:true,noFocusTheft:true,
        pendingReturnKeptFocus:true,returnFailureKeptRetryFocus:true},
      successfulReadFocus:{previewPreservedSearchFocus,returnPreservedFilterFocus},
      documentDateSearch:{entry:67,forms:['iso','localized','fullwidth-localized','unpadded-iso'],
        viewports:[390,1440],invalidOrPartialRejected:4,dateRolesKeptSeparate:true,revertedToKeywordMode:true},
      filterSelected:'document',writes:writes.length,pageErrors:errors};
  } finally {
    await browser.close();
  }
}

const outcomes = [];
for(const engine of engines.split(',')){
  assert(['chromium','firefox','webkit'].includes(engine),'Unknown test engine');
  try {
    outcomes.push(await main(engine));
  } catch(error) {
    outcomes.push({engine,error:error.message});
    console.error(engine,error.stack);
  }
}
console.log(JSON.stringify(outcomes));
