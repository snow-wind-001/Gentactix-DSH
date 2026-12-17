import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, folder, a, b, engine, baseline} = JSON.parse(raw);
const origins = new Set([front,api]);
assert([...origins].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
assert([a,b].every(id=>/^[a-f0-9]{12}$/.test(id)) && a!==b);
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const archive = id=>api+'/api/sessions/'+id;
const searchPath = '/api/sessions/'+a+'/history-review-sources';
const isIndex = url=>url.origin===api && url.pathname===searchPath;
const errors=[], writes=[];

try {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const get = async url=>{
    const response=await context.request.get(url);
    assert(response.ok(),'Fixture API failed: '+url);
    return response;
  };
  const source = await (await get(archive(a))).json();
  const identity = source.archive_identity;
  const digest = identity.dataset_hash;
  const read = async id=>await get(archive(id)+'/history-review-sources?'+new URLSearchParams({
    dataset_hash:digest,
  }));
  const valid = await (await read(a)).json();
  const foreign = await (await read(b)).json();
  assert.equal(valid.dataset_hash,foreign.dataset_hash);
  assert.notEqual(valid.archive_identity.instance,foreign.archive_identity.instance);
  const term='AJ19_CMH_REGULAR_CONVOYS';
  const expected=valid.entries.filter(row=>row.terms.includes(term)).map(row=>row.cursor+1);
  assert.deepEqual(expected,[4,6],'Expected index entries for the private fixed-edition fixture');
  if (!baseline) {
    assert.equal(valid.session_id,a);
    assert.equal(foreign.session_id,b);
    const response=await read(a);
    assert.equal(response.headers()['cache-control'],'no-store');
  }
  const page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method()))
      writes.push(request.method()+' '+request.url());
  });
  await page.goto(front+'/?backend='+encodeURIComponent(api),{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="'+a+'"]').getByRole('button',{name:/打开战局/}).click();
  const workspace=page.getByTestId('map-workbench');
  await workspace.waitFor();
  const history=page.getByTestId('history-replay');
  if (!await history.isVisible()) await page.getByTestId('analysis-tab-history').press('Enter');
  const search=page.getByTestId('archive-search');
  const toggle=search.locator('summary');
  const input=search.getByRole('searchbox',{name:'查找史料事件'});
  const indicator=search.getByTestId('archive-review-search-unavailable');
  const retry=indicator.getByRole('button',{name:'重新读取补充出处',exact:true});
  const supplemental=search.getByRole('list',{name:'史料查找结果'}).getByRole('button')
    .filter({hasText:'补充出处匹配'});
  const buttons=()=>supplemental.evaluateAll(nodes=>nodes.map(node=>
    Number(node.getAttribute('aria-label').match(/查看第 (\d+) 条史料/)[1])));
  const waitIndex = () => page.waitForResponse(response=>isIndex(new URL(response.url())) && response.request().method()==='GET');
  const waitExpected = async values=>{
    for (const n of values) await supplemental.and(search.getByRole('button',{name:'查看第 '+n+' 条史料',exact:true})).waitFor();
    assert.deepEqual(await buttons(),values);
  };
  const inject=(status, json)=>page.route(isIndex,route=>route.fulfill({status,json,
    headers:{'Access-Control-Allow-Origin':front}}),{times:1});
  const reopen=async()=>{
    await toggle.click();
    await input.waitFor({state:'hidden'});
    const receipt=waitIndex();
    await toggle.click();
    return receipt;
  };
  const clickRetry=async()=>{
    const receipt=waitIndex();
    await retry.press('Enter');
    return receipt;
  };

  const first=waitIndex();
  await toggle.click();
  assert((await first).ok());
  await input.fill(term);
  await waitExpected(expected);
  await inject(503,{detail:'Isolated QA supplemental index unavailable'});
  assert.equal((await reopen()).status(),503);
  await indicator.waitFor();
  assert.deepEqual(await buttons(),baseline ? expected : []);
  assert(await workspace.isVisible(),'An optional lookup closed the archive');
  await input.fill('1');
  await search.getByRole('button',{name:'查看第 1 条史料',exact:true}).waitFor();

  const madeUp='补注校勘夹具独立书目';
  const duplicate={...valid,entries:[{cursor:3,terms:['重号条目']},{cursor:3,terms:[madeUp]}]};
  await input.fill(madeUp);
  await inject(200,duplicate);
  assert((await clickRetry()).ok());
  if (baseline) {
    await waitExpected([4]);
    await inject(200,foreign);
    assert((await reopen()).ok());
    await page.getByTestId('archive-was-replaced').waitFor();
    assert(!await workspace.count(),'Wrong index from another archive did not reproduce the old shutdown');
  } else {
    await indicator.waitFor();
    assert.deepEqual(await buttons(),[]);
    await inject(200,foreign);
    assert((await clickRetry()).ok());
    await indicator.waitFor();
    assert(await workspace.isVisible() && !await page.getByTestId('archive-was-replaced').count(),
      'A foreign successful response retired the active archive');

    await input.fill(term);
    await inject(200,{...valid,session_id:b});
    assert((await clickRetry()).ok());
    await indicator.waitFor();
    assert.deepEqual(await buttons(),[],'A mismatched session ID populated the index');
    assert(await input.evaluate(element=>element===document.activeElement),'Retry lost search focus');
    const partial={...valid,entries:valid.entries.slice(0,1),archive_review_unavailable:true};
    delete partial.session_id; // Older endpoints bound the supplement by archive registration alone.
    await inject(200,partial);
    assert((await clickRetry()).ok());
    await indicator.waitFor();
    await waitExpected([4]);
    assert((await clickRetry()).ok());
    await waitExpected(expected);
    await indicator.waitFor({state:'hidden'});
    if (engine==='chromium') await page.screenshot({path:path.join(folder,'verified-citations.png')});
    const result=search.getByRole('button',{name:'查看第 4 条史料',exact:true});
    await result.press('Enter');
    await page.getByTestId('archival-preview-heading').getByText('只读预览 · 第 4 条',{exact:true}).waitFor();
    await history.getByRole('button',{name:'返回已保存位置',exact:true}).press('Enter');
    await page.getByTestId('archival-preview-heading').waitFor({state:'hidden'});
    await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='查看第 4 条史料');
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
  }
  assert.deepEqual({writes,errors},{writes:[],errors:[]});
  process.stdout.write(JSON.stringify({engine,baseline,staleMatchesAfterFailure:baseline,
    duplicateAccepted:baseline,foreignIndexClosedReader:baseline,wrongSessionRejected:!baseline,legacyPartialRecovery:!baseline,
    retryRecovered:!baseline,previewReturnedToEntry:baseline ? null : 1,checkpointWrites:writes.length,pageErrors:errors}));
} finally {
  await browser.close();
}
