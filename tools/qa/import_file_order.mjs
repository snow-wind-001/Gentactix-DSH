import assert from 'node:assert/strict';
import {randomBytes,randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front,api,engine,battle,version,out,baseline} = JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const context = await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(10000);
await context.route(url=>url.origin!==front && url.origin!==api, route=>route.abort());
const page = await context.newPage();
const sessions=api+'/api/sessions', restore=sessions+'/import', validation=restore+'/preview';
const calls=[], errors=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())){
    calls.push({url:request.url(),payload:request.postDataJSON()});
  }
});
const json = async response=>{
  assert(response.ok(),response.status()+' '+response.url());
  return response.json();
};
const seed=await context.request.post(sessions+'/fixed-launch',{data:{
  launch_id:randomUUID().replaceAll('-',''),battle,source_version:version,
}}).then(json);
const original=await context.request.get(sessions+'/'+seed.session_id+'/export').then(json);
const originalCheckpoint=path.join(out,'session_dir',seed.session_id+'.json');
const before=readFileSync(originalCheckpoint);
function fixture(title) {
  const id=randomBytes(6).toString('hex');
  const body=JSON.stringify({...original,session:{...original.session,id,scenario_input:title}});
  return {id,title,body};
}
const a=fixture('导入验收 · 甲'), b=fixture('导入验收 · 乙');
const companion=JSON.stringify({session_id:a.id,scenario:a.title,time_step:'30分钟'});
const opener=page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true});
const dialog=page.getByRole('dialog',{name:'导入已保存战局',exact:true});
const main=dialog.getByLabel('战局 JSON 文件',{exact:true});
const side=dialog.getByLabel('原会话快照 JSON',{exact:true});
const preview=dialog.getByTestId('import-preview');
const confirm=dialog.getByTestId('import-confirm');
const error=dialog.getByTestId('import-error');
const select=(file,name,text)=>file.setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(text)});
const visiblePreview=entry=>preview.getByRole('heading',{name:entry.title,exact:true});
const list=()=>context.request.get(sessions).then(json);
const releaseLocal=()=>page.evaluate(async()=>{
  window.__importOrder.releaseRead();
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
});

try{
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.evaluate(url=>{
    const arrayBuffer=File.prototype.arrayBuffer, fetch=window.fetch;
    const hold={releaseRead:null,releasePreview:null,deliverNextPreviewLate:false};
    window.__importOrder=hold;
    File.prototype.arrayBuffer=async function(){
      const bytes=await arrayBuffer.call(this);
      if(!this.name.startsWith('held-')) return bytes;
      return new Promise(resolve=>{hold.releaseRead=()=>{hold.releaseRead=null;resolve(bytes);};});
    };
    window.fetch=async function(input,options){
      if(input!==url || !hold.deliverNextPreviewLate) return fetch.call(this,input,options);
      hold.deliverNextPreviewLate=false;
      const response=await fetch.call(this,input,options);
      const body=await response.text();
      // The real validator has already responded. Return its completed body
      // only after the tester releases it, independently of later aborts.
      return new Promise(resolve=>{hold.releasePreview=()=>{
        hold.releasePreview=null;
        resolve(new Response(body,{status:response.status,headers:response.headers}));
      };});
    };
  },validation);
  await opener.press('Enter');
  await dialog.getByText('旧版导出兼容',{exact:true}).press('Enter');
  await select(main,'held-primary.json',a.body);
  await page.waitForFunction(()=>!!window.__importOrder.releaseRead);
  assert(await confirm.isDisabled() && !await preview.count());
  if(baseline) {
    assert(await side.isEnabled(),'Old secondary file field did not allow an overlapping selection');
    await select(side,'companion.json',companion);
    await error.filter({hasText:'请先选择战局 JSON 文件'}).waitFor();
    await releaseLocal();
    assert((await main.inputValue()).endsWith('held-primary.json') && await confirm.isDisabled() &&
      !await preview.count() && !calls.length,'Old selection race no longer strands the primary file');
    await page.screenshot({path:path.join(out,'stranded-primary.png')});
    assert.deepEqual((await list()).sessions.map(row=>row.session_id),[seed.session_id]);
    assert.deepEqual(readFileSync(originalCheckpoint),before);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,baseline:true,primaryStillSelected:true,lostPreview:true,requests:0,pageErrors:errors}));
  }else{
    assert(await side.isDisabled() && await main.isEnabled(),'Primary read either allowed companion selection or blocked replacement');
    await page.screenshot({path:path.join(out,'ordered-selection.png')});
    // A late native change event must not retire the active primary read.
    await select(side,'companion.json',companion);
    assert((await side.inputValue())==='' && await dialog.getByText('正在读取本机文件…',{exact:true}).isVisible());
    await releaseLocal();
    await visiblePreview(a).waitFor();
    assert(await confirm.isEnabled() && await side.isEnabled() && !await error.count());
    assert.equal(calls.length,1);
    assert.equal(calls[0].payload.snapshot_json,undefined);
    assert(calls[0].payload.document_json===a.body,'The preview did not send the selected primary file');

    await select(main,'held-replaced.json',b.body);
    await page.waitForFunction(()=>!!window.__importOrder.releaseRead);
    assert(await confirm.isDisabled() && !await preview.count());
    await select(main,'primary-again.json',a.body);
    await visiblePreview(a).waitFor();
    await releaseLocal();
    assert.equal(calls.length,2,'A superseded local read uploaded its file');
    assert(await visiblePreview(a).isVisible());

    await page.evaluate(()=>{window.__importOrder.deliverNextPreviewLate=true;});
    await select(main,'pending-preview.json',a.body);
    await page.waitForFunction(()=>!!window.__importOrder.releasePreview);
    assert(await confirm.isDisabled() && !await preview.count());
    await dialog.getByRole('button',{name:'取消',exact:true}).press('Enter');
    await dialog.waitFor({state:'hidden'});
    await opener.press('Enter');
    await dialog.waitFor();
    assert.equal(await main.inputValue(),'');
    await select(main,'selected-after-reopen.json',b.body);
    await visiblePreview(b).waitFor();
    await page.evaluate(async()=>{
      window.__importOrder.releasePreview();
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    });
    assert(await visiblePreview(b).isVisible() && !await visiblePreview(a).count() && await confirm.isEnabled(),
      'A preview from the previous dialog overwrote the newly selected file');
    assert.deepEqual((await list()).sessions.map(row=>row.session_id),[seed.session_id]);
    await confirm.press('Enter');
    await dialog.waitFor({state:'hidden'});
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    const imported=await context.request.get(sessions+'/'+b.id).then(json);
    assert.equal(imported.scenario,b.title);
    assert.equal(imported.archive_identity.dataset_hash,seed.archive_identity.dataset_hash);
    assert.notEqual(imported.archive_identity.instance,seed.archive_identity.instance);
    assert.deepEqual((await list()).sessions.map(row=>row.session_id).sort(),[b.id,seed.session_id].sort());
    assert.deepEqual(readFileSync(originalCheckpoint),before);
    assert.deepEqual(calls.map(call=>call.url),[validation,validation,validation,validation,restore]);
    assert(calls.at(-1).payload.document_json===b.body,'Confirmed upload did not match the selected file');
    assert.equal(calls.at(-1).payload.snapshot_json,undefined);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,baseline:false,companionDeferred:true,primaryCouldBeReplaced:true,
      discardedLocalRead:true,latePreviewDidNotReplaceSelection:true,nothingCommittedBeforeConfirm:true,
      exactNewFileImported:true,previews:4,commits:1,originalCheckpointUnchanged:true,pageErrors:errors}));
  }
}catch(error){
  await page.screenshot({path:path.join(out,'failed.png'),timeout:3000}).catch(()=>{});
  throw error;
}finally{await browser.close();}
