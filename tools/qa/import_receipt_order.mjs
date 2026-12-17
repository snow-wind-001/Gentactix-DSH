import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [dependency,raw]=process.argv.slice(2);
const {front,api,engine,channel,archive,sid,old,baseline}=JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(dependency)[engine].launch();
const base=api+'/api/sessions/import';
const key='gentactix-fixed-import:'+api;
const marker='9a'.repeat(16);
const fallbackKey='gentactix-archive-import-fallback:'+api+':'+marker;
const copies=(page)=>page.evaluate(({key,fallbackKey})=>({
  tab:JSON.parse(sessionStorage.getItem(key)),fallback:JSON.parse(localStorage.getItem(fallbackKey)),
  native:JSON.parse(sessionStorage.getItem('qa-native-import-marker')),
}),{key,fallbackKey});
const name=value=>({name:value,exact:true});
const writes=[],lookups=[],errors=[];

try{
  const context=await browser.newContext({viewport:{width:1000,height:844}});
  context.setDefaultTimeout(18000);
  await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
  await context.addInitScript(({channel,key,old})=>{
    const hold=()=>sessionStorage.getItem('qa-allow-import-persistence')!=='1';
    if(channel.startsWith('native')){
      const nativeKey='qa-native-import-marker';
      if(hold())sessionStorage.setItem(nativeKey,JSON.stringify(old));
      window.gentactix={
        readPendingFixedImport:async()=>JSON.parse(sessionStorage.getItem(nativeKey)),
        writePendingFixedImport:async ticket=>{
          if(hold()||channel==='native-retained')return false;
          sessionStorage.setItem(nativeKey,JSON.stringify(ticket));return true;
        },
        clearPendingFixedImport:async(id,token)=>{
          if(hold()||channel==='native-retained')return false;
          const value=JSON.parse(sessionStorage.getItem(nativeKey));
          if(value?.session_id!==id||value.request_id!==token)return false;
          sessionStorage.removeItem(nativeKey);return true;
        },
      };
    }else if(channel==='fallback'){
      const replace=history.replaceState;
      history.replaceState=function(state,title,url){
        if(hold()&&location.hash.includes('gentactix-import=')&&!String(url).includes('gentactix-import='))
          throw new DOMException('QA retained the older import reference','SecurityError');
        return replace.call(this,state,title,url);
      };
    }else{
      const write=Storage.prototype.setItem, remove=Storage.prototype.removeItem;
      Storage.prototype.setItem=function(name,value){
        if(this===sessionStorage&&hold()&&name===key&&this.getItem(key))
          throw new DOMException('QA temporarily prevented replacing the tab receipt','QuotaExceededError');
        return write.call(this,name,value);
      };
      Storage.prototype.removeItem=function(name){
        if(this===sessionStorage&&hold()&&name===key)throw new DOMException('QA kept the old tab receipt','SecurityError');
        return remove.call(this,name);
      };
    }
  },{channel,old,key});
  const page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if(request.url()===base&&request.method()==='POST')writes.push(request.postDataJSON().import_request_id);
    if(request.url().startsWith(base+'/receipts/')&&request.method()==='GET')lookups.push(request.url());
  });
  await page.goto(front+'/?backend='+encodeURIComponent(api)+'#classroom');
  await page.evaluate(({channel,key,fallbackKey,marker,old})=>{
    if(channel==='tab')sessionStorage.setItem(key,JSON.stringify(old));
    if(channel==='fallback'){
      localStorage.setItem(fallbackKey,JSON.stringify(old));
      history.replaceState(null,'',location.pathname+location.search+'#classroom&gentactix-import='+marker);
    }
  },{channel,key,fallbackKey,marker,old});

  const dialog=page.getByRole('dialog',name('导入已保存战局'));
  const file=dialog.getByLabel('战局 JSON 文件',{exact:true});
  const open=()=>page.getByRole('navigation',name('应用菜单')).getByRole('button',name('导入战局')).press('Enter');
  const check=dialog.getByTestId('import-check-receipt');
  const chosen=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const next=page.getByRole('button',name('推进下一史料事件')).and(page.locator(':enabled'));
  async function goHome(){
    await next.waitFor();
    const action=page.getByRole('navigation',name('工作台菜单')).getByRole('button',name('想定管理'));
    if(!await action.isVisible())await page.getByTestId('top-controls').press('Enter');
    await action.press('Enter');
  }

  await open();
  await check.waitFor();
  await dialog.getByRole('button',name('另选文件')).press('Enter');
  await file.setInputFiles(archive);
  await dialog.getByTestId('import-preview').getByText(sid,{exact:false}).waitFor();
  await page.route(base,async route=>{
    const reply=await route.fetch({timeout:18000});
    if(!reply.ok())return route.fulfill({response:reply});
    await route.fulfill({status:502,headers:{'access-control-allow-origin':front},json:{detail:'QA held the successful import receipt'}});
  },{times:1});
  await dialog.getByTestId('import-confirm').press('Enter');
  await dialog.getByRole('alert').filter({hasText:'未收到本次导入的确认'}).waitFor();
  assert.equal(writes.length,1);
  const oldStore=channel==='native-retained'?'native':channel;
  assert.equal((await copies(page))[oldStore].session_id,old.session_id);
  if(!baseline && old.revision){
    const stamp=await page.evaluate(({channel,key,api})=>{
      if(channel!=='tab')return JSON.parse(sessionStorage.getItem(key)).revision;
      const token=location.hash.match(/gentactix-import=([a-f0-9]{32})/)?.[1];
      return JSON.parse(localStorage.getItem('gentactix-archive-import-fallback:'+api+':'+token)).revision;
    },{channel,key,api});
    assert.equal(stamp.sequence,old.revision.sequence+1);
  }
  const current=await page.request.get(api+'/api/sessions/'+sid);
  assert(current.ok()&&(await current.json()).turn_count===1);
  await page.evaluate(()=>sessionStorage.setItem('qa-allow-import-persistence','1'));
  await page.reload({waitUntil:'domcontentloaded'});
  await open();
  const followup=page.waitForResponse(response=>response.url().startsWith(base+'/receipts/')&&response.status()===200);
  const settledPoll=channel==='native-retained'?page.waitForEvent('requestfinished',
    request=>request.url()===api+'/api/sessions/'+sid+'/progress'):null;
  await check.press('Enter');
  const reply=await (await followup).json();
  const expected=baseline&&channel!=='tab'?old.session_id:sid;
  assert.equal(reply.receipt.session_id,expected);
  await entry(expected===sid?2:1).waitFor();
  assert.equal(await chosen(),expected);
  assert.equal(writes.length,1);
  assert.deepEqual(errors,[]);
  if(baseline){
    if(channel==='tab'){
      await page.waitForFunction(key=>JSON.parse(sessionStorage.getItem(key))?.request_id!==undefined && !location.hash.includes('gentactix-import='),key);
      await goHome(); await open(); await check.waitFor();
      assert.equal((await copies(page)).tab.session_id,old.session_id);
    }
    console.log(JSON.stringify({engine,channel,wrongOldArchiveOpened:expected===old.session_id,
      obsoleteReceiptReappeared:channel==='tab',uploadsAfterReload:0}));
  }else{
    await page.waitForFunction(({key,fallbackKey,channel,api})=>sessionStorage.getItem(key)===null &&
      (channel==='native-retained'?sessionStorage.getItem('qa-native-import-marker')!==null:
        sessionStorage.getItem('qa-native-import-marker')===null) && localStorage.getItem(fallbackKey)===null &&
      sessionStorage.getItem('gentactix-import-settled:'+api)!==null && location.hash==='#classroom',{key,fallbackKey,channel,api});
    if(settledPoll){
      await settledPoll;
      await next.waitFor();
      // Reboot the renderer while the inaccessible native copy still exists.
      // Only the durable ordering marker can rule it out now.
      await page.reload({waitUntil:'domcontentloaded'});
      await entry(2).waitFor();
      assert.equal((await copies(page)).native.session_id,old.session_id);
    }
    await goHome(); await open(); await file.and(page.locator('input:enabled')).waitFor();
    assert.equal(await check.count(),0);
    assert.deepEqual(lookups,[base+'/receipts/'+sid+'/'+writes[0]]);
    console.log(JSON.stringify({engine,channel,latestOpened:true,entry:2,oldReceiptNotReoffered:true,
      uploadsBeforeReload:1,uploadsAfterReload:0,clockCorrectionChecked:!!old.revision,
      survivedDeniedCleanup:channel==='native-retained',pageErrors:errors}));
  }
  await context.close();
}finally{await browser.close();}
