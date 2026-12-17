import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,folder,a,subjects,replacementId,engine,baseline}=JSON.parse(raw);
const origins=new Set([front,api]);
assert([...origins].every(x=>/^http:\/\/127\.0\.0\.1:\d+$/.test(x)));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const address=id=>api+'/api/sessions/'+id;

async function exercise(sid,kind,mode) {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  const path=address(sid), next=path+'/next';
  const archiveFile=()=>readFile(join(folder,'session_dir',sid+'.json'));
  const foreignFile=()=>readFile(join(folder,'session_dir',a+'.json'));
  const errors=[], writes=[], guardedReads=[];
  const labels={
    clock:n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true}),
    advance:page.getByRole('button',{name:'推进下一史料事件',exact:true}),
    retry:page.getByTestId('archive-receipt-check'),
    replaced:page.getByTestId('archive-was-replaced'),
    history:page.getByTestId('history-replay'),
  };
  const book=labels.history.getByTestId('archive-search');
  const body=labels.history.locator('.entry-heading + p');
  const work=page.getByTestId('map-workbench');
  const requestPath=(r,path)=>r.url()===path && r.request().method()==='POST';
  const isCheck=url=>url.origin+url.pathname===path && url.searchParams.get('check')==='advance';
  const statusMatch=url=>url.origin+url.pathname===path+'/progress' && !url.search;
  const headers={'Access-Control-Allow-Origin':front};
  const fetch=async path=>{
    const result=await context.request.get(path);
    assert(result.ok());
    return result.json();
  };
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
    if(r.method()==='GET' && isCheck(new URL(r.url()))) guardedReads.push(new URL(r.url()).searchParams);
  });
  const open=async()=>{
    const row=page.locator('[data-session-id="'+sid+'"] .open-battle');
    await row.waitFor({state:'attached'});
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('#launch-tab-recent[aria-selected="true"]').waitFor();
    await row.click();
  };
  try {
    const starting=await fetch(path);
    const initial=await archiveFile();
    const independent=await foreignFile();
    const identity=starting.archive_identity, at=starting.turn_count+1;
    const foreign=(await fetch(address(a))).archive_identity;
    assert.equal(foreign.dataset_hash,identity.dataset_hash);
    assert.notEqual(foreign.instance,identity.instance);
    await page.goto(front+'/?backend='+encodeURIComponent(api));
    await open();
    await labels.clock(at).waitFor();
    await page.locator('.workspace-quick-actions .advance-button:not(:disabled)').waitFor();
    if (!await labels.history.isVisible()) await page.getByTestId('analysis-tab-history').press('Enter');
    await book.waitFor();
    const initialBody=await body.textContent();
    let committed;
    await page.route(next,async route=>{
      const response=await route.fetch({maxRetries:0});
      assert(response.ok());
      committed=await response.json();
      assert(committed.turn_count===at && committed.archive_identity.instance===identity.instance);
      if (mode==='source') {
        const damaged=structuredClone(committed);
        delete damaged.war_state.history_replay.source_snapshot;
        await route.fulfill({status:200,json:damaged,headers});
      } else {
        await route.fulfill({status:503,json:{detail:'Test gateway lost the advance reply'},headers});
      }
    },{times:1});
    let checkFaults=0;
    const faultyCheck=async mutate=>{
      await page.route(isCheck,async route=>{
        const real=await route.fetch();
        assert(real.ok());
        const payload=await real.json();
        assert.equal(payload.turn_count,at);
        assert.deepEqual(payload.archive_identity,identity);
        mutate(payload);
        checkFaults++;
        await route.fulfill({status:200,json:payload,headers});
      },{times:1});
    };
    if (mode==='foreign') await faultyCheck(reply=>{reply.archive_identity=foreign;});
    if (mode==='source' && !baseline) await faultyCheck(reply=>{reply.war_state.history_replay.source_snapshot.events.pop();});
    if (mode==='replacement') await faultyCheck(reply=>{reply.chat_messages=null;});
    const advanceReply=page.waitForResponse(r=>requestPath(r,next) && r.status()===(mode==='source'?200:503));
    await labels.advance.press('Enter');
    await advanceReply;
    const stored=await archiveFile();
    assert(committed && !stored.equals(initial));
    assert.equal((await fetch(path)).turn_count,at);
    const pending=async()=>{
      await labels.retry.waitFor();
      await page.waitForFunction(()=>document.activeElement===document.querySelector('[data-testid=archive-receipt-check]'));
      assert(await labels.clock(at).isVisible() && await labels.advance.isDisabled() && await book.isVisible());
      assert.equal(await body.textContent(),initialBody);
      assert(!await labels.replaced.count());
      assert((await archiveFile()).equals(stored));
    };
    if (baseline) {
      if (mode==='foreign') {
        await labels.replaced.waitFor();
        assert(checkFaults===1 && !await work.count());
      } else {
        await labels.clock(at+1).waitFor();
        await book.waitFor({state:'hidden'});
        assert(!await labels.retry.count() && checkFaults===0);
      }
    } else {
      await pending();
      assert.equal(checkFaults,1);
      if (mode==='replacement') {
        const before=await fetch(path+'/progress');
        await page.route(statusMatch,route=>route.fulfill({status:200,json:before,headers}));
        const reinit=await context.request.post(path+'/init',{data:{expected_turn:at,
          expected_archive_instance:identity.instance,expected_dataset_hash:identity.dataset_hash}});
        assert(reinit.ok());
        const recreated=await reinit.json();
        assert(recreated.turn_count===0 && recreated.archive_identity.instance!==identity.instance);
        const recreatedBytes=await archiveFile();
        const verified=page.waitForResponse(r=>isCheck(new URL(r.url())) && r.status()===409);
        await labels.retry.press('Enter');
        assert.equal((await (await verified).json()).detail.code,'archive_identity_changed');
        await labels.replaced.waitFor();
        await page.unroute(statusMatch);
        await open();
        await labels.clock(1).waitFor();
        assert((await archiveFile()).equals(recreatedBytes));
        assert.equal(writes.length,1);
        assert.deepEqual(errors,[]);
        return {guardedConflictVerified:true,entryAfterReopen:1,posts:writes.length,pageErrors:errors};
      }
      const prior=guardedReads.length;
      await faultyCheck(reply=>{reply.war_state.history_replay.event={...reply.war_state.history_replay.event,event:'独立测试的不匹配正文'};});
      await labels.retry.press('Enter');
      await page.waitForFunction(()=>!document.querySelector('[data-testid=archive-receipt-check]')?.disabled);
      await pending();
      assert.equal(guardedReads.length,prior+1);
      assert.equal(checkFaults,2);
      await labels.retry.press('Enter');
      await labels.clock(at+1).waitFor();
      await labels.retry.waitFor({state:'hidden'});
      await page.waitForFunction(()=>document.activeElement?.classList.contains('advance-button'));
      await book.waitFor();
      assert.equal(await body.textContent(),committed.war_state.history_replay.event.event);
      assert(guardedReads.every(q=>q.get('expected_archive_instance')===identity.instance &&
        q.get('expected_dataset_hash')===identity.dataset_hash));
    }
    assert((await archiveFile()).equals(stored) && (await foreignFile()).equals(independent));
    assert.equal(writes.length,1);
    assert.equal(writes[0].url(),next);
    assert.deepEqual(errors,[]);
    return {kind,mode,falseReplacementShown:baseline && mode==='foreign',
      incompleteAdvanceRendered:baseline && mode==='source',unverifiedPreviousPositionPreserved:!baseline,
      rejectedIncorrectSavedEntryText:!baseline,readOnlyRetryRestoredFocus:!baseline,posts:writes.length,
      positionAfterCheck:at+1,checkpointUnchanged:true,pageErrors:errors};
  } finally {
    await context.close();
  }
}

try {
  const runs={};
  for (const mode of ['foreign','source']) {
    runs[mode]={};
    for (const kind of ['fixed','documentary']) runs[mode][kind]=await exercise(subjects[mode][kind],kind,mode);
  }
  const replacement=replacementId ? await exercise(replacementId,'documentary','replacement') : null;
  process.stdout.write(JSON.stringify({engine,...runs,replacement}));
} finally {
  await browser.close();
}
