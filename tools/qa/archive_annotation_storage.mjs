import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,folder,annotated:sid,engine,baseline}=JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) && /^[a-f0-9]{12}$/.test(sid));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:1280,height:850}});
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
await context.addInitScript(({origin,id})=>{
  if(location.origin!==origin) return;
  localStorage.setItem('gentactix-session',id);
  const original=Storage.prototype.setItem;
  Storage.prototype.setItem=function(key,...args){
    if(this===sessionStorage && /^gentactix-documentary-(question|review):/.test(key))
      throw new DOMException('QA annotation tab storage denied','SecurityError');
    return original.call(this,key,...args);
  };
},{origin:front,id:sid});
const page=await context.newPage();
page.setDefaultTimeout(15000);
const question='这份公开文书的发布日期和出处是什么？';
const address=`${api}/api/sessions/${sid}`;
const input=page.getByRole('textbox',{name:'史料问题'});
const entry=page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
const posts={chat:[],review:[]}, errors=[];
const identityField={chat:'question_request_id',review:'review_request_id'};
const checkpoint=()=>readFile(join(folder,'session_dir',sid+'.json'));
const activeButtons=()=>page.locator('.workspace-quick-actions .advance-button:enabled').waitFor();
const saved=async()=>{
  const response=await page.request.get(address);
  assert(response.ok());
  return response.json();
};
const keys=()=>page.evaluate(()=>Object.keys(localStorage).filter(key=>key.startsWith('gentactix-archive-annotation-fallback:')));
let unreadable;
page.on('pageerror',e=>errors.push(e.message));
page.on('request',req=>{
  for(const kind of Object.keys(posts)) if(req.url()===`${address}/${kind}` && req.method()==='POST')
    posts[kind].push(req.postDataJSON()[identityField[kind]]);
});
const show=async kind=>{
  const button=page.getByTestId('analysis-tab-'+kind);
  if(await button.getAttribute('aria-expanded')!=='true') await button.click();
};
const submit=async(kind,text=question)=>{
  if(kind==='chat') {
    await show('chat'); await input.fill(text); await input.press('Enter');
  } else {
    const button=page.getByRole('button',{name:/呼叫总参谋长复盘/});
    if(!await button.isVisible()) await page.getByTestId('top-controls').click();
    await button.click();
  }
};
const reload=async()=>{
  await page.waitForLoadState('networkidle');
  await page.reload({waitUntil:'domcontentloaded'});
  await entry.waitFor(); await activeButtons();
};
const getChecks=async kind=>{
  const checked=page.waitForResponse(r=>r.url().startsWith(address+'?') &&
    new URL(r.url()).searchParams.has('expected_archive_instance') && r.request().method()==='GET');
  await submit(kind);
  assert((await checked).ok());
  await activeButtons();
};

try {
  await page.goto(`${front}/?backend=${api}`);
  await entry.waitFor(); await activeButtons();
  await page.evaluate(()=>history.replaceState({otherState:true},'', '#classroom&gentactix-import=0123456789abcdef0123456789abcdef'));
  const originalFragment='#classroom&gentactix-import=0123456789abcdef0123456789abcdef';
  await page.route(url=>url.origin+url.pathname===address && url.searchParams.has('expected_archive_instance'),async route=>{
    if(!unreadable) return route.continue();
    unreadable=false;
    const reply=await route.fetch();
    const body=await reply.json(); body.chat_messages=null;
    await route.fulfill({response:reply,json:body});
  });
  for(const kind of ['chat','review']) {
    unreadable=true;
    await page.route(`${address}/${kind}`,async route=>{
      const response=await route.fetch({maxRetries:0});
      assert(response.ok());
      const snapshot=await response.json(); snapshot.notices=null;
      await route.fulfill({response,json:snapshot});
    },{times:1});
    await submit(kind);
    await page.getByText(kind==='chat' ? /未收到问答回执，保存结果尚未确认/ : /未收到复盘回执，保存结果尚未确认/).first().waitFor();
    assert.equal(posts[kind].length,1);
    await activeButtons();
  }
  const persisted=await checkpoint();
  const before=await saved();
  assert.equal(before.chat_messages.filter(v=>v.role==='user' && v.content===question).length,1);
  assert.equal(before.review.request_id,posts.review[0]);
  if(!baseline) {
    const state=await page.evaluate(()=>({hash:location.hash,data:history.state,stored:Object.entries(localStorage)
      .filter(([key])=>key.startsWith('gentactix-archive-annotation-fallback:'))}));
    assert.match(state.hash,new RegExp('^'+originalFragment+'&gentactix-annotation=[a-f0-9]{32}$'));
    assert.deepEqual(state.data,{otherState:true});
    assert.equal(state.stored.length,1);
    const [key,raw]=state.stored[0];
    assert(![question,sid,...posts.chat,...posts.review].some(rawText=>(state.hash+key).includes(rawText)));
    const markers=JSON.parse(raw);
    assert.equal(markers.length,2);
    for(const row of markers) assert.deepEqual(Object.keys(row).sort(),['hash','id']);
    assert(!raw.includes(question));
  }
  await reload();
  if(baseline) {
    for(const kind of ['chat','review']) {
      const request=page.waitForResponse(r=>r.url()===`${address}/${kind}` && r.request().method()==='POST');
      await submit(kind);
      assert((await request).ok()); await activeButtons();
      assert.equal(posts[kind].length,2); assert.notEqual(posts[kind][0],posts[kind][1]);
    }
    const after=await saved();
    assert.equal(after.chat_messages.filter(v=>v.role==='user' && v.content===question).length,2);
    assert.notEqual(after.review.request_id,before.review.request_id);
    returnReport({bothGeneratedAgain:true,questionDuplicates:2,originalReviewReplaced:true});
  } else {
    await getChecks('chat');
    assert.equal((await keys()).length,1);
    assert(persisted.equals(await checkpoint()));
    await reload();
    await getChecks('review');
    await page.waitForFunction(fragment=>location.hash===fragment &&
      !Object.keys(localStorage).some(k=>k.startsWith('gentactix-archive-annotation-fallback:')),originalFragment);
    assert.deepEqual(Object.values(posts).map(r=>r.length),[1,1]);
    assert(persisted.equals(await checkpoint()));
    await page.evaluate(()=>{history.replaceState=()=>{throw new DOMException('QA fallback disabled','SecurityError');};});
    await submit('chat','请核对文书中使用的年号。');
    await page.getByText(/无法保存本次史料操作的核对记录，未提交模型请求/).first().waitFor();
    assert.equal(await input.inputValue(),'请核对文书中使用的年号。');
    await activeButtons();
    await submit('review');
    await page.getByText(/无法保存本次史料操作的核对记录，未提交模型请求/).first().waitFor();
    assert.deepEqual(Object.values(posts).map(r=>r.length),[1,1]);
    assert(persisted.equals(await checkpoint()));
    assert.deepEqual(errors,[]);
    returnReport({onePostEach:true,bothRecoveredReadOnly:true,otherReceiptSurvivedRefresh:true,
      noPlaintextPersisted:true,independentFragmentPreserved:true,checkpointUnchanged:true,
      noGenerationWithoutRecovery:true,draftPreserved:true,pageErrors:0});
  }
} finally {await browser.close();}

function returnReport(fields) {process.stdout.write(JSON.stringify({engine,...fields}));}
