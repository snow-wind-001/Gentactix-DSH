import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, folder, a, b, engine, baseline} = JSON.parse(raw);
const origins = new Set([front,api]);
assert([...origins].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
assert([a,b].every(id=>/^[a-f0-9]{12}$/.test(id)) && a!==b);
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const address = id=>api+'/api/sessions/'+id;
const reviewPath = '/api/sessions/'+a+'/history-parent-reviews';
const positionPath = '/api/sessions/'+a+'/history-position';
const isReview = url=>url.origin===api && url.pathname===reviewPath;
const isPosition = url=>url.origin===api && url.pathname===positionPath;
const errors=[],writes=[];
const file=path.join(folder,'session_dir',a+'.json');
const original=readFileSync(file);

try {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const get=async url=>{
    const response=await context.request.get(url);
    assert(response.ok(),'Fixture API failed: '+url);
    return response;
  };
  const originalArchive=await (await get(address(a))).json();
  const identity=originalArchive.archive_identity;
  const digest=identity.dataset_hash;
  const params=new URLSearchParams({dataset_hash:digest});
  const review=async id=>await get(address(id)+'/history-parent-reviews?'+params);
  const received=await review(a);
  const valid=await received.json();
  const foreign=await (await review(b)).json();
  assert.equal(valid.definition_hash,foreign.definition_hash);
  assert.notEqual(valid.archive_identity.instance,foreign.archive_identity.instance);
  const [anchor,note]=Object.entries(valid.entries).find(([id])=>id==='re.red.army4');
  assert(anchor&&note.finding,'Expected reviewed fixture entry');
  if (!baseline) {
    assert.equal(valid.session_id,a);
    assert.equal(foreign.session_id,b);
    assert.equal(received.headers()['cache-control'],'no-store');
  }
  const page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method()))
      writes.push(request.method()+' '+request.url());
  });
  const index=()=>page.waitForResponse(response=>isReview(new URL(response.url()))&&response.request().method()==='GET');
  const useBackend=()=>page.unroute(isReview);
  const inject=async json=>{
    await useBackend();
    // Keep the same condition for all requests while an analysis drawer mounts.
    await page.route(isReview,route=>route.fulfill({status:200,json,
      headers:{'Access-Control-Allow-Origin':front}}));
  };
  await page.goto(front+'/?backend='+encodeURIComponent(api),{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="'+a+'"]').getByRole('button',{name:/打开战局/}).click();
  const workspace=page.getByTestId('map-workbench');
  await workspace.waitFor();
  const roster=page.getByTestId('historical-roster');
  const rosterTab=page.getByTestId('analysis-tab-roster');
  const historyTab=page.getByTestId('analysis-tab-history');
  const unavailable=roster.getByTestId('parent-review-unavailable');
  const button=unavailable.getByRole('button',{name:'重试名单出处复核',exact:true});
  const row=roster.locator('[data-historical-unit="'+anchor+'"]');
  const notePanel=row.getByTestId('parent-source-review');
  const label=row.getByText('来源与统计范围',{exact:true});
  const counts=roster.getByTestId('historical-roster-counts');
  const replaced=page.getByTestId('archive-was-replaced');
  const openRoster=async()=>{
    const result=index();
    await rosterTab.click();
    return result;
  };
  const retry=async()=>{
    const result=index();
    await button.press('Enter');
    return result;
  };

  await inject({...valid,entries:{...valid.entries,[anchor]:{...note,finding:null}}});
  assert((await openRoster()).ok());
  await counts.waitFor();
  await label.click();
  if (baseline) {
    await notePanel.waitFor();
    assert(!await unavailable.count(),'Malformed note was already rejected by the old UI');
    assert(!await notePanel.getByText(note.finding,{exact:true}).count(),'Unexpected healthy response replaced the injected note');
    await historyTab.click();
  } else {
    await unavailable.waitFor();
    assert(!await notePanel.count(),'Malformed note reached the roster');
    const states={...valid.review_state_by_parent,[anchor]:'unreviewed'};
    await inject({...valid,review_state_by_parent:states});
    assert((await retry()).ok());
    await unavailable.waitFor();
    assert(!await notePanel.count(),'Contradictory review state reached the roster');
    await useBackend();
    assert((await retry()).ok());
    await notePanel.getByText(note.finding,{exact:true}).waitFor();
    assert(!await unavailable.count(),'Valid retry did not clear unavailable state');
    await historyTab.click();
  }
  await inject(foreign);
  assert((await openRoster()).ok());
  if (baseline) {
    await replaced.waitFor();
    assert(!await workspace.count(),'Misdirected success did not reproduce closure');
    assert.deepEqual(readFileSync(file),original);
  } else {
    await unavailable.waitFor();
    assert(await workspace.isVisible() && await counts.isVisible() && !await replaced.count(),
      'A misrouted review closed or hid roster records');
    const legacyForeign={...foreign};
    delete legacyForeign.session_id;
    await inject(legacyForeign);
    const stillThere=page.waitForResponse(response=>isPosition(new URL(response.url())));
    assert((await retry()).ok());
    assert.equal((await stillThere).status(),200,'The guarded read did not confirm the current archive');
    await unavailable.waitFor();
    assert(await workspace.isVisible(),'A foreign legacy review closed an existing archive');
    const legacy={...valid};
    delete legacy.session_id;
    await inject(legacy);
    assert((await retry()).ok());
    if (!await notePanel.isVisible()) await label.click();
    await notePanel.getByText(note.finding,{exact:true}).waitFor();
    assert.deepEqual(readFileSync(file),original);
    if (engine==='chromium') await page.screenshot({path:path.join(folder,'review-recovered.png')});

    // Only the private archive is replaced. Hide progress updates so the
    // focused test observes the index-triggered position confirmation.
    await historyTab.click();
    await page.route(address(a)+'/progress',route=>route.fulfill({
      status:200,json:{active:false,progress:{}},headers:{'Access-Control-Allow-Origin':front},
    }));
    const exported=await (await get(address(a)+'/export?compact=true')).json();
    const removed=await context.request.delete(address(a)+'?'+new URLSearchParams({
      expected_archive_instance:identity.instance,expected_dataset_hash:digest,
    }));
    assert(removed.ok(),'Could not delete the isolated registration');
    const imported=await context.request.post(api+'/api/sessions/import',{data:{export:exported}});
    assert(imported.ok(),'Could not re-register the isolated archive');
    const fresh=await (await review(a)).json();
    assert.equal(fresh.session_id,a);
    assert.notEqual(fresh.archive_identity.instance,identity.instance);
    const reimported=readFileSync(file);
    await inject(fresh);
    const confirmation=page.waitForResponse(response=>isPosition(new URL(response.url())));
    assert((await openRoster()).ok());
    const verified=await confirmation;
    assert.equal(verified.status(),409);
    assert.equal((await verified.json()).detail.code,'archive_identity_changed');
    await replaced.waitFor();
    assert(!await workspace.count(),'A confirmed replacement did not retire the old view');
    assert.deepEqual(readFileSync(file),reimported);

    // The neighboring search index must still retire a genuinely replaced
    // registration, but only after its own guarded confirmation.
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+a+'"]').getByRole('button',{name:/打开战局/}).click();
    await workspace.waitFor();
    const history=page.getByTestId('history-replay');
    if (!await history.isVisible()) await historyTab.click();
    const search=history.getByTestId('archive-search');
    const indexURL=address(a)+'/history-review-sources?'+params;
    const removedAgain=await context.request.delete(address(a)+'?'+new URLSearchParams({
      expected_archive_instance:fresh.archive_identity.instance,expected_dataset_hash:digest,
    }));
    assert(removedAgain.ok(),'The fresh registration was not open');
    assert((await context.request.post(api+'/api/sessions/import',{data:{export:exported}})).ok());
    const renewed = await (await get(indexURL)).json();
    assert.notEqual(renewed.archive_identity.instance,fresh.archive_identity.instance);
    const last=readFileSync(file);
    await page.route(url=>url.origin===api && url.pathname==='/api/sessions/'+a+'/history-review-sources',
      route=>route.fulfill({status:200,json:renewed,headers:{'Access-Control-Allow-Origin':front}}),{times:1});
    const searchConfirmation=page.waitForResponse(response=>isPosition(new URL(response.url())));
    await search.locator('summary').click();
    assert.equal((await searchConfirmation).status(),409);
    await replaced.waitFor();
    assert(!await workspace.count() && readFileSync(file).equals(last),
      'Supplemental index confirmation did not retire the old registration without writing');
  }
  assert.deepEqual({writes,errors},{writes:[],errors:[]});
  process.stdout.write(JSON.stringify({engine,baseline,malformedNoteAccepted:baseline,
    foreignReviewClosedRoster:baseline,contradictoryStateRejected:!baseline,legacyRetryRecovered:!baseline,
    confirmedReplacementRetired:!baseline,supplementalReplacementRetired:!baseline,
    rendererWrites:0,pageErrors:errors}));
} finally {
  await browser.close();
}
