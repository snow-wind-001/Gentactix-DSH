import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [modulePath,raw]=process.argv.slice(2);
const {engine,front,api,out,a,b,cancelMode}=JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert([a,b].every(id=>/^[a-f0-9]{12}$/.test(id)) && a!==b);
const baseline=cancelMode==='baseline';
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const errors=[], sentCancels=[];
const archive=id=>api+'/api/sessions/'+id;
const checkpoint=id=>readFile(join(out,'session_dir',id+'.json'));
const gate=api+'/__qa/documentary-wait';
const apiClient=await browser.newContext();
const client=apiClient.request;
const next=page=>page.getByRole('button',{name:'推进下一史料事件',exact:true});
const cancel=page=>page.locator('.workspace-command-bar').getByRole('button',{name:/^(取消|停止重试)$/});
const entry=(page,n)=>page.locator('.workspace-clock').getByText(`史料事件 ${n}`,{exact:true});
const enabled=page=>page.locator(':enabled');
const progress=id=>archive(id)+'/progress';

async function open(id){
  const context=await browser.newContext({viewport:{width:390,height:844}});
  context.setDefaultTimeout(12000);
  await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
  const page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',r=>{
    if(r.method()==='POST' && r.url().startsWith(api+'/api/sessions/') && r.url().endsWith('/cancel'))
      sentCancels.push({path:r.url(),body:r.postDataJSON()});
  });
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator('[data-session-id="'+id+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
  await entry(page,1).waitFor();
  await next(page).and(enabled(page)).waitFor();
  return {context,page};
}

const status=async id=>(await (await client.get(progress(id))).json());
const release=async()=>assert((await client.post(gate)).ok());
async function observe(page,id){
  // Let the browser receive actual progress, not just the probe's API read.
  await page.waitForFunction(async ({url,gate})=>(await (await fetch(gate)).json()).entered &&
    (await (await fetch(url)).json()).active,{url:progress(id),gate});
  await page.getByTestId('operation-progress').waitFor();
  const reading=await page.waitForResponse(async r=>r.url()===progress(id) && r.ok() && (await r.json()).active);
  return reading.json();
}

try {
  const one=await open(a);
  let localPending;
  const queued=new Promise(resolve=>{localPending=resolve;});
  await one.page.route(archive(a)+'/next',async route=>{
    if(route.request().method()!=='POST')return route.continue();
    localPending(route.request().postDataJSON());
    // Nothing from this window has arrived at the server yet.
    return new Promise(()=>{});
  });
  await next(one.page).and(enabled(one.page)).press('Enter');
  const firstBody=await queued;
  const peerId='00112233445566778899aabbccddeeff';
  const other=client.post(archive(a)+'/next',{data:{expected_turn:0,archive_advance_request_id:peerId}});
  const owner=await observe(one.page,a);
  if(baseline){
    const reply=one.page.waitForResponse(r=>r.url()===archive(a)+'/cancel' && r.request().method()==='POST');
    await cancel(one.page).and(enabled(one.page)).press('Enter');
    assert((await (await reply).json()).accepted);
    assert.equal(sentCancels[0].body.operation_id,owner.operation_id);
  }else{
    assert.match(firstBody.archive_advance_request_id,/^[a-f0-9]{32}$/);
    assert.notEqual(firstBody.archive_advance_request_id,peerId);
    assert.equal(owner.progress.archive_advance_request_id,peerId);
    assert(await cancel(one.page).isDisabled());
    await cancel(one.page).press('Enter');
    assert.equal(sentCancels.length,0);
  }
  await release();
  assert.equal((await other).status(),baseline?409:200);
  await one.context.close();
  assert((await client.post(gate+'/reset')).ok());

  const two=await open(b);
  const initial=JSON.parse(await checkpoint(b));
  const first=two.page.waitForResponse(r=>r.url()===archive(b)+'/next' && r.request().method()==='POST');
  await next(two.page).and(enabled(two.page)).press('Enter');
  const running=await observe(two.page,b);
  await cancel(two.page).and(enabled(two.page)).waitFor();
  const failStatus=route=>route.request().method()==='GET'?route.fulfill({status:503,json:{detail:'进度暂不可用'},
    headers:{'access-control-allow-origin':front}}):route.continue();
  await two.page.route(progress(b),failStatus);
  await two.page.getByTestId('operation-status-offline').waitFor();
  if(baseline){
    assert(await cancel(two.page).isDisabled());
    assert((await status(b)).active);
    await two.page.screenshot({path:join(out,'baseline-status-loss.png')});
    await release();
    assert.equal((await first).status(),200);
  }else{
    assert(await cancel(two.page).isEnabled());
    const stopped=two.page.waitForResponse(r=>r.url()===archive(b)+'/cancel' && r.request().method()==='POST');
    await cancel(two.page).press('Enter');
    assert((await (await stopped).json()).accepted);
    assert.deepEqual(sentCancels,[{path:archive(b)+'/cancel',body:{operation_id:running.operation_id}}]);
    await release();
    const cancelled=await first;
    assert.equal(cancelled.status(),409);
    assert.equal((await cancelled.json()).detail.code,'documentary_advance_cancelled');
    await entry(two.page,1).waitFor();
    const saved=JSON.parse(await checkpoint(b));
    const {failed_operations:before=[],...beforeReading}=initial.session;
    const {failed_operations:after=[],...afterReading}=saved.session;
    assert.deepEqual(afterReading,beforeReading);
    assert.deepEqual(saved.definitions,initial.definitions);
    assert.deepEqual(saved.definition_refs,initial.definition_refs);
    assert.deepEqual(after.slice(0,-1),before);
    assert.equal(after.length,before.length+1);
    const audit=after.at(-1);
    assert(audit.cancelled===true && audit.status==='not_committed' && audit.operation_id===running.operation_id);
    assert.match(audit.error,/讲解已取消/);
    await two.page.waitForFunction(()=>document.activeElement?.matches('.workspace-command-bar .advance-button:enabled'));
    await two.page.unroute(progress(b),failStatus);
    await two.page.reload();
    await entry(two.page,1).waitFor();
    const restored=await status(b);
    assert.equal(restored.last_operation?.outcome,'cancelled');
    assert.equal(restored.last_operation?.operation_id,running.operation_id);
    const retried=two.page.waitForResponse(r=>r.url()===archive(b)+'/next' && r.request().method()==='POST');
    await next(two.page).and(enabled(two.page)).press('Enter');
    assert.equal((await retried).status(),200);
    await entry(two.page,2).waitFor();
  }
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify(baseline ? {engine,peerCancelledByWrongWindow:true,ownCancelDisabledDuringStatusLoss:true}
    : {engine,peerCancelPrevented:true,matchedOnlyOneCancel:true,ownCancelWithStatusUnavailable:true,focusReturnedToAdvance:true,
       readingStateUnchangedAfterCancel:true,cancelAuditPreserved:true,nativeAbortReportedAsCancellation:true,
       manualRetryReached:2,pageErrors:errors}));
} finally {
  await client.post(gate).catch(()=>{});
  await browser.close();
}
