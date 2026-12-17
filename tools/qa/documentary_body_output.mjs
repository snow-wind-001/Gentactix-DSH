import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [modulePath, raw]=process.argv.slice(2);
const {engine,front,api,out}=JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(9000);
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
const page=await context.newPage();
const errors=[], requests=[], statuses=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.method()==='POST' && request.url().startsWith(api+'/api/sessions/')) requests.push(request.url());
});
const list=api+'/api/sessions', launchPath=list+'/documentary-launch';
const get=async(url)=>{
  const response=await page.request.get(url);
  assert(response.ok());
  return response.json();
};
const post=async(url,action,status,text)=>{
  const [response]=await Promise.all([
    page.waitForResponse(item=>item.url()===url && item.request().method()==='POST'),
    action(),
  ]);
  assert.equal(response.status(),status);
  statuses.push(status);
  const result=await response.json();
  if(text) assert((result.detail?.message ?? result.detail).includes(text));
  return result;
};
const event=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
const prosaicFields=snapshot=>({
  turn:snapshot.turn_count, source:snapshot.war_state.history_replay.cursor,
  history:snapshot.history, commentary:snapshot.history_commentary,
  chat:snapshot.chat_messages, review:snapshot.review,
});
const failed=async message=>{
  await page.locator('[data-testid="operation-progress"][data-state="failed"]').waitFor({state:'attached'});
  await page.getByText(new RegExp(message)).first().waitFor({state:'attached'});
};
try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:/继续配置/}).click();
  await page.locator('#draft-mode').selectOption('analysis');
  await page.getByTestId('execution-backend').selectOption('narrative');
  await page.locator('#replay-source-version').selectOption('1.4.0');
  const launch=page.getByTestId('launch-start');
  const rejection=await post(launchPath,()=>launch.press('Enter'),409,'模型未返回可阅读的讲解正文');
  assert.equal(rejection.detail.code,'documentary_launch_not_saved');
  await page.getByTestId('fixed-launch-feedback').getByText(/模型未返回可阅读的讲解正文/).waitFor();
  assert.deepEqual((await get(list)).sessions,[]);
  assert.equal(await page.getByTestId('fixed-launch-check').count(),0);
  const first=await post(launchPath,()=>launch.press('Enter'),200);
  await event(1).waitFor();
  const {session_id:sid}=first, path=list+'/'+sid;
  assert(first.history_commentary.explanation.startsWith('公开文书讲解'));

  await page.getByTestId('analysis-tab-chat').click();
  const question='请核对公开文书的日期和出处。';
  const input=page.getByRole('textbox',{name:'史料问题'}), send=page.getByRole('button',{name:'发送',exact:true});
  await input.fill(question);
  await post(path+'/chat',()=>send.press('Enter'),502,'本次问答未保存');
  await failed('本次问答未保存');
  assert.equal(await input.inputValue(),question);
  assert.deepEqual(prosaicFields(await get(path)),prosaicFields(first));
  const answered=await post(path+'/chat',()=>send.press('Enter'),200);
  assert.equal(answered.chat_messages.length,2);
  assert(answered.chat_messages[1].content.startsWith('公开文书回答'));

  const review=page.getByRole('button',{name:/呼叫总参谋长复盘/});
  const startReview=async()=>{
    if(!await review.isVisible()) await page.getByTestId('top-controls').click();
    await review.press('Enter');
  };
  await post(path+'/review',startReview,502,'本次复盘未保存');
  await failed('本次复盘未保存');
  assert.deepEqual(prosaicFields(await get(path)),prosaicFields(answered));
  const reviewed=await post(path+'/review',startReview,200);
  assert(reviewed.review.text.startsWith('公开文书复盘'));

  const next=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  await post(path+'/next',()=>next.press('Enter'),409,'本次未保存史料条目');
  await failed('本次未保存史料条目');
  await event(1).waitFor();
  assert.deepEqual(prosaicFields(await get(path)),prosaicFields(reviewed));
  const second=await post(path+'/next',()=>next.press('Enter'),200);
  await event(2).waitFor();
  assert.equal(second.turn_count,1);
  assert.equal(second.history.length,2);
  assert.deepEqual((await get(list)).sessions.map(row=>row.session_id),[sid]);
  assert.deepEqual(requests,[launchPath,launchPath,path+'/chat',path+'/chat',
    path+'/review',path+'/review',path+'/next',path+'/next']);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({engine,sid,statuses,failuresShown:true,questionDraftPreserved:true,
    existingContentPreserved:true,exactlyOneExplicitRetryEach:true,entry:2,pageErrors:errors}));
} catch(error) {
  await page.screenshot({path:join(out,'failure.png'),timeout:2500}).catch(()=>{});
  throw error;
} finally { await browser.close(); }
