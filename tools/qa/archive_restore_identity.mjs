import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [modulePath,raw] = process.argv.slice(2);
const {front,api,folder,a,b,fixedPair,replacementId,engine,baseline} = JSON.parse(raw);
const origins = new Set([front,api]);
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const archive = id => api+'/api/sessions/'+id;
const headers = {'Access-Control-Allow-Origin':front};

async function exercise(sid,other,replace=false) {
  const context = await browser.newContext({viewport:{width:390,height:844}});
  const address = archive(sid);
  const url = front+'/?backend='+encodeURIComponent(api);
  const current = response=>new URL(response.url()).origin+new URL(response.url()).pathname===address;
  const plain = u=>u.href===address;
  const errors=[],writes=[];
  const attach = async () => {
    const p = await context.newPage();
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>{
      if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.method());
    });
    return p;
  };
  const fetch = async id => {
    const response=await context.request.get(archive(id));
    assert(response.ok());
    return response.json();
  };
  const bytes = id=>readFile(join(folder,'session_dir',id+'.json'));
  const original=await bytes(sid);
  const originalOther=other && await bytes(other);
  const saved=await fetch(sid);
  const expected=saved.archive_identity;
  const bound = u => u.origin+u.pathname===address && !u.searchParams.has('check') &&
    u.searchParams.get('expected_archive_instance')===expected.instance &&
    u.searchParams.get('expected_dataset_hash')===expected.dataset_hash;
  const openSaved=async p=>{
    const row=p.locator('[data-session-id="'+sid+'"] .open-battle');
    await row.waitFor({state:'attached'});
    await p.getByRole('tab',{name:/已保存战局/}).click();
    await p.locator('#launch-tab-recent[aria-selected="true"]').waitFor();
    await row.click();
  };
  const entry=(p,n)=>p.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const currentEntry=saved.turn_count+1;

  try {
    await context.route(u=>!origins.has(u.origin),r=>r.abort());
    let page=await attach();
    await page.goto(url);
    await openSaved(page);
    await entry(page,currentEntry).waitFor();
    const pointer = p=>p.evaluate(({sid,instance})=>{
      return Object.keys(localStorage).some(k=>k.startsWith('gentactix-session-binding:') &&
        localStorage.getItem(k)?.includes(sid) && localStorage.getItem(k)?.includes(instance));
    },{sid,instance:expected.instance});
    await page.waitForFunction(({sid,instance})=>Object.keys(localStorage).some(k=>k.startsWith('gentactix-session-binding:') &&
      localStorage.getItem(k)?.includes(sid) && localStorage.getItem(k)?.includes(instance)),{sid,instance:expected.instance});
    await page.close();
    page=await attach();
    const ws=page.getByTestId('map-workbench');
    const replaced=page.getByTestId('archive-was-replaced');
    const reply=(pattern,payload)=>page.route(pattern,route=>route.fulfill({status:200,json:payload,headers}),{times:1});
    if (replace) {
      const restarted = await context.request.post(address+'/init',{data:{
        expected_turn:saved.turn_count,expected_archive_instance:expected.instance,expected_dataset_hash:expected.dataset_hash,
      }});
      assert(restarted.ok());
      const changed = await fetch(sid);
      assert.equal(changed.turn_count,0);
      assert.notEqual(changed.archive_identity.instance,expected.instance);
      const replacement=await bytes(sid);
      const proof=page.waitForResponse(r=>current(r) && bound(new URL(r.url())) && r.status()===409);
      await page.goto(url);
      assert.equal((await (await proof).json()).detail.code,'archive_identity_changed');
      await replaced.waitFor();
      assert(await pointer(page) && !await ws.count());
      await openSaved(page);
      await entry(page,1).waitFor();
      assert((await bytes(sid)).equals(replacement) && !replacement.equals(original));
      assert.deepEqual({errors,writes},{errors:[],writes:[]});
      return {realReplacementRejectedAutomaticOpen:true, guardedReplacementConfirmed:true, entryAfterReopen:1,writes:0,pageErrors:[]};
    }
    const foreign={...(await fetch(other)),session_id:sid};
    assert.equal(foreign.archive_identity.dataset_hash,expected.dataset_hash);
    assert.notEqual(foreign.archive_identity.instance,expected.instance);
    await reply(plain,foreign);
    if (!baseline) await reply(bound,foreign);
    await page.goto(url);
    if (baseline) {
      await replaced.waitFor();
      assert(!await ws.count() && await pointer(page));
    } else {
      const retry=page.getByRole('alert').filter({hasText:'已保留存档标识'}).getByRole('button',{name:'重新连接',exact:true});
      await retry.waitFor();
      assert(!await replaced.count() && !await ws.count() && await pointer(page));
      // A second attempt has a valid older success body but no identity.
      // Restore through a real guarded request, not by discarding the binding.
      const older={...saved};
      delete older.archive_identity;
      await reply(plain,older);
      const proof=page.waitForResponse(r=>current(r) && bound(new URL(r.url())) && r.ok());
      await retry.press('Enter');
      const recovered = await (await proof).json();
      assert.deepEqual(recovered.archive_identity,expected);
      await entry(page,currentEntry).waitFor();
      assert(await pointer(page));

      // Hold the new second read, then deliberately choose the other archive.
      // A late recovery must not replace that newer choice.
      await page.close();
      page=await attach();
      const foreignExpected=foreign.archive_identity;
      let seen, unblock, finish;
      const started=new Promise(resolve=>{seen=resolve;});
      const gate=new Promise(resolve=>{unblock=resolve;});
      const done=new Promise(resolve=>{finish=resolve;});
      await reply(plain,foreign);
      await page.route(bound,async route=>{
        try {
          const real=await route.fetch();
          assert(real.ok() && (await real.json()).archive_identity.instance===expected.instance);
          seen();
          await gate;
          try { await route.fulfill({response:real}); } catch { /* Manual open may have aborted it. */ }
        } finally { finish(); }
      },{times:1});
      try {
        await page.goto(url);
        await started;
        const row=page.locator('[data-session-id="'+other+'"] .open-battle');
        await row.waitFor({state:'attached'});
        await page.getByRole('tab',{name:/已保存战局/}).click();
        await page.locator('#launch-tab-recent[aria-selected="true"]').waitFor();
        await row.click();
        await entry(page,foreign.turn_count+1).waitFor();
        await page.waitForFunction(({id,instance})=>Object.keys(localStorage).some(k=>
          k.startsWith('gentactix-session-binding:') && localStorage.getItem(k)?.includes(id) &&
          localStorage.getItem(k)?.includes(instance)),{id:other,instance:foreignExpected.instance});
      } finally { unblock(); }
      await done;
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
      assert(await entry(page,foreign.turn_count+1).isVisible() && !await pointer(page));
    }
    assert((await bytes(sid)).equals(original) && (await bytes(other)).equals(originalOther));
    assert.deepEqual({errors,writes},{errors:[],writes:[]});
    return {falseReplacementShown:baseline,bothMisroutedRepliesRejected:!baseline,
      missingIdentityRetriedWithBinding:!baseline,selectionPreserved:true,
      manualChoiceSurvivedGuardedReply:!baseline,restoredEntry:baseline?null:currentEntry,writes:0,pageErrors:[]};
  } finally {
    await context.close();
  }
}

try {
  const fixed=await exercise(...fixedPair);
  const documentary=await exercise(b,a);
  const replacement=replacementId ? await exercise(replacementId,undefined,true) : null;
  process.stdout.write(JSON.stringify({engine,fixed,documentary,replacement}));
} finally {
  await browser.close();
}
