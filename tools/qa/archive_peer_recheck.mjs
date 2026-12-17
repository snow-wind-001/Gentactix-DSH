import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [dependency,raw]=process.argv.slice(2);
const {front,first,second,engine,folder,archives,baseline,candidatePartial,terminalTotal,terminalTransportFailure}=JSON.parse(raw);
assert([front,first,second].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin))&&first!==second);
const browser=await createRequire(import.meta.url)(dependency)[engine].launch();
const name=value=>({name:value,exact:true});
const at=(page,n)=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
const next=page=>page.getByRole('button',name('推进下一史料事件'));
const enabled=locator=>locator.and(locator.page().locator(':enabled'));
const snapshot=(api,id)=>api+'/api/sessions/'+id;
const nextResponse=(page,api,id)=>page.waitForResponse(r=>r.url()===snapshot(api,id)+'/next'&&r.request().method()==='POST');
const guarded=(page,api,id)=>page.waitForResponse(response=>{
  const url=new URL(response.url());
  return url.origin+url.pathname===snapshot(api,id)&&url.searchParams.get('check')==='advance';
});
const progressFinished=(page,api,id)=>page.waitForEvent('requestfinished',{
  predicate:request=>request.method()==='GET'&&request.url()===snapshot(api,id)+'/progress',
});

async function open(sid,api,entry=1,width=1024,dropNext=false){
  const context=await browser.newContext({viewport:{width,height:860}});
  context.setDefaultTimeout(18000);
  await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
  const page=await context.newPage(),posts=[],errors=[];
  if (dropNext) await page.route(snapshot(api,sid)+'/next',route=>route.abort('connectionreset'),{times:1});
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(request.method()))
      posts.push({method:request.method(),url:request.url(),body:request.postDataJSON()});
  });
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator('[data-session-id="'+sid+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
  await at(page,entry).waitFor();
  await enabled(next(page)).waitFor();
  return {context,page,posts,errors};
}

async function conflict(sid,kind){
  assert(/^[a-f0-9]{12}$/.test(sid));
  const a=await open(sid,first),b=await open(sid,second);
  const stage=first+'/__qa/archive-hold/'+sid;
  const check=b.page.getByTestId('archive-receipt-check');
  const disk=()=>readFile(join(folder,'session_dir',sid+'.json'));
  let held=false;
  const justOnce=()=>assert.equal(b.posts.length,1);
  async function releaseWriter(){
    held=false;
    const r=await a.page.request.delete(stage);
    assert(r.ok()&&(await r.json()).released);
  }
  try{
    const original=await disk();
    if(kind==='writer'){
      const r=await a.page.request.post(stage+'?phase=replace');
      assert(r.ok()&&(await r.json()).held);
      held=true;
    }
    const advanceA=nextResponse(a.page,first,sid);
    await next(a.page).press('Enter');
    if(held){
      await a.page.waitForFunction(async url=>(await (await fetch(url)).json()).reached,stage);
      assert((await disk()).equals(original));
    }else{
      assert((await advanceA).ok());
      await at(a.page,2).waitFor();
      assert(!(await disk()).equals(original));
    }

    let failedRead;
    if(kind==='cursor'){
      const address=snapshot(second,sid);
      failedRead=b.page.waitForResponse(r=>r.url().split('?')[0]===address&&r.request().method()==='GET'&&r.status()===503);
      await b.page.route(url=>url.origin+url.pathname===address,route=>route.fulfill({status:503,
        headers:{'access-control-allow-origin':front},json:{detail:'QA saved position response unavailable'}}),{times:1});
    }
    const rejected=nextResponse(b.page,second,sid);
    await next(b.page).press('Enter');
    const reply=await rejected;
    assert.equal(reply.status(),409);
    assert.equal((await reply.json()).detail.code,kind==='cursor'?'archive_cursor_changed':'archive_writer_busy');
    if(failedRead)await failedRead;
    if(baseline){
      await b.page.getByRole('alert').filter({hasText:kind==='cursor'?'史料帧已变化':'另一进程正在保存'}).waitFor();
      assert(await next(b.page).isEnabled() && !await check.count() && await at(b.page,1).isVisible());
      if(held)await releaseWriter();
      assert((await advanceA).ok());
      justOnce();
      assert.deepEqual(b.errors,[]);
      return {engine,kind,rejectedPostWasRepeatable:true,noReadOnlyButton:true,oldEntry:1};
    }

    await check.waitFor();
    await check.and(b.page.locator(':enabled')).waitFor();
    await b.page.getByTestId('archive-receipt-recovery').getByRole('status')
      .filter({hasText:/^本次没有推进。请先核对已保存位置，不会自动重试翻页。$/}).waitFor();
    assert(await next(b.page).isDisabled()&&await at(b.page,1).isVisible());
    await b.page.waitForFunction(()=>document.activeElement===document.querySelector('[data-testid="archive-receipt-check"]'));
    assert.equal(await b.page.getByTestId('archive-receipt-stop').count(),0,'Do not adopt the peer action as our own');
    if(held){
      const attempt=guarded(b.page,second,sid);
      await check.press('Enter');
      const locked=await attempt;
      assert.equal(locked.status(),409);
      assert.equal((await locked.json()).detail.code,'archive_writer_busy');
      await check.and(b.page.locator(':enabled')).waitFor();
      assert(await next(b.page).isDisabled()&&await at(b.page,1).isVisible());
      justOnce();
      assert((await disk()).equals(original));
      await releaseWriter();
      assert((await advanceA).ok());
      await at(a.page,2).waitFor();
    }
    const published=await disk();
    if(kind==='cursor'){
      const address=snapshot(second,sid);
      await b.page.route(url=>url.origin+url.pathname===address&&url.searchParams.get('check')==='advance',async route=>{
        const genuine=await route.fetch();
        const saved=await genuine.json();
        const source=saved.war_state.history_replay.source_snapshot;
        assert(genuine.ok()&&source.events.length>2);
        source.events=source.events.slice(0,2);
        await route.fulfill({response:genuine,json:saved});
      },{times:1});
      const incomplete=guarded(b.page,second,sid);
      await check.press('Enter');
      const received=await incomplete;
      assert(received.ok()&&(await received.json()).war_state.history_replay.source_snapshot.events.length===2);
      const stillBlocked=check.and(b.page.locator(':enabled'));
      if(candidatePartial){
        await at(b.page,2).waitFor();
        await check.waitFor({state:'hidden'});
        assert((await disk()).equals(published));
        justOnce();
        return {engine,kind,incompleteSnapshotAccepted:true,positionAfterRejectedWrite:2,writesDuringReadback:0};
      }
      await stillBlocked.waitFor();
      assert(await next(b.page).isDisabled()&&await at(b.page,1).isVisible());
      assert((await disk()).equals(published));
      justOnce();
    }
    const recovery=guarded(b.page,second,sid);
    await check.press('Enter');
    assert((await recovery).ok());
    await at(b.page,2).waitFor();
    await check.waitFor({state:'hidden'});
    await b.page.getByRole('alert').filter({hasText:/^已同步到最新保存位置。本次没有推进，请重新选择下一事件。$/}).waitFor();
    await b.page.waitForFunction(()=>document.activeElement?.classList.contains('advance-button'));
    assert((await disk()).equals(published));
    justOnce();
    const explicit=nextResponse(b.page,second,sid);
    await next(b.page).press('Enter');
    assert((await explicit).ok());
    await at(b.page,3).waitFor();
    assert(await at(a.page,2).isVisible());
    assert.deepEqual(b.posts.map(request=>request.body.expected_turn),[0,1]);
    assert.deepEqual(a.posts.map(request=>request.body.expected_turn),[0]);
    assert.deepEqual([...a.errors,...b.errors],[]);
    return {engine,kind,guardedRecovery:true,positionWhileUnresolved:1,positionAfterCheck:2,
      positionAfterExplicitAdvance:3,blockedUntilVerified:true,checkpointUnchangedDuringReadback:true,
      refusalAndSyncNoticesVisible:true,keyboardFocusRestored:true,
      keptOwnAndPeerActionsSeparate:true,guardRejectedWhilePeerWriting:kind==='writer',
      earlierSnapshotUnavailable:kind==='cursor',incompleteSnapshotRejected:kind==='cursor',
      writesDuringReadback:0,pageErrors:[]};
  }finally{
    if(held)await releaseWriter();
    await a.context.close();
    await b.context.close();
  }
}

async function terminal(sid,total){
  const address=snapshot(second,sid);
  const a=await open(sid,first,total-1,390),b=await open(sid,second,total-1,390,terminalTransportFailure);
  const finished=p=>p.getByRole('button',name('固定史料已读完'));
  const check=b.page.getByTestId('archive-receipt-check');
  const disk=()=>readFile(join(folder,'session_dir',sid+'.json'));
  const failedRequests=[];
  b.page.on('requestfailed',request=>{
    if (request.url().startsWith(address)) failedRequests.push([request.method(),request.url(),request.failure()?.errorText]);
  });
  try{
    const prior=await disk();
    const finishing=nextResponse(a.page,first,sid);
    await next(a.page).press('Enter');
    assert((await finishing).ok());
    await at(a.page,total).waitFor();
    await finished(a.page).waitFor();
    const published=await disk();
    assert(!prior.equals(published));

    // A learner brings the old window to the foreground before using its keys.
    // Finish its normal poll so this case isolates the stale cursor, not a
    // simultaneous observer fetch being aborted when the keyboard starts work.
    const refreshedProgress=progressFinished(b.page,second,sid);
    await b.page.bringToFront();
    await refreshedProgress;
    assert(await at(b.page,total-1).isVisible());
    const failed=guarded(b.page,second,sid);
    if (terminalTransportFailure) {
      const dropped=b.page.waitForEvent('requestfailed',{
        predicate:request=>request.method()==='POST'&&request.url()===address+'/next',
      });
      await next(b.page).press('Enter');
      assert((await dropped).failure(),'The transport case did not drop the advance');
    } else {
      const rejected=nextResponse(b.page,second,sid);
      await next(b.page).press('Enter');
      const refusal=await rejected;
      assert(refusal.status()===409&&(await refusal.json()).detail.code==='archive_cursor_changed');
    }
    assert.equal((await failed).status(),503);
    await enabled(check).waitFor();
    assert(await next(b.page).isDisabled()&&await at(b.page,total-1).isVisible());
    await b.page.waitForFunction(()=>document.activeElement?.dataset.testid==='archive-receipt-check');

    const good=guarded(b.page,second,sid);
    await check.press('Enter');
    assert((await good).ok());
    await at(b.page,total).waitFor();
    await finished(b.page).waitFor();
    assert(await finished(b.page).isDisabled()&&await check.count()===0);
    await b.page.waitForFunction(()=>document.activeElement?.dataset.testid==='top-controls');
    assert((await disk()).equals(published));

    await b.page.keyboard.press('Enter');
    const menu=b.page.getByRole('navigation',{name:'工作台菜单'});
    const action=menu.getByRole('button',name('导出紧凑史料存档'));
    const [response,download]=await Promise.all([
      b.page.waitForResponse(r=>r.ok()&&r.url().startsWith(address+'/export?compact=true&')),
      b.page.waitForEvent('download'),action.press('Enter'),
    ]);
    const path=join(folder,'terminal-backup.json');
    await download.saveAs(path);
    const exported=await readFile(path);
    const doc=JSON.parse(exported);
    assert(!await download.failure()&&exported.length>20*1024*1024&&doc.format==='gentactix-session-v2'&&
      doc.session?.id===sid&&doc.session.turn_count===total-1&&
      createHash('sha256').update(exported).digest('hex')===await response.headerValue('x-gentactix-archive-sha256'));

    await b.page.reload();
    await at(b.page,total).waitFor();
    await finished(b.page).waitFor();
    assert(await finished(b.page).isDisabled()&&(await disk()).equals(published));
    assert.deepEqual(a.posts.map(request=>request.body.expected_turn),[total-2]);
    assert.deepEqual(b.posts.map(request=>request.body.expected_turn),[total-2]);
    assert.deepEqual([...a.errors,...b.errors],[]);
    return {engine,kind:terminalTransportFailure?'terminal-lost-response':'terminal',
      visibleWhileUnconfirmed:total-1,verifiedFinal:total,width:390,
      completedButtonDisabled:true,focusRestoredToReadingActions:true,readOnlyCheckAndReopen:true,
      exportBytes:exported.length,exportCursor:doc.session.turn_count,exportDigestMatches:true,pageErrors:[]};
  }catch(error){
    console.error(JSON.stringify({failedRequests,pageErrors:b.errors,writeAttempts:b.posts.length}));
    await b.page.screenshot({path:join(folder,'terminal-failure.png'),timeout:2500}).catch(()=>{});
    throw error;
  }finally{
    await a.context.close();
    await b.context.close();
  }
}

try{
  console.log(JSON.stringify(terminalTotal ? [await terminal(archives[0],terminalTotal)] :
    [await conflict(archives[0],'cursor'),await conflict(archives[1],'writer')]));
}finally{await browser.close();}
