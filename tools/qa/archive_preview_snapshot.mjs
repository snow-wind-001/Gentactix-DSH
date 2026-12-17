import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,folder,fixedId,b,engine,baseline}=JSON.parse(raw);
const origins=new Set([front,api]);
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch();

async function exercise(sid,entry) {
  const context=await browser.newContext({viewport:{width:1200,height:900}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  const address=api+'/api/sessions/'+sid;
  const checkpoint=()=>readFile(join(folder,'session_dir',sid+'.json'));
  const reads=await page.request.get(address);
  assert(reads.ok());
  const {war_state:{history_replay:frame},archive_identity:identity}=await reads.json();
  const frozen=frame.source_snapshot.events;
  const original=await checkpoint();
  assert(identity && frame.cursor===entry-1 && frozen[2].event!==frozen[3].event && frozen[3].event!==frozen[4].event);

  const errors=[],writes=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(m.type()==='error' && /TypeError|sources|archive_entry_id/.test(m.text())) errors.push(m.text());});
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.url());
  });
  const history=page.getByTestId('history-replay');
  const header=history.getByTestId('archival-preview-heading');
  const body=history.locator('.entry-heading + p');
  const citations=history.getByRole('list',{name:'本帧史料出处'});
  const result=n=>history.getByRole('button',{name:`查看第 ${n} 条史料`,exact:true});
  const shown=page.locator('.workspace-clock').getByText(`史料事件 ${entry}`,{exact:true});
  const warning=history.getByRole('alert').filter({hasText:'返回的史料条目与当前档案不符'});
  const noPending=()=>page.waitForFunction(()=>!document.querySelector('.history-replay')?.textContent.includes('正在读取史料条目'));
  const apiPath=n=>address+'/history-events/'+(n-1);
  const reply=n=>page.waitForResponse(r=>r.url().split('?')[0]===apiPath(n)&&r.status()===200);
  const inject=(n,alter)=>page.route(url=>url.origin+url.pathname===apiPath(n),async route=>{
    const good=await route.fetch();
    assert(good.ok());
    const json=await good.json();
    assert.equal(json.replay.cursor,n-1);
    assert.equal(json.replay.event.event,frozen[n-1].event);
    assert.deepEqual(json.archive_identity,identity);
    alter(json.replay);
    await route.fulfill({status:200,json,headers:{'Access-Control-Allow-Origin':front}});
  },{times:1});
  const visibleBody=async expected=>{
    await page.waitForFunction(expected=>document.querySelector('.history-replay .entry-heading + p')?.textContent===expected,expected);
  };

  try {
    await page.goto(front+'/?backend='+api);
    const savedTab=page.getByRole('tab',{name:/已保存战局/});
    const open=page.locator('[data-session-id="'+sid+'"]').locator('.open-battle');
    // Wait for the real listing to render its row before interacting with
    // the tab, whose asynchronous count can change the click hit area.
    await open.waitFor({state:'attached'});
    await savedTab.click();
    await page.locator('#launch-tab-recent[aria-selected="true"]').waitFor();
    await open.click();
    await shown.waitFor();
    if(!await history.isVisible()) await page.getByTestId('analysis-tab-history').click();
    await history.getByText('查找史料条目',{exact:true}).click();
    await result(3).press('Enter');
    await header.getByText('只读预览 · 第 3 条',{exact:true}).waitFor();
    await visibleBody(frozen[2].event);
    const validCitations=await citations.textContent();
    assert(validCitations?.trim());

    await inject(4,replay=>{replay.event=frozen[4];});
    await Promise.all([reply(4),result(4).press('Enter')]);
    if(baseline) {
      await header.getByText('只读预览 · 第 4 条',{exact:true}).waitFor();
      await visibleBody(frozen[4].event);
      assert(!await warning.isVisible());
    } else {
      await warning.waitFor();
      assert.equal(await body.textContent(),frozen[2].event);
      assert.equal(await citations.textContent(),validCitations);
    }

    const falseLocator='QA 不属于该条目的出处位置';
    await inject(4,replay=>{
      assert(replay.event.sources.length);
      replay.event.sources[0].locator=falseLocator;
    });
    await Promise.all([reply(4),result(4).press('Enter')]);
    if(baseline) {
      await citations.getByText(falseLocator,{exact:true}).waitFor();
    } else {
      await warning.waitFor();
      assert.equal(await citations.textContent(),validCitations);
      assert(!await citations.getByText(falseLocator,{exact:true}).count());
    }

    await inject(4,replay=>{replay.event=null;});
    await Promise.all([reply(4),result(4).press('Enter')]);
    await noPending();
    if(baseline) {
      assert(!await warning.isVisible(),'Old build unexpectedly refused the incomplete preview');
    } else {
      await warning.waitFor();
      assert.equal(await body.textContent(),frozen[2].event);
      assert.equal(await citations.textContent(),validCitations);
      assert(await shown.isVisible());
      await inject(4,replay=>{replay.event=Object.fromEntries(Object.entries(replay.event).reverse());});
      await result(4).press('Enter');
      await header.getByText('只读预览 · 第 4 条',{exact:true}).waitFor();
      await visibleBody(frozen[3].event);
      assert(!await warning.count());
      await history.getByRole('button',{name:'返回已保存位置',exact:true}).click();
      await header.waitFor({state:'hidden'});
      await shown.waitFor();
      await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='查看第 4 条史料');
      assert.deepEqual(errors,[]);
    }
    assert((await checkpoint()).equals(original));
    assert.deepEqual(writes,[]);
    return baseline ? {wrongFrozenEntryAccepted:true,wrongLocatorAccepted:true,incompletePreviewHadNoWarning:true,
      consoleOrPageErrors:errors.length,checkpointUnchanged:true} : {wrongFrozenEntryRejected:true,wrongLocatorRejected:true,
      incompletePreviewRejected:true,previousPreviewPreserved:true,explicitRetryAndReturnWorked:true,returnedKeyboardFocus:true,
      acceptsReorderedObjectKeys:true,savedTabSelectedBeforeOpen:true,
      savedEntry:entry,writes:writes.length,pageErrors:errors.length,checkpointUnchanged:true};
  } finally {
    await context.close();
  }
}

try {
  process.stdout.write(JSON.stringify({engine,fixed:await exercise(fixedId,1),documentary:await exercise(b,2)}));
} finally {
  await browser.close();
}
