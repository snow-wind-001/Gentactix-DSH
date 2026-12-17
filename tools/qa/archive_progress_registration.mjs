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

async function exercise(sid,other,replace=false) {
  const context = await browser.newContext({viewport:{width:390,height:844}});
  await context.route(u=>!origins.has(u.origin),r=>r.abort());
  const page=await context.newPage();
  const address=archive(sid);
  const isPosition=url=>url.origin+url.pathname===address+'/history-position';
  const isStatus=url=>url.origin+url.pathname===address+'/progress' && !url.search;
  const bytes=id=>readFile(join(folder,'session_dir',id+'.json'));
  const json=async url=>{
    const r=await context.request.get(url);
    assert(r.ok());
    return r.json();
  };
  const errors=[],writes=[],checks=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    const parsed=new URL(r.url());
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.method());
    if (r.method()==='GET' && isPosition(parsed)) checks.push(parsed.searchParams);
  });
  const down=page.getByTestId('operation-status-offline');
  const replaced=page.getByTestId('archive-was-replaced');
  const ws=page.getByTestId('map-workbench');
  const preview=page.getByTestId('archival-preview-heading');
  const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const heading=page.getByTestId('history-replay').locator('.entry-heading + p');
  const reply=(test,status,payload)=>page.route(test,route=>route.fulfill({
    status,json:payload,headers:{'Access-Control-Allow-Origin':front},
  }),{times:1});
  const open=async()=>{
    const row=page.locator('[data-session-id="'+sid+'"] .open-battle');
    await row.waitFor({state:'attached'});
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('#launch-tab-recent[aria-selected="true"]').waitFor();
    await row.click();
  };
  try {
    const saved=await json(address);
    const current=saved.turn_count+1;
    const registration=saved.archive_identity;
    const original=await bytes(sid);
    const guard=params=>params.get('expected_archive_instance')===registration.instance &&
      params.get('dataset_hash')===registration.dataset_hash;
    await page.goto(front+'/?backend='+encodeURIComponent(api));
    await open();
    await entry(current).waitFor();
    await page.locator('.workspace-quick-actions .advance-button:not(:disabled)').waitFor();
    assert.equal(checks.length,0);
    const history=page.getByTestId('history-replay');
    if (!await history.isVisible()) await page.getByTestId('analysis-tab-history').press('Enter');
    await history.getByTestId('archive-search').locator('summary').press('Enter');
    await history.getByRole('button',{name:'查看第 4 条史料',exact:true}).press('Enter');
    await preview.getByText('只读预览 · 第 4 条',{exact:true}).waitFor();
    const originalText=await heading.textContent();

    if (replace) {
      const found=page.waitForResponse(r=>isPosition(new URL(r.url())) && r.status()===409);
      const reset=await context.request.post(address+'/init',{data:{
        expected_turn:saved.turn_count,expected_archive_instance:registration.instance,expected_dataset_hash:registration.dataset_hash,
      }});
      assert(reset.ok());
      const next=await reset.json();
      assert.equal(next.turn_count,0);
      assert.notEqual(next.archive_identity.instance,registration.instance);
      const changed=await bytes(sid);
      assert.equal((await (await found).json()).detail.code,'archive_identity_changed');
      await replaced.waitFor();
      assert(!await ws.count() && checks.some(guard));
      await open();
      await entry(1).waitFor();
      assert((await bytes(sid)).equals(changed) && !changed.equals(original));
      assert.deepEqual({writes,errors},{writes:[],errors:[]});
      return {guardedReplacementConfirmed:true,entryAfterReopen:1,writes:0,pageErrors:[]};
    }

    const foreign=await json(archive(other)+'/progress');
    const otherBytes=await bytes(other);
    assert.equal(foreign.archive_identity.dataset_hash,registration.dataset_hash);
    assert.notEqual(foreign.archive_identity.instance,registration.instance);
    assert.equal(foreign.session_id,other);
    const misrouted={...foreign,session_id:sid};
    if (baseline) {
      await reply(isStatus,200,misrouted);
      await replaced.waitFor();
      assert(!await ws.count() && checks.length===0);
    } else {
      async function verifyWrong(payload,additional,guardUnavailable=false) {
        const prior=checks.length;
        if (guardUnavailable) await reply(isPosition,503,{detail:'Isolated position check unavailable'});
        await reply(isStatus,200,payload);
        await down.waitFor();
        assert(await entry(current).isVisible() && await preview.isVisible() && !await replaced.count());
        assert.equal(await heading.textContent(),originalText);
        assert.equal(checks.length,prior+additional);
        assert(checks.slice(prior).every(guard));
        await down.waitFor({state:'hidden'});
        assert(await preview.isVisible() && await entry(current).isVisible());
      }
      await verifyWrong(misrouted,1);
      await verifyWrong(misrouted,1,true);
      const legacy={...misrouted};
      delete legacy.session_id;
      await verifyWrong(legacy,1);
      await verifyWrong({...misrouted,archive_identity:null},0);
      // Identity-free legacy status that does not claim to replace the open
      // archive is still usable. Healthy polling does not add position reads.
      const old=await json(address+'/progress');
      delete old.session_id;
      delete old.archive_identity;
      const seen=page.waitForResponse(r=>isStatus(new URL(r.url())) && r.ok() && r.request().method()==='GET');
      await reply(isStatus,200,old);
      await seen;
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
      assert(!await down.count() && await preview.isVisible() && checks.length===3);
    }
    assert((await bytes(sid)).equals(original) && (await bytes(other)).equals(otherBytes));
    assert.deepEqual({writes,errors},{writes:[],errors:[]});
    return {sameSessionWrongRegistrationClosedReader:baseline,previewPreserved:!baseline,
      checkOutagePreservedPreview:!baseline,legacyStatusStillUsable:!baseline,explicitNullRejected:!baseline,
      guardedChecks:checks.length,savedEntry:current,writes:0,pageErrors:[]};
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
