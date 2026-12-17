import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {randomBytes} from 'node:crypto';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,folder,subjects,engine,baseline}=JSON.parse(raw);
const origins=new Set([front,api]);
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch();
const firstQuestion='请核对公开文书登记日期。';
const laterQuestion='请说明公开文书的公布出处。';
const deferred=()=>{
  let resolve;
  const promise=new Promise(r=>{resolve=r;});
  return {promise,resolve};
};

async function exercise(sid,kind,unsent) {
  const isChat=kind==='chat';
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  page.setDefaultTimeout(15000);
  await page.addInitScript(({api,sid})=>{
    localStorage.setItem('gentactix-session',sid);
    let notify;
    const status=phase=>({phase,reason:phase==='ready'?'':'exited',canRestart:phase!=='ready'});
    // Only the desktop status notification is injected. The saved archive,
    // concurrent writers and both results are provided by the real API.
    window.gentactix={backendUrl:api,backendStatus:async()=>status('ready'),
      onBackendState:callback=>{notify=callback;return()=>{notify=undefined;};}};
    window.qaBackendStatus=phase=>notify(status(phase));
  },{api,sid});
  const address=api+'/api/sessions/'+sid;
  const endpoint=address+'/'+kind;
  const requestKey=isChat?'question_request_id':'review_request_id';
  const checkpoint=()=>readFile(join(folder,'session_dir',sid+'.json'));
  const tab=page.getByTestId('analysis-tab-'+kind);
  const show=async()=>{if(await tab.getAttribute('aria-expanded')!=='true') await tab.click();};
  const input=page.getByRole('textbox',{name:'史料问题'});
  const displayed=page.locator(isChat?'.chat-log .msg':'.review article');
  const status=page.getByTestId('desktop-backend-recovery');
  const entry=page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
  const posts=[],errors=[];
  let cancelled=0;
  page.on('request',r=>{if(r.url()===endpoint&&r.method()==='POST') posts.push(r.postDataJSON()[requestKey]);});
  page.on('requestfailed',r=>{if(r.url()===endpoint) cancelled++;});
  page.on('pageerror',e=>errors.push(e.message));
  const read=async()=>{
    const saved=await page.request.get(address);
    assert(saved.ok());
    return saved.json();
  };
  const pending=()=>page.evaluate(({sid,kind})=>Object.keys(sessionStorage).filter(k=>
    k.startsWith('gentactix-documentary-'+kind+':') && k.includes(sid)).map(k=>sessionStorage.getItem(k)),
  {sid,kind:isChat?'question':'review'});
  const original=await checkpoint();
  const captured=deferred(),release=deferred(),done=deferred();
  try {
    await page.goto(front+'/?backend='+api);
    await entry.waitFor();
    await page.waitForFunction(()=>!document.querySelector('.workspace-quick-actions .advance-button')?.disabled);
    const initial=await read();
    const send=async()=>{
      if(isChat) {
        await show();
        await input.fill(firstQuestion);
        await input.press('Enter');
      } else {
        const button=page.getByRole('button',{name:/呼叫总参谋长复盘/});
        if(!await button.isVisible()) await page.getByTestId('top-controls').click();
        await button.click();
      }
    };
    await page.route(endpoint,async route=>{
      try {
        if(unsent){
          captured.resolve(null);
          await release.promise;
          await route.abort().catch(()=>{});
          return;
        }
        const saved=await route.fetch();
        assert(saved.ok());
        captured.resolve(await saved.json());
        await release.promise;
        await route.fulfill({response:saved}).catch(()=>{});
      } catch(error){ captured.resolve(error); }
      finally { done.resolve(); }
    },{times:1});
    await send();
    const old=await captured.promise;
    if(old instanceof Error) throw old;
    await page.evaluate(()=>window.qaBackendStatus('offline'));
    await status.getByText('本机后端已退出。',{exact:true}).waitFor();
    if(!baseline) assert(await page.getByRole('button',isChat?{name:'发送',exact:true}:{name:/呼叫总参谋长复盘/}).isDisabled());
    if(!unsent){
      const binding={expected_turn:1,expected_archive_instance:initial.archive_identity.instance,
        expected_dataset_hash:initial.archive_identity.dataset_hash,[requestKey]:randomBytes(16).toString('hex')};
      const saved=await page.request.post(endpoint,{data:isChat?{...binding,message:laterQuestion}:binding});
      assert(saved.ok());
      const later=await saved.json();
      assert.deepEqual(later.archive_identity,old.archive_identity);
    }
    const savedBeforeRelease=await checkpoint();
    assert.equal(savedBeforeRelease.equals(original),unsent);
    await page.evaluate(()=>window.qaBackendStatus('ready'));
    await status.waitFor({state:'hidden'});
    await show();

    if(unsent){
      release.resolve();
      await done.promise;
      await page.waitForFunction(q=>document.querySelector('input[aria-label="史料问题"]')?.value===q,firstQuestion);
      assert.deepEqual(await pending(),[posts[0]]);
      assert((await checkpoint()).equals(original));
      await input.press('Enter');
      await displayed.filter({hasText:firstQuestion}).waitFor();
      await page.locator('.chat-log .msg.assistant').waitFor();
      assert.deepEqual(posts,[posts[0],posts[0]]);
      const after=await read();
      assert.equal(after.chat_messages.length,2);
      assert.equal(after.chat_messages[0].question_request_id,posts[0]);
      return {draftRestored:true,reusedRequest:true,onlyOneAnswerSaved:true,offlineSubmissionBlocked:true,
        cancelledRequests:cancelled,pageErrors:errors};
    }

    const actual=await read();
    const oldText=isChat?firstQuestion:old.review.text.match(/文书出处复核第 \d+ 次。/)[0];
    const newText=isChat?laterQuestion:actual.review.text.match(/文书出处复核第 \d+ 次。/)[0];
    assert.notEqual(oldText,newText);
    await displayed.filter({hasText:newText}).waitFor();
    release.resolve();
    await done.promise;
    if(baseline){
      await displayed.filter({hasText:newText}).waitFor({state:'hidden'});
      await displayed.filter({hasText:oldText}).waitFor();
      assert((await checkpoint()).equals(savedBeforeRelease));
      return {newResultOverwritten:true,diskUnchanged:true,posts:posts.length};
    }
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    assert(await displayed.filter({hasText:newText}).isVisible());
    assert.deepEqual(await pending(),[posts[0]]);
    assert((await checkpoint()).equals(savedBeforeRelease) && posts.length===1 && cancelled===1);
    assert.deepEqual(errors,[]);
    return {newResultPreserved:true,unresolvedReceiptRetained:true,diskUnchanged:true,offlineSubmissionBlocked:true,posts:posts.length,
      cancelledRequests:cancelled,pageErrors:errors};
  } finally {
    release.resolve();
    await context.close();
  }
}

try {
  const report={engine};
  for(const [mode,sid] of Object.entries(subjects)) report[mode]=await exercise(sid,mode==='review'?'review':'chat',mode==='unsent');
  process.stdout.write(JSON.stringify(report));
} finally {
  await browser.close();
}
