import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {readFile,readdir} from 'node:fs/promises';
import {join} from 'node:path';

const [module,raw]=process.argv.slice(2);
const {front,api,engine,sid,output,baseline,initialDigest}=JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin))&&/^[a-f0-9]{12}$/.test(sid));
const browser=await createRequire(import.meta.url)(module)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(17000);
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
const page=await context.newPage(),writes=[],errors=[];
const archive='/api/sessions/'+sid, route='/__qa/documentary-sync/'+sid;
const dir=join(output,'session_dir');
const digest=async()=>createHash('sha256').update(await readFile(join(dir,sid+'.json'))).digest('hex');
page.on('pageerror',err=>errors.push(err.message));
page.on('request',r=>{
  const url=new URL(r.url());
  if(url.origin===api&&url.pathname.startsWith('/api/')&&!['GET','OPTIONS'].includes(r.method()))
    writes.push([r.method(),url.pathname]);
});
const get=async path=>{
  const reply=await page.request.get(api+path);
  assert(reply.ok());
  return reply.json();
};
const arm=async phase=>assert((await page.request.post(api+route+'?phase='+phase)).ok());
const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
const notice=page.getByTestId('archive-directory-sync-notice');
const next=page.getByRole('button',{name:'推进下一史料事件',exact:true});
const journal=join(output,'dsh_home','gentactix-documentary-role-state');
const roleState=async()=>{
  const entries=(await readdir(journal)).filter(name=>name.endsWith('.json'));
  assert.equal(entries.length,1);
  return JSON.parse(await readFile(join(journal,entries[0]),'utf8'));
};
const reading=state=>({turn:state.turn_count,history:state.history,commentary:state.history_commentary,
  chat:state.chat_messages,review:state.review,source:state.war_state.history_replay});
const enabled=locator=>locator.and(page.locator(':enabled'));
const action=async(path,button)=>{
  const [response]=await Promise.all([
    page.waitForResponse(r=>r.url()===api+path&&r.request().method()==='POST'),
    enabled(button).press('Enter'),
  ]);
  return [response.status(),await response.json()];
};

try{
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator('[data-session-id="'+sid+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
  await entry(1).waitFor();
  assert.equal(await digest(),initialDigest);
  const initialReading=reading(await get(archive));
  const initial=(await get(route)).events;
  assert.deepEqual(initial.map(r=>r.phase),baseline?['file']:['file','directory']);
  if(!baseline){
    assert(initial[1].visibleDigest===initialDigest&&!initial[1].candidatePresent);
    assert.equal((await roleState()).committed,true);
  }

  await arm('file');
  const [failure,failed]=await action(archive+'/next',next);
  assert.equal(failure,baseline?502:507);
  const detail=failed.detail?.message??failed.detail;
  if(baseline){
    assert(detail.includes('.documentary.tmp'));
  }else{
    assert.equal(failed.detail.code,'archive_storage_full');
    assert(detail.includes('请释放空间后重试')&&!detail.includes('.documentary.tmp'));
    await page.getByText(/请释放空间后重试/).first().waitFor();
  }
  await entry(1).waitFor();
  const retained=await get(archive);
  assert.deepEqual(reading(retained),initialReading);
  if(!baseline)assert(!JSON.stringify(retained).includes('.documentary.tmp'));
  assert(!(await readdir(dir)).some(name=>name.endsWith('.documentary.tmp')));
  const failedWrite=(await get(route)).events.find(row=>row.failed);
  // A failed-operation audit can be saved separately. It must not carry the
  // just-generated frame or overwrite the old file at the failed fsync.
  assert(failedWrite.phase==='file'&&failedWrite.visibleDigest===initialDigest&&failedWrite.candidatePresent);
  assert.equal(await notice.count(),0);

  await arm('directory');
  const [committed,second]=await action(archive+'/next',next);
  assert.equal(committed,200);
  assert.equal(second.turn_count,1);
  await entry(2).waitFor();
  const afterSecond=await digest();
  assert.notEqual(afterSecond,initialDigest);
  const phase2=await get(route);
  let pendingMemory;
  if(baseline){
    assert.equal(phase2.armed,'directory');
    assert.equal(await notice.count(),0);
    assert(!second.archive_progress.directory_sync_unconfirmed);
  }else{
    assert.equal(phase2.armed,null);
    assert.equal(second.archive_progress.directory_sync_unconfirmed,true);
    await notice.filter({hasText:'已写入'}).waitFor();
    const observed=await get(archive);
    assert.equal(observed.archive_progress.directory_sync_unconfirmed,true);
    const last=phase2.events.at(-1);
    assert(last.phase==='directory' && last.failed && !last.candidatePresent && last.visibleDigest===afterSecond);
    assert.deepEqual(phase2.events.map(r=>r.phase),['file','directory','file','file','directory','file','directory']);
    const exported=await get(archive+'/export?compact=true');
    assert(exported.session.turn_count===1 && !('_local_archive_directory_unconfirmed' in exported.session));
    pendingMemory=await roleState();
    assert.equal(pendingMemory.committed,false);
  }

  await page.getByTestId('analysis-tab-chat').press('Enter');
  await page.getByRole('textbox',{name:'史料问题'}).fill('请核对这份公开文书的出处。');
  const [question,answered]=await action(archive+'/chat',page.getByRole('button',{name:'发送',exact:true}));
  assert.equal(question,200);
  assert(answered.chat_messages.some(row=>row.role==='assistant'&&row.content.includes('封存原文')));
  await notice.waitFor({state:'hidden'});
  assert(await entry(2).isVisible());
  const finalDigest=await digest();
  const final=await get(route);
  if(!baseline){
    assert.deepEqual(final.events.slice(-2).map(r=>r.phase),['file','directory']);
    assert(final.events.at(-1).visibleDigest===finalDigest&&!final.events.at(-1).failed);
    assert(!(await get(archive)).archive_progress.directory_sync_unconfirmed);
    const recoveredMemory=await roleState();
    assert(recoveredMemory.committed&&recoveredMemory.generation!==pendingMemory.generation);
  }
  assert.deepEqual(writes,[['POST',archive+'/next'],['POST',archive+'/next'],['POST',archive+'/chat']]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({engine,baseline,initialDirectorySynced:!baseline,fileFailureStatus:failure,
    fileFailureRetainedReading:true,directoryFailurePublishedEntry:2,directoryFailureVisible:!baseline,
    annotationClearedWarning:!baseline,annotationSaved:true,memoryWaitedForConfirmedArchive:!baseline,
    finalDigest,calls:writes.length,events:final.events,pageErrors:errors}));
}catch(error){
  await page.screenshot({path:join(output,'failure.png'),timeout:2500}).catch(()=>{});
  throw error;
}finally{await browser.close();}
