import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,folder,fixedId,documentaryId,engine,baseline}=JSON.parse(raw);
const origins=new Set([front,api]);
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch();

async function exercise(sid,turn) {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  const address=api+'/api/sessions/'+sid;
  const next=address+'/next';
  const checkpoint=()=>readFile(join(folder,'session_dir',sid+'.json'));
  const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const button=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const retry=page.getByTestId('archive-receipt-check');
  const response=apiUrl=>page.waitForResponse(r=>r.url().split('?')[0]===apiUrl && r.status()===200);
  const writes=[],errors=[];
  let damagedReads=0,committed=false;
  const read=async()=>{
    const saved=await page.request.get(address);
    assert(saved.ok());
    return saved.json();
  };
  page.on('request',r=>{
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{
    if (m.type()==='error' && /TypeError|reading 'filter'|null.*filter|filter.*null/.test(m.text())) errors.push(m.text());
  });
  try {
    await page.goto(front+'/?backend='+api);
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
    await entry(turn+1).waitFor();
    const before=await checkpoint();
    const id=(await read()).archive_identity;
    const poison=async(route,field)=>{
      const saved=await route.fetch();
      assert(saved.ok());
      const json=await saved.json();
      assert.equal(json.turn_count,turn+1);
      assert.deepEqual(json.archive_identity,id);
      json[field]=null;
      if (field==='notices') committed=true;
      await route.fulfill({status:200,json,headers:{'Access-Control-Allow-Origin':front}});
    };
    await page.route(next,route=>poison(route,'notices'),{times:1});
    await page.route(u=>u.origin+u.pathname===address,route=>{
      if (!committed) return route.continue();
      if (++damagedReads<=2) return poison(route,'chat_messages');
      return route.continue();
    });
    await page.waitForFunction(()=>!document.querySelector('.workspace-quick-actions .advance-button')?.disabled);
    await Promise.all([response(next),button.press('Enter')]);
    const stored=await checkpoint();
    assert(!stored.equals(before));
    assert.equal((await read()).turn_count,turn+1);
    if (baseline) {
      // The original UI consumed this fallback as a confirmed advance and
      // then tried to render missing notices. It never made a saved read.
      await entry(turn+2).waitFor();
      assert.equal(damagedReads,0);
      assert.equal(writes.length,1);
      return {damagedReplyAccepted:true,readOnlyCheckOffered:false,renderErrors:errors.length};
    }

    await retry.waitFor();
    await page.waitForFunction(()=>document.activeElement===document.querySelector('[data-testid=archive-receipt-check]'));
    assert(await entry(turn+1).isVisible() && await button.isDisabled());
    assert.equal(damagedReads,1);
    await Promise.all([response(address),retry.press('Enter')]);
    await page.waitForFunction(()=>!document.querySelector('[data-testid=archive-receipt-check]')?.disabled);
    assert(await retry.isVisible() && await entry(turn+1).isVisible() && await button.isDisabled());
    await retry.press('Enter');
    await entry(turn+2).waitFor();
    await retry.waitFor({state:'hidden'});
    await page.waitForFunction(()=>document.activeElement?.classList.contains('advance-button'));
    assert.equal(damagedReads,3);
    assert.equal(writes.length,1);
    assert((await checkpoint()).equals(stored) && (await read()).turn_count===turn+1);
    assert.deepEqual(errors,[]);
    return {unverifiedPreviousPositionPreserved:true,readOnlyRetryWithFocus:true,posts:writes.length,
      positionAfterCheck:turn+2,checkpointUnchanged:true,pageErrors:errors.length};
  } finally {
    await context.close();
  }
}

try {
  process.stdout.write(JSON.stringify({engine,fixed:await exercise(fixedId,0),documentary:await exercise(documentaryId,1)}));
} finally {
  await browser.close();
}
