import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, folder, a, b, fixedPair, replacementId, engine, baseline} = JSON.parse(raw);
const origins = new Set([front, api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const archive = id => api+'/api/sessions/'+id;
const headers = {'Access-Control-Allow-Origin':front};
const matches = path => url => url.origin+url.pathname===path;

async function exercise(sid, otherId, mode, baselineStage) {
  const context = await browser.newContext({viewport:{width:mode==='fixed'?390:1440,height:900}});
  await context.route(url => !origins.has(url.origin), route => route.abort());
  const page = await context.newPage();
  const address = archive(sid);
  const isPosition = matches(address+'/history-position');
  const advanceCheck = url => matches(address)(url) && url.searchParams.get('check')==='advance';
  const plainSnapshot = url => matches(address)(url) && !url.search;
  const progressMatch = matches(address+'/progress');
  const positionReads=[], writes=[], errors=[];
  let fullReads=0;
  const json = async url => {
    const response = await context.request.get(url);
    assert(response.ok(), 'Fixture read did not succeed: '+response.status());
    return response.json();
  };
  const bytes = id => readFile(join(folder,'session_dir',id+'.json'));
  const reply = (test,status,payload) => page.route(test, route =>
    route.fulfill({status,json:payload,headers}),{times:1});
  const clock = n => page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const history = page.getByTestId('history-replay');
  const workspace = page.getByTestId('map-workbench');
  const replaced = page.getByTestId('archive-was-replaced');
  const preview = history.getByTestId('archival-preview-heading');
  const body = history.locator('.entry-heading + p');
  const citations = history.getByRole('list',{name:'本帧史料出处'});
  const back = history.getByRole('button',{name:'返回已保存位置',exact:true});
  const warning = history.getByRole('alert').filter({hasText:'暂时无法核对已保存位置'});
  const reviewSource = page.getByTestId('review-archive-context').getByRole('button',{name:'查看复盘所依据的史料'});
  const returnReview = history.getByRole('button',{name:'返回本次复盘',exact:true});

  page.on('pageerror', e => errors.push(e.message));
  page.on('request', r => {
    const url = new URL(r.url());
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.method());
    if (isPosition(url) && r.method()==='GET') positionReads.push(url.searchParams);
    if (plainSnapshot(url) && r.method()==='GET') fullReads++;
  });

  try {
    const saved = await json(address);
    const entry = saved.turn_count+1;
    const original = await bytes(sid);
    const registration = saved.archive_identity;
    const query = '?'+new URLSearchParams({dataset_hash:registration.dataset_hash});
    const originalPosition = await json(address+'/history-position'+query);
    const guardMatch = params => params.get('expected_archive_instance')===registration.instance &&
      params.get('dataset_hash')===registration.dataset_hash;
    if (mode==='replacement') {
      const progress = await json(address+'/progress');
      await page.route(progressMatch,route=>route.fulfill({status:200,json:progress,headers}));
      await page.route(advanceCheck,route=>route.fulfill({status:200,json:saved,headers}));
    }
    await page.goto(front+'/?backend='+encodeURIComponent(api));
    const savedTab = page.getByRole('tab',{name:/已保存战局/});
    const row = page.locator('[data-session-id="'+sid+'"] .open-battle');
    const openSaved = async () => {
      await row.waitFor({state:'attached'});
      await savedTab.click();
      await page.locator('#launch-tab-recent[aria-selected="true"]').waitFor();
      await row.click();
    };
    await openSaved();
    await clock(entry).waitFor();
    // A documentary archive may still re-read the saved terminal snapshot
    // after mounting. Inject only after that startup check releases the UI.
    await page.locator('.workspace-quick-actions .advance-button:not(:disabled)').waitFor();
    if (mode==='documentary') {
      await page.getByTestId('analysis-tab-review').press('Enter');
      await reviewSource.press('Enter');
      await preview.getByText('只读预览 · 第 2 条',{exact:true}).waitFor();
    } else {
      if (!await history.isVisible()) await page.getByTestId('analysis-tab-history').press('Enter');
      await history.getByTestId('archive-search').locator('summary').press('Enter');
      await history.getByRole('button',{name:'查看第 4 条史料',exact:true}).press('Enter');
      await preview.getByText('只读预览 · 第 4 条',{exact:true}).waitFor();
    }

    if (mode==='replacement') {
      const response = await context.request.post(address+'/init',{data:{expected_turn:saved.turn_count,
        expected_archive_instance:registration.instance,expected_dataset_hash:registration.dataset_hash}});
      assert(response.ok());
      const current = await response.json();
      assert(current.turn_count===0 && current.archive_identity.instance!==registration.instance);
      const updated = await bytes(sid);
      const newPosition = await json(address+'/history-position'+query);
      assert.deepEqual(newPosition.archive_identity,current.archive_identity);
      await reply(isPosition,200,newPosition);
      const proof = page.waitForResponse(response => isPosition(new URL(response.url())) && response.status()===409);
      await back.press('Enter');
      assert.equal((await (await proof).json()).detail.code,'archive_identity_changed');
      await replaced.waitFor();
      assert.equal(positionReads.length,2);
      assert(positionReads.every(guardMatch));
      assert(!await workspace.count());
      await page.unroute(progressMatch);
      await page.unroute(advanceCheck);
      await openSaved();
      await clock(1).waitFor();
      await replaced.waitFor({state:'hidden'});
      assert((await bytes(sid)).equals(updated) && !updated.equals(original));
      assert.deepEqual({writes,errors},{writes:[],errors:[]});
      return {guardedReplacementConfirmed:true, replacementRetiredReader:true, entryAfterReopen:1, writes:0, pageErrors:[]};
    }

    const other = await json(archive(otherId));
    assert(registration.dataset_hash===other.archive_identity.dataset_hash && registration.instance!==other.archive_identity.instance);
    const bounds = {originalBody:await body.textContent(), originalCitations:await citations.textContent()};
    const otherBytes = await bytes(otherId);
    const awayPosition = {...originalPosition,archive_identity:other.archive_identity};
    const awaySnapshot = {...other,session_id:sid};
    const expected = await preview.textContent();
    const legacy = {detail:'Isolated missing position route'};
    async function preserve() {
      await warning.waitFor();
      assert(await preview.textContent()===expected && await workspace.isVisible() && await clock(entry).isVisible());
      assert.equal(await body.textContent(),bounds.originalBody);
      assert.equal(await citations.textContent(),bounds.originalCitations);
      assert(!await replaced.count());
      await page.waitForFunction(() => document.activeElement?.textContent?.trim()==='返回已保存位置');
      if (mode==='documentary') assert(await returnReview.isVisible());
    }
    async function tryWrong(stage) {
      if (stage==='position') await reply(isPosition,200,awayPosition);
      else {
        await reply(isPosition,404,legacy);
        await reply(plainSnapshot,200,awaySnapshot);
      }
      const readsBefore = positionReads.length;
      await back.press('Enter');
      if (baseline) {
        await replaced.waitFor();
        assert(!await workspace.count() && positionReads.length===readsBefore+1);
        if (engine==='chromium') await page.screenshot({path:join(folder,mode+'-'+stage+'-closed.png')});
      } else {
        await preserve();
        assert.equal(positionReads.length,readsBefore+2);
        assert(positionReads.slice(readsBefore).every(guardMatch));
      }
    }
    if (baseline) {
      await tryWrong(baselineStage);
      assert((await bytes(sid)).equals(original) && (await bytes(otherId)).equals(otherBytes));
      assert.deepEqual({writes,errors},{writes:[],errors:[]});
      return {misroutedStage:baselineStage, misroutedResponseClosedReader:true, savedEntry:entry,writes:0,pageErrors:[]};
    }

    await tryWrong('position');
    await tryWrong('snapshot');
    const current = {...saved};
    delete current.archive_identity;
    await reply(isPosition,404,legacy);
    await reply(plainSnapshot,200,current);
    await back.press('Enter');
    await preserve();
    const reads = {positions:positionReads.length, snapshots:fullReads};
    await back.press('Enter');
    await preview.waitFor({state:'hidden'});
    await clock(entry).waitFor();
    assert.equal(positionReads.length,reads.positions+1);
    assert(guardMatch(positionReads.at(-1)) && fullReads===reads.snapshots);
    if (mode==='documentary') {
      if (await page.getByTestId('analysis-tab-review').getAttribute('aria-expanded')!=='true')
        await page.getByTestId('analysis-tab-review').press('Enter');
      await reviewSource.press('Enter');
      await preview.waitFor();
      await reply(isPosition,200,awayPosition);
      await back.press('Enter');
      await preserve();
      await returnReview.press('Enter');
      await reviewSource.waitFor();
      await page.waitForFunction(() => document.activeElement?.textContent?.trim()==='查看复盘所依据的史料');
    }
    assert((await bytes(sid)).equals(original) && (await bytes(otherId)).equals(otherBytes));
    assert.deepEqual({writes,errors},{writes:[],errors:[]});
    return {misroutedPositionRejected:true,misroutedSnapshotRejected:true,absentBoundIdentityRejected:true,
      previewAndCitationsPreserved:true, retryRestoredAndKeptBinding:true, unchangedCursorFullReads:0,
      reviewSourceFocusRestored:mode==='documentary', savedEntry:entry, writes:0, pageErrors:[]};
  } finally {
    await context.close();
  }
}

try {
  const modes = [[...fixedPair,'fixed'],[b,a,'documentary']];
  const rows = {};
  for (const [sid, foreign, mode] of modes) {
    rows[mode] = baseline
      ? [await exercise(sid,foreign,mode,'position'),await exercise(sid,foreign,mode,'snapshot')]
      : await exercise(sid,foreign,mode);
  }
  const replacement = replacementId ? await exercise(replacementId,undefined,'replacement') : null;
  process.stdout.write(JSON.stringify({engine,...rows,replacement}));
} finally {
  await browser.close();
}
