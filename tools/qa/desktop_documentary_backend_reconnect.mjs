import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {api,debug,sid,out,checkpoint,baseline,otherId}=JSON.parse(raw);
assert([api,debug].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const {chromium}=createRequire(import.meta.url)(modulePath);
const browser=await chromium.connectOverCDP(debug);
const page=browser.contexts()[0].pages().find(page=>page.url().startsWith('file://'));
assert(page);
page.setDefaultTimeout(15000);
const address=api+'/api/sessions/'+sid;
assert.equal(await page.evaluate(()=>window.gentactix.backendUrl),api);
const advance=page.getByRole('button',{name:'推进下一史料事件',exact:true});
const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
const status=page.getByTestId('desktop-backend-recovery');
const checkpointBytes=()=>readFile(checkpoint);
const posts=[],errors=[];
let snapshotFaults=0,cancelled=0;
page.on('request',r=>{
  if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) posts.push(r);
});
page.on('requestfailed',r=>{if(r.url()===address+'/next') cancelled++;});
page.on('pageerror',e=>errors.push(e.message));
page.on('console',m=>{if(m.type()==='error' && /TypeError|reading 'filter'|null.*filter|filter.*null/.test(m.text())) errors.push(m.text());});
await page.route(url=>/^https?:/.test(url.protocol) && url.origin!==api,r=>r.abort());
await page.reload({waitUntil:'domcontentloaded'});
await page.getByRole('tab',{name:/已保存战局/}).click();
await page.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
await entry(1).waitFor();
await page.locator('.workspace-quick-actions .advance-button:not(:disabled)').waitFor();
const initial=await checkpointBytes();
const connectionTarget = otherId ? (await (await page.request.get(address)).json()).archive_identity : null;
const foreign = otherId ? {...(await (await page.request.get(api+'/api/sessions/'+otherId)).json()),session_id:sid} : null;
if (foreign) {
  assert.equal(foreign.archive_identity.dataset_hash,connectionTarget.dataset_hash);
  assert.notEqual(foreign.archive_identity.instance,connectionTarget.instance);
}

const deferred=()=>{
  let resolve;
  const promise=new Promise(r=>{resolve=r;});
  return {promise,resolve};
};
const committed=deferred(),release=deferred(),completed=deferred();
await page.route(address+'/next',async route=>{
  try {
    const response=await route.fetch();
    assert(response.ok() && (await response.json()).turn_count===1);
    committed.resolve(true);
    await release.promise;
    try { await route.fulfill({response}); }
    catch { /* The renderer can abort receiving this already committed response. */ }
  } catch(e) {
    committed.resolve(e);
  } finally { completed.resolve(); }
},{times:1});

try {
  await advance.click();
  const captured=await committed.promise;
  if(captured instanceof Error) throw captured;
  const saved=await checkpointBytes();
  assert(!initial.equals(saved) && await entry(1).isVisible());
  await writeFile(join(out,'advance-awaiting-reply'),'Backend committed entry 2.\n');
  await status.getByText('本机后端已退出。',{exact:true}).waitFor();
  assert(await advance.isDisabled() && await entry(1).isVisible());

  if (foreign) {
    const isPlain = url => url.href===address;
    const isBound = url => url.origin+url.pathname===address && !url.searchParams.has('check') &&
      url.searchParams.get('expected_archive_instance')===connectionTarget.instance &&
      url.searchParams.get('expected_dataset_hash')===connectionTarget.dataset_hash;
    const resumeMarker = join(checkpoint,'../../last-session.json');
    const selection = await readFile(resumeMarker);
    const otherCheckpoint = join(checkpoint,'../'+otherId+'.json');
    const otherBytes = await readFile(otherCheckpoint);
    let plain=0, guarded=0;
    function wrong(match, bound) {
      return page.route(match, route=>{
        if (bound) guarded++; else plain++;
        return route.fulfill({status:200,json:foreign});
      },{times:1});
    }
    await wrong(isPlain,false);
    if (!baseline) await wrong(isBound,true);
    await status.getByRole('button',{name:'重启本机后端',exact:true}).click();
    if (baseline) {
      await page.getByTestId('archive-was-replaced').waitFor();
      assert(!await page.getByTestId('map-workbench').count());
      assert.equal(plain,1);
      assert.equal(guarded,0);
    } else {
      const retry=status.getByRole('button',{name:'重试读取存档',exact:true});
      await retry.waitFor();
      assert.equal(plain,1);
      assert.equal(guarded,1);
      assert(await entry(1).isVisible() && await advance.isDisabled());
      assert(!await page.getByTestId('archive-was-replaced').count());
      release.resolve();
      await completed.promise;
      await wrong(isPlain,false);
      const proof = page.waitForResponse(r=>isBound(new URL(r.url())) && r.ok());
      await retry.press('Enter');
      const recovered = await (await proof).json();
      assert.deepEqual(recovered.archive_identity,connectionTarget);
      await status.waitFor({state:'hidden'});
      await entry(2).waitFor();
      assert.equal(plain,2);
    }
    release.resolve();
    await completed.promise;
    assert((await checkpointBytes()).equals(saved));
    assert((await readFile(otherCheckpoint)).equals(otherBytes));
    assert((await readFile(resumeMarker)).equals(selection));
    assert.equal(posts.length,1);
    assert.equal(cancelled,1);
    assert.deepEqual(errors,[]);
    await writeFile(join(out,'browser-result.json'),JSON.stringify({misroutedSnapshotClosedReader:baseline,
      guardedWrongSnapshotPreservedPriorView:!baseline, retryRecoveredEntry:baseline?null:2,
      sourceAndForeignCheckpointsUnchanged:true,nativeSelectionUnchanged:true,rendererWritesDuringReconnect:0,
      cancelledOldResponse:true,pageErrors:errors},null,2)+'\n');
    process.exit(0);
  }

  await page.route(address,async route=>{
    const response=await route.fetch();
    assert(response.ok());
    const snapshot=await response.json();
    assert.equal(snapshot.turn_count,1);
    snapshot.notices=null;
    snapshotFaults++;
    await route.fulfill({response,json:snapshot});
  },{times:1});
  const malformed=page.waitForResponse(r=>r.url()===address && r.ok());
  await status.getByRole('button',{name:'重启本机后端',exact:true}).click();
  await malformed;
  const retry=status.getByRole('button',{name:'重试读取存档',exact:true});
  let result;
  if(baseline) {
    await status.waitFor({state:'hidden'});
    await page.waitForFunction(()=>document.querySelector('.workspace-clock')?.textContent.includes('史料事件 2'));
    assert.equal(await retry.count(),0);
    release.resolve();
    await completed.promise;
    assert((await checkpointBytes()).equals(saved));
    result={invalidSnapshotAdopted:true,retryOffered:false,checkpointUnchangedOnReconnect:true,consoleOrPageErrors:errors.length};
  } else {
    await retry.waitFor();
    assert(await entry(1).isVisible() && await advance.isDisabled());
    release.resolve();
    await completed.promise;
    assert(await retry.isVisible() && await entry(1).isVisible());
    assert((await checkpointBytes()).equals(saved));
    assert.equal(posts.length,1);
    assert.equal(cancelled,1);
    await retry.click();
    await status.waitFor({state:'hidden'});
    await entry(2).waitFor();
    assert((await checkpointBytes()).equals(saved));
    assert.equal(posts.length,1);
    await advance.click();
    await entry(3).waitFor();
    assert.equal(posts.length,2);
    assert.deepEqual(posts.map(r=>r.postDataJSON().expected_turn),[0,1]);
    assert.deepEqual(errors,[]);
    result={invalidSnapshotAdopted:false,retryOffered:true,lastViewPreserved:true,lateReplyCancelled:true,
      checkpointUnchangedOnReconnect:true,readOnlyRetryRestoredEntry:2,explicitNextEntry:3,pageErrors:errors.length};
  }
  assert.equal(snapshotFaults,1);
  await writeFile(join(out,'browser-result.json'),JSON.stringify({...result,injectedSnapshots:snapshotFaults},null,2)+'\n');
} finally {
  release.resolve();
}
// Disconnect the test client. The Python owner verifies the same desktop is
// still running and shuts it down normally after collecting the result.
process.exit(0);
