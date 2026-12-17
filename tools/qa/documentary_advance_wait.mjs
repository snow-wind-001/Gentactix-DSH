import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [modulePath,raw]=process.argv.slice(2);
const {engine,front,api,out,a,b,baseline,disconnectedBaseline}=JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert([a,b].every(id=>/^[a-f0-9]{12}$/.test(id)) && a!==b);
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(10000);
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
const page=await context.newPage();
const writes=[],pageErrors=[];
page.on('pageerror',error=>pageErrors.push(error.message));
page.on('request',request=>{
  if(request.url().startsWith(api+'/api/') && request.method()==='POST') writes.push(request.url());
});
const archive=sid=>api+'/api/sessions/'+sid;
const path=archive(a)+'/next', progressPath=archive(a)+'/progress';
const gate=api+'/__qa/documentary-wait';
const checkpoint=sid=>readFile(join(out,'session_dir',sid+'.json'));
const current=async url=>{
  const response=await context.request.get(url);
  assert(response.ok());
  return response.json();
};
const initialA=await checkpoint(a), initialB=await checkpoint(b);
const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
const next=page.getByRole('button',{name:'推进下一史料事件',exact:true});
const stop=page.getByTestId('archive-receipt-stop');
const check=page.getByTestId('archive-receipt-check');
const managerButton=page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true});
const managerControls=async()=>{
  if(!await managerButton.isVisible()) await page.getByTestId('top-controls').click();
};
const manager=async()=>{
  await managerControls();
  await page.locator('nav button:not(:disabled)').getByText('想定管理',{exact:true}).waitFor();
  await managerButton.press('Enter');
};
const open=async id=>{
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator('[data-session-id="'+id+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
  await entry(1).waitFor();
  await page.waitForFunction(id=>localStorage.getItem('gentactix-session')===id,id);
};
const unavailable=route=>route.fulfill({status:503,json:{detail:'测试读取端点暂不可用'},
  headers:{'access-control-allow-origin':front}});
const rejectProgress=route=>route.request().method()==='GET' ? unavailable(route) : route.continue();
const heldProgress=[];
const holdProgress=route=>{
  if(route.request().method()!=='GET') return route.continue();
  heldProgress.push(route);
};
const releaseHeldProgress=()=>Promise.allSettled(heldProgress.splice(0).map(route=>route.abort()));
const guardedSnapshot=url=>url.origin===api && url.pathname===new URL(archive(a)).pathname &&
  url.searchParams.get('check')==='advance';
const rejectGuarded=route=>route.request().method()==='GET' ? unavailable(route) : route.continue();
let forwarded, forwardError;

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await open(a);
  if(!baseline) {
    // The saved document is readable and its status endpoint alone is cut.
    // Start from a new document so no prior polling result is useful.
    const startURL=page.url();
    await page.goto('about:blank');
    const failed=disconnectedBaseline
      ? page.waitForResponse(r=>r.url()===progressPath && r.status()===503)
      : page.waitForEvent('requestfailed',r=>r.url()===progressPath);
    await page.route(progressPath,disconnectedBaseline ? rejectProgress : holdProgress);
    await page.goto(startURL);
    await entry(1).waitFor();
    await failed;
    await managerControls();
    if(disconnectedBaseline) {
      await page.getByTestId('operation-status-offline').waitFor();
      assert(await managerButton.isDisabled() && await next.isDisabled() && !await check.isVisible());
      assert(!(await current(progressPath)).active);
      assert.equal(writes.length,0);
      await page.screenshot({path:join(out,'baseline-cold-progress-disconnected.png')});
      console.log(JSON.stringify({engine,idle:true,blockedArchiveSwitch:true,noCheckAvailable:true,oldEntry:1}));
    } else {
      await next.and(page.locator(':enabled')).waitFor();
      assert(!await managerButton.isDisabled() && !await check.isVisible() && !await stop.isVisible());
      assert(heldProgress.length>0,'The cold status request was never held until its own deadline');
      assert.equal(writes.length,0);
      assert.deepEqual(await checkpoint(a),initialA);
      await page.unroute(progressPath,holdProgress);
      await releaseHeldProgress();
      await page.route(progressPath,rejectProgress);
      // Initially neither read works. Recover the idle archive by restoring
      // only the guarded checkpoint endpoint, while the status stays cut.
      await page.route(guardedSnapshot,rejectGuarded);
      await page.reload();
      await entry(1).waitFor();
      await check.and(page.locator(':enabled')).waitFor();
      await managerControls();
      assert(!await managerButton.isDisabled() && await next.isDisabled());
      await page.unroute(guardedSnapshot,rejectGuarded);
      await check.press('Enter');
      await page.getByText('已核对存档仍在第 1 条。',{exact:true}).first().waitFor();
      await next.and(page.locator(':enabled')).waitFor();
      assert.deepEqual(await checkpoint(a),initialA);
      await page.unroute(progressPath,rejectProgress);
      await page.reload();
      await entry(1).waitFor();
    }
  }
  if(!disconnectedBaseline) {
    await page.route(path,async route=>{
      if(route.request().method()!=='POST') return route.continue();
      // The server receives the actual request. The renderer loses its
      // response while narration is still running and has not written yet.
      forwarded=context.request.post(path,{data:route.request().postDataJSON()}).catch(error=>{forwardError=error;});
      await page.waitForFunction(async gate=>(await (await fetch(gate)).json()).entered,gate);
      await route.abort('connectionreset');
    },{times:1});
    await next.and(page.locator(':enabled')).press('Enter');
    if(baseline){
      await check.waitFor();
      assert((await current(progressPath)).active && !await stop.isVisible());
      await page.reload();
      await entry(1).waitFor();
      await page.locator('[data-testid="operation-progress"][data-state="running"]').waitFor();
      await managerControls();
      await page.waitForFunction(()=>[...document.querySelectorAll('nav button')].some(
        button=>button.textContent.trim()==='想定管理' && button.disabled));
      assert(!await stop.isVisible() && !await check.isVisible(),'Old controls already recover the pending write');
      assert((await current(progressPath)).active && await entry(1).isVisible());
      assert.deepEqual(await checkpoint(a),initialA);
      await page.screenshot({path:join(out,'baseline-no-stop.png')});
      console.log(JSON.stringify({engine,active:true,blockedArchiveSwitch:true,noStopControl:true,oldEntry:1}));
    } else {
      await stop.waitFor();
      assert((await current(progressPath)).active && await next.isDisabled());
      assert.deepEqual(await checkpoint(a),initialA);
      await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='archive-receipt-stop');
      await stop.press('Enter');
      await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='archive-receipt-check');
      assert(await next.isDisabled() && await entry(1).isVisible());
      await manager();
      await open(b);
      assert(!await check.isVisible() && !await stop.isVisible());
      await manager();
      await open(a);
      assert(await next.isDisabled() && await check.isVisible());
      assert.deepEqual(await checkpoint(a),initialA);
      // Disconnect status before cold restore, while the real producer still
      // holds the write lock. Never treat the last readable chapter as a receipt.
      await page.route(progressPath,rejectProgress);
      await page.reload();
      await entry(1).waitFor();
      await check.and(page.locator(':enabled')).waitFor();
      assert(await next.isDisabled() && !await stop.isVisible() && (await current(progressPath)).active);
      const stillWriting=page.waitForResponse(r=>r.status()===409 && guardedSnapshot(new URL(r.url())));
      await check.press('Enter');
      await stillWriting;
      await check.and(page.locator(':enabled')).waitFor();
      assert(await next.isDisabled());
      assert.deepEqual(await checkpoint(a),initialA);
      await manager();
      await open(b);
      assert(!await check.isVisible());
      await page.unroute(progressPath,rejectProgress);
      await manager();
      await open(a);
      await page.reload();
      await entry(1).waitFor();
      await stop.waitFor();
      await stop.press('Enter');
      assert(await check.isVisible() && await next.isDisabled());
      // The status endpoint may fail while the checkpoint endpoint remains
      // usable. It must never turn an unfinished chapter into a success.
      let lostStatusReads=0;
      await page.route(progressPath,route=>{
        if (route.request().method()!=='GET') return route.continue();
        lostStatusReads++;
        return unavailable(route);
      });
      const guarded=page.waitForResponse(response=>response.status()===409 &&
        response.url().startsWith(archive(a)+'?check=advance'));
      await check.and(page.locator(':enabled')).press('Enter');
      await guarded;
      assert(await next.isDisabled() && await entry(1).isVisible() && lostStatusReads>0);
      assert.deepEqual(await checkpoint(a),initialA);
      assert((await context.request.post(gate)).ok());
      const committed=await forwarded;
      if(forwardError) throw forwardError;
      assert(committed.ok() && (await committed.json()).turn_count===1);
      await check.and(page.locator(':enabled')).press('Enter');
      await entry(2).waitFor();
      await check.waitFor({state:'hidden'});
      await page.getByText('未收到讲解回执，已从存档恢复此条讲解。',{exact:true}).first().waitFor();
      const persisted=await checkpoint(a);
      await page.unroute(progressPath);
      await page.reload();
      await entry(2).waitFor();
      assert.deepEqual(await checkpoint(a),persisted);
      assert.deepEqual(await checkpoint(b),initialB);
      assert.deepEqual(writes,[path]);
      assert.deepEqual(pageErrors,[]);
      console.log(JSON.stringify({engine,activeWriteRecognized:true,stopFocusAndCheckFocus:true,otherArchiveOpened:true,
        coldIdleStatusUnavailableUnblocked:true,coldStatusReadTimedOut:true,coldActiveStatusUnavailableStayedGuarded:true,
        coldManualGuardedReadRecovered:true,
        pendingRecognizedAfterReload:true,independentStatusLossRecovered:true,
        reopenedStillGuarded:true,explicitReadOnlyRecovery:true,restoredEntry:2,unchangedOnReload:true,
        otherArchiveUnchanged:true,advancePosts:writes.length,pageErrors}));
    }
  }
} catch(error) {
  await page.screenshot({path:join(out,'failure.png'),timeout:2500}).catch(()=>{});
  throw error;
} finally {
  await releaseHeldProgress();
  await context.request.post(gate).catch(()=>{});
  await forwarded;
  await browser.close();
}
