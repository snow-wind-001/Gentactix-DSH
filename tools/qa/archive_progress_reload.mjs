import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [modulePath,raw] = process.argv.slice(2);
const {front,api,engine,out,baseline,peerFirst} = JSON.parse(raw);
const allowed = new Set([front,api]);
assert([...allowed].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const page = await browser.newPage({viewport:{width:390,height:844}});
await page.route(url=>!allowed.has(url.origin),route=>route.abort());
await page.addInitScript(()=>{
  const record = (kind,message) => {
    const key = 'gtx-qa-js-faults';
    const previous = JSON.parse(sessionStorage.getItem(key) ?? '[]');
    previous.push({kind,message});
    sessionStorage.setItem(key,JSON.stringify(previous));
  };
  window.addEventListener('error',event=>record('error',event.message??''));
  window.addEventListener('unhandledrejection',event=>record('unhandledrejection',String(event.reason)));
});

const startPath = api+'/api/sessions/fixed-launch';
const writes=[], diagnostic=[], initialReads=[], pending = new Set(), failedReads=[];
let phase='launch', sid='';
const progressPath = () => api+'/api/sessions/'+sid+'/progress';
const gatePath = () => api+'/__qa/progress-reload/'+sid;
const gatePost = async mode => assert((await page.request.post(gatePath()+'?action='+mode)).ok());
const gateStatus = async () => {
  const response = await page.request.get(gatePath());
  assert(response.ok());
  return response.json();
};
const untilGate = async condition => {
  const deadline = Date.now()+12000;
  do {
    const value = await gateStatus();
    if(condition(value)) return value;
    await new Promise(resolve=>setTimeout(resolve,35));
  } while(Date.now()<deadline);
  throw new Error('The isolated progress gate did not reach the expected state');
};
const digest = async () => createHash('sha256').update(
  await readFile(join(out,'session_dir',sid+'.json'))).digest('hex');
const progressResponse = status => page.waitForResponse(r=>r.url()===progressPath() &&
    r.status()===status && r.request().method()==='GET');
const first = page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
const canAdvance = page.getByRole('button',{name:'推进下一史料事件',exact:true}).and(page.locator(':enabled'));
const offline = page.getByTestId('operation-status-offline');

page.on('pageerror',error=>diagnostic.push({phase,message:error.message,stack:error.stack}));
page.on('request',request=>{
  if(request.url().startsWith(api+'/api/') && !['GET','HEAD','OPTIONS'].includes(request.method())) writes.push(request.url());
  if(request.method()==='GET' && request.url()===progressPath()) {
    pending.add(request);
    if(phase==='launch') initialReads.push(request);
  }
});
page.on('requestfinished',request=>pending.delete(request));
page.on('requestfailed',request=>{
  if(pending.delete(request)) failedReads.push({request, message:request.failure()?.errorText ?? ''});
});

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().press('Enter');
  await page.getByRole('button',{name:'阅读固定史料',exact:true}).press('Enter');
  const edition = page.getByLabel('回溯史料版本',{exact:true});
  await edition.locator('option[value="1.4.0"]').waitFor({state:'attached'});
  await edition.selectOption('1.4.0');
  await page.route(startPath,async route=>{
    sid = route.request().postDataJSON().launch_id.slice(0,12);
    assert(/^[a-f0-9]{12}$/.test(sid));
    await gatePost('hold');
    await route.continue();
  },{times:1});
  const [created] = await Promise.all([
    page.waitForResponse(r=>r.url()===startPath && r.request().method()==='POST'),
    page.getByTestId('launch-start').press('Enter'),
  ]);
  assert(created.ok());
  const snapshot = await created.json();
  assert.equal(snapshot.session_id,sid);
  const initialDigest = await digest();
  await first.waitFor();
  const before = await untilGate(state=>state.waiting>0 && pending.size>0);
  const oldCalls = new Set(pending);
  assert(oldCalls.size>0);
  if (!baseline) assert.equal(initialReads.length,1,'Fresh launch sent extra status reads during local handoff');

  if(peerFirst) {
    // No status response has reached this fresh workbench. Another client
    // advances this same sealed archive while the first poll is held.
    phase='peer-ahead';
    await canAdvance.waitFor();
    const next = api+'/api/sessions/'+sid+'/next';
    const peer = await page.request.post(next,{data:{expected_turn:0,
      expected_archive_instance:snapshot.archive_identity.instance,
      expected_dataset_hash:snapshot.archive_identity.dataset_hash}});
    assert.equal(peer.status(),200);
    assert.equal((await peer.json()).turn_count,1);
    const advancedDigest = await digest();
    assert.notEqual(advancedDigest,initialDigest);
    const [stale] = await Promise.all([page.waitForResponse(r=>r.url()===next && r.request().method()==='POST'),
      canAdvance.press('Enter')]);
    assert.equal(stale.status(),409);
    assert.equal((await stale.json()).detail.code,'archive_cursor_changed');
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    await gatePost('pass');
    await canAdvance.waitFor();
    assert.deepEqual(writes,[startPath,next]);
    assert.equal(await digest(),advancedDigest);
    assert.deepEqual(diagnostic,[]);
    const domErrors = await page.evaluate(()=>JSON.parse(sessionStorage.getItem('gtx-qa-js-faults') ?? '[]'));
    assert.deepEqual(domErrors,[]);
    console.log(JSON.stringify({engine,sid,entry:2,initialDigest:advancedDigest,peerFirst:true,
      startupProgressReads:initialReads.length,staleRequestRejected:true,duplicateAdvance:false,domErrors}));
  } else {
    phase='reload';
    await page.reload({waitUntil:'domcontentloaded'});
    await first.waitFor();
    // Chromium can discard the old document's network events. The ASGI
    // disconnect of the held request is the actual cancellation evidence.
    const after = await untilGate(state=>state.disconnected>before.disconnected && state.waiting>0);
    const cancelledEvents = failedReads.filter(event=>oldCalls.has(event.request));
    assert(cancelledEvents.every(event=>/cancel|abort|binding_aborted/i.test(event.message)));
    const resumed = progressResponse(200);
    await gatePost('pass');
    assert.equal((await (await resumed).json()).session_id,sid);
    await canAdvance.waitFor();
    await offline.waitFor({state:'hidden'});

    // A live transport response is not treated like a retired document.
    phase='live-failure';
    const failed = progressResponse(503);
    await gatePost('fail');
    await failed;
    await offline.filter({hasText:'进度暂不可用'}).waitFor();
    await first.waitFor();
    await canAdvance.waitFor();
    const healthy = progressResponse(200);
    await gatePost('pass');
    assert.equal((await (await healthy).json()).session_id,sid);
    await offline.waitFor({state:'hidden'});

    const domErrors = await page.evaluate(()=>JSON.parse(sessionStorage.getItem('gtx-qa-js-faults') ?? '[]'));
    assert.deepEqual(domErrors,[]);
    // WebKit reports its own aborted navigation transport as a JavaScript-level
    // *console log*. Accept only this exact poll, only for the retired document,
    // and only after proving server disconnect and no DOM errors.
    const navigationDiagnostics = diagnostic.filter(note=>engine==='webkit' && note.phase==='reload' &&
      note.stack?.split('\n')[0] === 'Fetch API cannot load '+progressPath()+' due to access control checks.');
    assert.equal(diagnostic.length,navigationDiagnostics.length,JSON.stringify(diagnostic));
    assert(navigationDiagnostics.length<=oldCalls.size);
    assert.deepEqual(writes,[startPath]);
    assert.equal(await digest(),initialDigest);
    console.log(JSON.stringify({engine,baseline,sid,entry:1,initialDigest,startupProgressReads:initialReads.length,
      oldReadCancelled:true,serverDisconnectionsDuringReload:after.disconnected-before.disconnected,
      browserCancellationEvents:cancelledEvents.length,
      reloadedWithNoExtraWrites:true,real503Reported:true,progressResumed:true,
      domErrors,webKitNavigationDiagnostics:navigationDiagnostics.length}));
  }
} catch(error) {
  console.error(JSON.stringify({phase,diagnostic,writes,startupProgressReads:initialReads.length}));
  await page.screenshot({path:join(out,'failure.png'),timeout:2000}).catch(()=>{});
  throw error;
} finally {
  await browser.close();
}
