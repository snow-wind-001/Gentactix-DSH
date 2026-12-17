import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,folder,subjects,engine,baseline}=JSON.parse(raw);
const origins=new Set([front,api]);
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch();
const question='请核对本条公开文书的登记日期。';
const falseText='QA 串入了不属于本次请求的文字。';

async function exercise(sid,kind,unconfirmed) {
  const isChat=kind==='chat';
  const context=await browser.newContext({viewport:{width:1280,height:850}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  page.setDefaultTimeout(12000);
  const address=api+'/api/sessions/'+sid;
  const endpoint=address+'/'+kind;
  const requestKey=isChat?'question_request_id':'review_request_id';
  const checkpoint=()=>readFile(join(folder,'session_dir',sid+'.json'));
  const before=await checkpoint();
  const posts=[],errors=[];
  let receiptReads=0,committed,firstState;
  const input=page.getByRole('textbox',{name:'史料问题'});
  const pending=()=>page.evaluate(({sid,prefix})=>Object.keys(sessionStorage)
    .filter(key=>key.startsWith(prefix)&&key.includes(sid)).map(key=>sessionStorage.getItem(key)),
  {sid,prefix:'gentactix-documentary-'+(isChat?'question':'review')+':'});
  const display=page.locator(isChat?'.chat-log .msg.assistant':'.review article');
  const tab=page.getByTestId('analysis-tab-'+(isChat?'chat':'review'));
  const show=async()=>{if(await tab.getAttribute('aria-expanded')!=='true') await tab.click();};
  const send=async()=>{
    if(isChat) {
      await show();
      await input.fill(question);
      await input.press('Enter');
    } else {
      const button=page.getByRole('button',{name:/呼叫总参谋长复盘/});
      if(!await button.isVisible()) await page.getByTestId('top-controls').click();
      await button.click();
    }
  };
  const confirmed=()=>page.waitForResponse(r=>r.url()===endpoint && r.request().method()==='POST' && r.status()===200);
  const warning=page.getByText(isChat?'未收到问答回执，已从存档恢复本次回答。':'未收到复盘回执，已从存档恢复本次复盘。',{exact:true}).first();
  const unknown=page.getByText(isChat?/未收到问答回执，保存结果尚未确认/:/未收到复盘回执，保存结果尚未确认/).first();
  const originalLine=()=>isChat?firstState.chat_messages.at(-1).content:
    firstState.review.text.match(/文书出处复核第 \d+ 次。/)[0];
  const noTicket=()=>page.waitForFunction(({sid,kind})=>!Object.keys(sessionStorage).some(k=>
    k.startsWith('gentactix-documentary-'+kind+':')&&k.includes(sid)),{sid,kind:isChat?'question':'review'});

  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(m.type()==='error' && /TypeError|reading 'filter'|filter.*null/.test(m.text())) errors.push(m.text());});
  page.on('request',r=>{if(r.url()===endpoint && r.method()==='POST') posts.push(r.postDataJSON()[requestKey]);});

  try {
    await page.addInitScript(id=>localStorage.setItem('gentactix-session',id),sid);
    await page.goto(front+'/?backend='+api);
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    await page.waitForFunction(()=>!document.querySelector('.workspace-quick-actions .advance-button')?.disabled);
    await page.route(url=>url.origin+url.pathname===address && url.searchParams.has('expected_archive_instance'),async route=>{
      receiptReads++;
      if(!unconfirmed || receiptReads>1) return route.continue();
      const saved=await route.fetch();
      assert(saved.ok());
      const json=await saved.json();
      json[isChat?'chat_messages':'review']=null;
      return route.fulfill({status:200,json,headers:{'Access-Control-Allow-Origin':front}});
    });
    await page.route(endpoint,async route=>{
      const saved=await route.fetch();
      assert(saved.ok());
      firstState=await saved.json();
      committed=await checkpoint();
      assert(!committed.equals(before));
      const json=structuredClone(firstState);
      if(unconfirmed) json.notices=null;
      else if(isChat){
        json.chat_messages.at(-2).question_request_id='f'.repeat(32);
        json.chat_messages.at(-1).content=falseText;
      }else{
        json.review.request_id='f'.repeat(32);
        json.review.text=falseText;
      }
      await route.fulfill({status:200,json,headers:{'Access-Control-Allow-Origin':front}});
    },{times:1});
    await Promise.all([confirmed(),send()]);
    if(baseline){
      await show();
      await display.filter({hasText:falseText}).waitFor();
      await noTicket();
      assert.equal(posts.length,1);
      assert.equal(receiptReads,0);
      assert((await checkpoint()).equals(committed));
      return {foreignResultDisplayed:true,ticketDiscarded:true,receiptReads,checkpointUnchanged:true};
    }
    if(unconfirmed){
      await unknown.waitFor();
      assert.deepEqual(await pending(),[posts[0]]);
      assert.equal(posts.length,1);
      if(isChat) assert.equal(await input.inputValue(),question);
      await Promise.all([confirmed(),send()]);
      assert(posts.length===2 && posts[0]===posts[1]);
    } else {
      await warning.waitFor();
      assert.equal(posts.length,1);
    }
    await show();
    await display.filter({hasText:originalLine()}).waitFor();
    assert(!await display.filter({hasText:falseText}).count());
    await noTicket();
    assert.equal(receiptReads,1);
    assert((await checkpoint()).equals(committed));
    assert.deepEqual(errors,[]);
    return {recoveredOriginalResult:true,explicitRetryReusedRequest:unconfirmed,receiptReads,posts:posts.length,
      checkpointUnchanged:true,pageErrors:errors.length};
  } finally {
    await context.close();
  }
}

try {
  const report={engine};
  for(const [mode,sid] of Object.entries(subjects))
    report[mode]=await exercise(sid,mode.startsWith('chat')?'chat':'review',mode.endsWith('Unconfirmed'));
  process.stdout.write(JSON.stringify(report));
} finally {
  await browser.close();
}
