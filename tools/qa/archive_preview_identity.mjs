import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, folder, a, b, fixedPair, replacementId, engine, baseline} = JSON.parse(raw);
const origins = new Set([front, api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const archive = id => api + '/api/sessions/' + id;
const headers = {'Access-Control-Allow-Origin':front};

async function exercise(sid, other, replace = false) {
  const context = await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url => !origins.has(url.origin), route => route.abort());
  const page = await context.newPage();
  const errors = [], writes = [], checks = [];
  const address = archive(sid);
  const previewPath = n => address + '/history-events/' + (n - 1);
  const positionPath = address + '/history-position';
  const matches = prefix => url => url.origin + url.pathname === prefix;
  const json = async url => {
    const response = await context.request.get(url);
    assert(response.ok(), 'Fixture read failed: ' + response.status());
    return response.json();
  };
  const readFileFor = id => readFile(join(folder, 'session_dir', id + '.json'));
  const ws = page.getByTestId('map-workbench');
  const history = page.getByTestId('history-replay');
  const returned = page.getByTestId('archival-preview-heading');
  const result = n => history.getByRole('button',{name:'查看第 '+n+' 条史料',exact:true});
  const atEntry = n => page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const notice = history.getByRole('alert').filter({hasText:'返回的史料条目与当前档案不符'});
  const replaced = page.getByTestId('archive-was-replaced');
  const title = n => returned.getByText('只读预览 · 第 '+n+' 条',{exact:true});
  const waitStatus = (path, status) => page.waitForResponse(r =>
    matches(path)(new URL(r.url())) && r.request().method()==='GET' && r.status()===status);
  const inject = (path, status, json) => page.route(matches(path), route =>
    route.fulfill({status, json, headers}), {times:1});

  page.on('pageerror', e => errors.push(e.message));
  page.on('request', r => {
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.method());
    if (matches(positionPath)(new URL(r.url()))) checks.push(new URL(r.url()).searchParams);
  });

  try {
    const saved = await json(address);
    const bytes = await readFileFor(sid);
    const otherBytes = other ? await readFileFor(other) : undefined;
    const identity = saved.archive_identity;
    const query = '?' + new URLSearchParams({dataset_hash:identity.dataset_hash});
    const target = await json(previewPath(4) + query);
    const entry = saved.turn_count + 1;
    assert.deepEqual(target.archive_identity, identity);
    const progressMatch = matches(address+'/progress');
    const advanceCheck = url => matches(address)(url) && url.searchParams.get('check')==='advance';
    if (replace) {
      // Freeze both background observers before the first page load. The
      // preview must be what discovers replacement, not a simultaneous poll.
      const progress = await json(address+'/progress');
      await page.route(progressMatch, route => route.fulfill({status:200,json:progress,headers}));
      await page.route(advanceCheck, route => route.fulfill({status:200,json:saved,headers}));
    }
    await page.goto(front + '/?backend=' + encodeURIComponent(api));
    const savedTab = page.getByRole('tab',{name:/已保存战局/});
    const row = page.locator('[data-session-id="'+sid+'"] .open-battle');
    async function openSaved() {
      await row.waitFor({state:'attached'});
      await savedTab.click();
      await page.locator('#launch-tab-recent[aria-selected="true"]').waitFor();
      await row.click();
    }
    await openSaved();
    await atEntry(entry).waitFor();
    if (!await history.isVisible()) await page.getByTestId('analysis-tab-history').press('Enter');
    await history.getByTestId('archive-search').locator('summary').press('Enter');
    await result(3).press('Enter');
    await title(3).waitFor();
    const body = history.locator('.entry-heading + p');
    const citations = history.getByRole('list',{name:'本帧史料出处'});
    const originalBody = await body.textContent();
    const originalCitations = await citations.textContent();

    if (replace) {
      assert.equal(entry, 2);
      const response = await context.request.post(address+'/init',{data:{
        expected_turn:saved.turn_count, expected_dataset_hash:identity.dataset_hash,
        expected_archive_instance:identity.instance,
      }});
      assert(response.ok());
      const next = await response.json();
      assert.equal(next.turn_count, 0);
      assert.equal(next.archive_identity.dataset_hash, identity.dataset_hash);
      assert.notEqual(next.archive_identity.instance, identity.instance);
      const newBytes = await readFileFor(sid);
      assert(await ws.isVisible());
      const fresh = await json(previewPath(4)+query);
      assert.deepEqual(fresh.archive_identity, next.archive_identity);
      await inject(previewPath(4),200,fresh);
      await Promise.all([waitStatus(previewPath(4),200), waitStatus(positionPath,409), result(4).press('Enter')]);
      await replaced.waitFor();
      assert(!await ws.count());
      assert(checks.some(q => q.get('expected_archive_instance')===identity.instance &&
        q.get('dataset_hash')===identity.dataset_hash));
      await page.unroute(progressMatch);
      await page.unroute(advanceCheck);
      await openSaved();
      await atEntry(1).waitFor();
      await replaced.waitFor({state:'hidden'});
      assert((await readFileFor(sid)).equals(newBytes) && !newBytes.equals(bytes));
      assert.deepEqual(writes,[]);
      assert.deepEqual(errors,[]);
      return {guardedReplacementConfirmed:true, replacementRetiredReader:true, entryAfterReopen:1,
        writes:writes.length, pageErrors:errors};
    }

    const foreign = await json(archive(other)+'/history-events/3'+query);
    assert.equal(foreign.archive_identity.dataset_hash, identity.dataset_hash);
    assert.notEqual(foreign.archive_identity.instance, identity.instance);
    assert.deepEqual(foreign.replay.event, target.replay.event);
    await inject(previewPath(4),200,foreign);
    let guardedChecksBeforeReturn = 0;
    if (baseline) {
      await Promise.all([waitStatus(previewPath(4),200), result(4).press('Enter')]);
      await replaced.waitFor();
      assert(!await ws.count());
      assert.equal(checks.length,0);
      if (engine==='chromium') await page.screenshot({path:join(folder, sid+'-wrongly-retired.png')});
    } else {
      await Promise.all([waitStatus(previewPath(4),200), waitStatus(positionPath,200), result(4).press('Enter')]);
      await notice.waitFor();
      assert(await ws.isVisible() && !await replaced.count());
      assert(checks.some(q => q.get('expected_archive_instance')===identity.instance &&
        q.get('dataset_hash')===identity.dataset_hash));
      const assertOldPreview = async () => {
        await title(3).waitFor();
        assert.equal(await body.textContent(), originalBody);
        assert.equal(await citations.textContent(), originalCitations);
        assert(await atEntry(entry).isVisible());
      };
      await assertOldPreview();
      if (engine==='chromium') await page.screenshot({path:join(folder, sid+'-preserved-preview.png')});

      const numChecks = checks.length;
      for (const archive_identity of [null, {...identity,dataset_hash:'f'.repeat(64)}]) {
        await inject(previewPath(4),200,{...target,archive_identity});
        await Promise.all([waitStatus(previewPath(4),200),result(4).press('Enter')]);
        await notice.waitFor();
        await assertOldPreview();
      }
      assert.equal(checks.length, numChecks);

      await inject(positionPath,503,{detail:'Test position unavailable'});
      await inject(previewPath(4),200,foreign);
      await Promise.all([waitStatus(previewPath(4),200),waitStatus(positionPath,503),result(4).press('Enter')]);
      await notice.waitFor();
      await assertOldPreview();
      assert(await ws.isVisible() && !await replaced.count());
      guardedChecksBeforeReturn = checks.length;
      assert.equal(guardedChecksBeforeReturn,2);

      const legacy = {...target};
      delete legacy.archive_identity;
      await inject(previewPath(4),200,legacy);
      await result(4).press('Enter');
      await title(4).waitFor();
      assert(!await notice.count());
      await history.getByRole('button',{name:'返回已保存位置',exact:true}).press('Enter');
      await returned.waitFor({state:'hidden'});
      await atEntry(entry).waitFor();
      await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='查看第 4 条史料');
    }
    assert((await readFileFor(sid)).equals(bytes) && (await readFileFor(other)).equals(otherBytes));
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    return {foreignPreviewClosedReader:baseline, originalPreviewPreserved:!baseline, nullIdentityRejected:!baseline,
      wrongIdentityDigestRejected:!baseline, unavailablePositionPreservedPreview:!baseline, oldBackendRetryAndReturn:!baseline,
      guardedChecksBeforeReturn, savedEntry:entry, writes:writes.length, pageErrors:errors};
  } finally {
    await context.close();
  }
}

try {
  const fixed = await exercise(...fixedPair);
  const documentary = await exercise(b, a);
  const replacement = replacementId ? await exercise(replacementId, undefined, true) : null;
  process.stdout.write(JSON.stringify({engine,fixed,documentary,replacement}));
} finally {
  await browser.close();
}
