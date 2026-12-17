// Verify whether the operation's terminal reply supersedes a lost cancel reply.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [dependency,raw]=process.argv.slice(2);
const {engine,front,api,out,a,b,cancelReceipt}=JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert([a,b].every(id=>/^[a-f0-9]{12}$/.test(id)) && a!==b);
const browser=await createRequire(import.meta.url)(dependency)[engine].launch();
const admin=await browser.newContext();
const gate=api+'/__qa/documentary-wait';
const outcomes=[];

async function verify(id, delivered){
  const archive=api+'/api/sessions/'+id;
  const pathname=join(out,'session_dir',id+'.json');
  const read=async()=>JSON.parse(await readFile(pathname));
  const old=await read();
  const context=await browser.newContext({viewport:{width:390,height:844}});
  context.setDefaultTimeout(14000);
  await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
  try{
    const page=await context.newPage();
    const errors=[],writes=[];
    page.on('pageerror',error=>errors.push(error.name));
    page.on('request',request=>{
      if(request.url().startsWith(archive+'/') && request.method()==='POST')writes.push(request.url());
    });
    const enabled=page.locator(':enabled');
    const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
    const advance=page.getByRole('button',{name:'推进下一史料事件',exact:true}).and(enabled);
    const cancel=page.locator('.workspace-command-bar').getByRole('button',{name:'取消',exact:true}).and(enabled);
    await page.goto(front+'/?backend='+encodeURIComponent(api));
    await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
    await page.locator('[data-session-id="'+id+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
    await entry(1).waitFor();
    const result=page.waitForResponse(r=>r.url()===archive+'/next' && r.request().method()==='POST');
    await advance.press('Enter');
    await cancel.waitFor();
    const owner=await (await admin.request.get(archive+'/progress')).json();
    assert(owner.active && /^[a-f0-9]{32}$/.test(owner.operation_id));
    await page.route(archive+'/progress',route=>route.request().method()==='GET'
      ? route.fulfill({status:503,json:{detail:'测试进度暂不可用'},headers:{'access-control-allow-origin':front}})
      : route.continue());
    await page.getByTestId('operation-status-offline').waitFor();
    let acceptedOnServer=false;
    await page.route(archive+'/cancel',async route=>{
      assert.equal(route.request().postDataJSON().operation_id,owner.operation_id);
      if(delivered){
        const ack=await route.fetch({maxRetries:0});
        acceptedOnServer=ack.ok() && (await ack.json()).accepted===true;
      }
      await route.abort();
    },{times:1});
    await cancel.press('Enter');
    const provisional=page.locator('.workspace-status-message').filter({hasText:/暂未收到取消回执|TypeError|Failed to fetch|NetworkError|Load failed/i});
    await provisional.waitFor();
    const provisionalText=await provisional.innerText();
    assert.equal(acceptedOnServer,delivered);
    assert((await admin.request.post(gate)).ok());
    const reply=await result;
    assert.equal(reply.status(),delivered?409:200);
    if(delivered)assert.equal((await reply.json()).detail.code,'documentary_advance_cancelled');
    const finalEntry=delivered?1:2;
    await entry(finalEntry).waitFor();
    const terminal=page.getByTestId('operation-progress');
    await page.waitForFunction(status=>document.querySelector('[data-testid="operation-progress"]')?.dataset.state===status,
      delivered?'cancelled':'success');
    const state=await terminal.getAttribute('data-state');
    const staleAlert=await provisional.isVisible();
    const finalAlert=await page.locator('.workspace-status-message.error').allTextContents();
    const stored=await read();
    if(delivered){
      await page.getByText('本次史料讲解已取消，原史料与讲解保留。',{exact:true}).waitFor();
      await page.waitForFunction(()=>document.activeElement?.matches('.workspace-command-bar .advance-button:enabled'));
      const {failed_operations:before=[],...oldReading}=old.session;
      const {failed_operations:after=[],...newReading}=stored.session;
      assert.deepEqual(oldReading,newReading);
      assert.deepEqual(after.slice(0,-1),before);
      assert.equal(after.length,before.length+1);
      assert.equal(after.at(-1).operation_id,owner.operation_id);
    }else{
      assert.equal(stored.session.turn_count,1);
      assert.equal(stored.session.history_commentary.cursor,1);
      assert.deepEqual(stored.session.failed_operations,old.session.failed_operations);
    }
    assert.deepEqual(writes,[archive+'/next',archive+'/cancel']);
    assert.deepEqual(errors,[]);
    if(cancelReceipt==='baseline'){
      assert(staleAlert && finalAlert.some(text=>/TypeError|Failed to fetch|NetworkError|Load failed/i.test(text)));
    }else{
      assert.match(provisionalText,/暂未收到取消回执/);
      assert(!staleAlert && finalAlert.length===0);
    }
    return {delivered,acceptedOnServer,status:reply.status(),finalEntry,state,staleAlert,
      pageErrors:errors,provisionalText,finalAlert,writes:writes.length};
  }finally{
    await context.close();
  }
}

try{
  outcomes.push(await verify(a,true));
  assert((await admin.request.post(gate+'/reset')).ok());
  outcomes.push(await verify(b,false));
  console.log(JSON.stringify({engine,outcomes}));
}finally{
  await admin.request.post(gate).catch(()=>{});
  await browser.close();
}
