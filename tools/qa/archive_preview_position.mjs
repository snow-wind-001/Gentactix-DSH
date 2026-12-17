import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, folder, fixedId, b, engine, baseline} = JSON.parse(raw);
const origins = new Set([front, api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)), 'Use only the isolated fixture');
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();

async function openReader(sid, entry, width) {
  const context = await browser.newContext({viewport:{width,height:900}});
  await context.route(url => !origins.has(url.origin), route => route.abort());
  const page = await context.newPage();
  await page.goto(front+'/?backend='+api);
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator(`[data-session-id="${sid}"] .open-battle`).click();
  await clock(page,entry).waitFor();
  return page;
}

function clock(page, entry) {
  return page.locator('.workspace-clock').getByText('史料事件 '+entry,{exact:true});
}

async function exercise(mode, sid, oldEntry, width) {
  const page = await openReader(sid,oldEntry,width);
  const peer = await openReader(sid,oldEntry,1440);
  const address = api+'/api/sessions/'+sid;
  const checkpoint = () => readFile(join(folder,'session_dir',sid+'.json'));
  const history = page.getByTestId('history-replay');
  const search = history.getByTestId('archive-search');
  const opened = history.getByTestId('archival-preview-heading');
  const body = history.locator('.entry-heading + p');
  const result = entry => history.getByRole('button',{name:`查看第 ${entry} 条史料`,exact:true});
  const back = history.getByRole('button',{name:'返回已保存位置',exact:true});
  const writes = [], errors = [];
  const nextEntry = oldEntry+1;
  let cursorReads = 0, snapshotReads = 0;
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', req => {
    if (req.url().startsWith(address+'/history-position?')) cursorReads++;
    if (req.url()===address && req.method()==='GET') snapshotReads++;
    if (req.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(req.method())) writes.push(req.url());
  });
  try {
    if (!await history.isVisible()) await page.getByTestId('analysis-tab-history').click();
    await search.getByText('查找史料条目',{exact:true}).click();
    await result(5).press('Enter');
    await opened.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
    const previewText = await body.textContent();
    await peer.getByRole('button',{name:'推进下一史料事件',exact:true}).press('Enter');
    await clock(peer,nextEntry).waitFor();
    const persisted = await checkpoint();
    const peerReply = await peer.request.get(address);
    assert(peerReply.ok());
    const peerState = await peerReply.json();
    const peerFrame = peerState.war_state.history_replay;
    assert.equal(peerFrame.cursor,nextEntry-1);
    assert(await clock(page,oldEntry).isVisible() && previewText!==peerFrame.event.event);

    const faults = [
      ['no-source-list', replay => { delete replay.source_snapshot; }],
      ['short-source-list', replay => { replay.source_snapshot.events.pop(); }],
      ['wrong-entry-text', replay => { replay.event = replay.source_snapshot.events[0]; }],
    ];
    const rejected = [];
    for (const [name, alter] of faults) {
      await page.route(address, async route => {
        const response = await route.fetch();
        assert(response.ok());
        const snapshot = await response.json();
        assert.equal(snapshot.turn_count,nextEntry-1);
        alter(snapshot.war_state.history_replay);
        await route.fulfill({response,json:snapshot});
      }, {times:1});
      await back.press('Enter');
      if (baseline) {
        await opened.waitFor({state:'hidden'});
        await clock(page,nextEntry).waitFor();
        await search.waitFor({state:'hidden'});
        assert.deepEqual(await checkpoint(),persisted);
        assert(!writes.length && !errors.length && cursorReads===1);
        await page.screenshot({path:join(folder,mode+'-search-missing.png')});
        return {mode,oldEntry,peerSaved:nextEntry,searchDisappeared:true,peerCheckpointUnchanged:true};
      }
      await history.getByRole('alert').filter({hasText:'暂时无法核对已保存位置'}).waitFor();
      assert(await search.isVisible() && await opened.isVisible() && await clock(page,oldEntry).isVisible());
      assert.equal(await body.textContent(),previewText);
      assert(await back.evaluate(el => document.activeElement===el));
      assert.deepEqual(await checkpoint(),persisted);
      rejected.push(name);
    }
    await page.keyboard.press('Enter');
    await opened.waitFor({state:'hidden'});
    await clock(page,nextEntry).waitFor();
    await page.waitForFunction(() => document.activeElement?.getAttribute('aria-label')==='查看第 5 条史料');
    assert(await search.isVisible() && await result(5).isVisible());
    assert.equal(await body.textContent(),peerFrame.event.event);
    assert.equal(cursorReads,faults.length+1);
    assert.equal(snapshotReads,faults.length+1);

    await result(5).press('Enter');
    await opened.waitFor();
    const beforeUnchanged = snapshotReads;
    await back.press('Enter');
    await opened.waitFor({state:'hidden'});
    assert.equal(cursorReads,faults.length+2);
    assert.equal(snapshotReads,beforeUnchanged,'An unchanged cursor does not need the full snapshot');
    assert.deepEqual(await checkpoint(),persisted);
    assert(!writes.length && !errors.length);
    return {mode,oldEntry,peerSaved:nextEntry,rejected,retryRestored:nextEntry,keyboardFocusRestored:true,
      searchStillAvailable:true,peerCheckpointUnchanged:true,unchangedCursorFullReads:0,
      browserWrites:writes.length,pageErrors:errors};
  } finally { await Promise.all([page.context().close(),peer.context().close()]); }
}

try {
  const results = [await exercise('fixed',fixedId,1,390),await exercise('documentary',b,2,1440)];
  console.log(JSON.stringify({engine,results}));
} finally { await browser.close(); }
