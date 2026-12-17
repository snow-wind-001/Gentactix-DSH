import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,folder,replaceId,desktopId,engine,baseline}=JSON.parse(raw);
const origins=new Set([front,api]);
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch();
const sessions=api+'/api/sessions';
const deferred=()=>{
  let resolve;
  const promise=new Promise(r=>{resolve=r;});
  return {promise,resolve};
};

async function exercise(sid, desktop) {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  if(desktop) await page.addInitScript(api=>{
    let listener;
    const status=(phase)=>({phase,reason:phase==='ready'?'':'exited',canRestart:phase!=='ready'});
    // Simulate only native status delivery. All archive reads and writes
    // still use the real isolated API and its on-disk checkpoints.
    window.gentactix={backendUrl:api,backendStatus:async()=>status('ready'),
      onBackendState:callback=>{listener=callback;return()=>{listener=undefined;};}};
    window.qaBackendStatus=phase=>listener(status(phase));
  },api);
  const address=sessions+'/'+sid;
  const checkpoint=()=>readFile(join(folder,'session_dir',sid+'.json'));
  const writes=[],errors=[];
  let cancelled=0;
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.url().startsWith(sessions) && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  page.on('requestfailed',r=>{if(r.url()===address+'/next') cancelled++;});
  const fetchSaved=async()=>{
    const response=await page.request.get(address);
    assert(response.ok());
    return response.json();
  };
  const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const row=page.locator('[data-session-id="'+sid+'"]').locator('.open-battle');
  const open=async n=>{
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await row.click();
    await entry(n).waitFor();
    await page.waitForFunction(()=>{
      const button=document.querySelector('.workspace-quick-actions .advance-button');
      return button && !button.disabled;
    });
  };
  const committed=deferred(),release=deferred(),delivered=deferred();
  try {
    if(desktop) {
      const saved=await fetchSaved();
      const reset=await page.request.post(address+'/init',{data:{expected_turn:saved.turn_count,
        expected_dataset_hash:saved.archive_identity.dataset_hash,expected_archive_instance:saved.archive_identity.instance}});
      assert(reset.ok() && (await reset.json()).turn_count===0);
    }
    const initial=await fetchSaved();
    const bound={expected_dataset_hash:initial.archive_identity.dataset_hash,
      expected_archive_instance:initial.archive_identity.instance};
    await page.goto(front+'/?backend='+api);
    await open(initial.turn_count+1);
    await page.route(address+'/next',async route=>{
      try {
        const response=await route.fetch();
        assert(response.ok());
        const snapshot=await response.json();
        committed.resolve(snapshot);
        await release.promise;
        try {
          await route.fulfill({response});
          delivered.resolve(true);
        } catch {
          delivered.resolve(false);
        }
      } catch(e) {
        committed.resolve(e);
        delivered.resolve(false);
      }
    },{times:1});
    await page.getByRole('button',{name:'推进下一史料事件',exact:true}).click();
    const old=await committed.promise;
    if(old instanceof Error) throw old;
    assert.equal(old.turn_count,initial.turn_count+1);
    assert.deepEqual(old.archive_identity,initial.archive_identity);
    assert(await entry(initial.turn_count+1).isVisible());
    let actualEntry;
    if(desktop) {
      const indicator=page.getByTestId('desktop-backend-recovery');
      await page.evaluate(()=>window.qaBackendStatus('offline'));
      await indicator.getByText('本机后端已退出。',{exact:true}).waitFor();
      const later=await page.request.post(address+'/next',{data:{...bound,expected_turn:old.turn_count}});
      assert(later.ok() && (await later.json()).turn_count===2);
      await page.evaluate(()=>window.qaBackendStatus('ready'));
      await indicator.waitFor({state:'hidden'});
      actualEntry=3;
      await entry(actualEntry).waitFor();
    } else {
      const reset=await page.request.post(address+'/init',{data:{...bound,expected_turn:old.turn_count}});
      assert(reset.ok());
      const updated=await reset.json();
      assert.equal(updated.turn_count,0);
      assert.notEqual(updated.archive_identity.instance,initial.archive_identity.instance);
      assert.equal(updated.archive_identity.dataset_hash,initial.archive_identity.dataset_hash);
      await page.getByTestId('archive-was-replaced').waitFor();
      await open(1);
      actualEntry=1;
    }

    const latest=await fetchSaved();
    const bytes=await checkpoint();
    release.resolve();
    const proxyFulfilledOldReply=await delivered.promise;
    const oldEntry=old.turn_count+1;
    if(baseline) {
      await entry(oldEntry).waitFor();
      assert(proxyFulfilledOldReply && actualEntry!==oldEntry);
    } else {
      await page.waitForFunction(()=>!document.querySelector('.workspace-quick-actions .advance-button')?.disabled);
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
      assert(await entry(actualEntry).isVisible() && !await entry(oldEntry).count());
      assert.equal(cancelled,1);
      assert.deepEqual(errors,[]);
    }
    const after=await fetchSaved();
    assert.deepEqual(after.archive_identity,latest.archive_identity);
    assert.equal(after.turn_count,actualEntry-1);
    assert((await checkpoint()).equals(bytes));
    assert.equal(writes.length,1);
    assert.equal(writes[0].url(),address+'/next');
    return {savedEntry:actualEntry,visibleEntry:baseline?oldEntry:actualEntry,ignoredOldReply:!baseline,
      proxyFulfilledOldReply,cancelledRequests:cancelled,browserPosts:writes.length,checkpointUnchanged:true,pageErrors:errors.length};
  } finally {
    release.resolve();
    await context.close();
  }
}

try {
  process.stdout.write(JSON.stringify({engine,replacedArchive:await exercise(replaceId,false),
    desktopStatusReconnect:await exercise(desktopId,true)}));
} finally {
  await browser.close();
}
