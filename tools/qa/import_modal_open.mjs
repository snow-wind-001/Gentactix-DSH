import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, scope] = process.argv.slice(2);
const {front,api,engine,out,baseline}=JSON.parse(scope);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(10000);
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
await context.addInitScript(()=>{
  const probe={reads:[],menu:null};
  window.__qaImportModal=probe;
  window.gentactix={
    onMenuAction(callback){probe.menu=callback;return ()=>{probe.menu=null;};},
    readPendingFixedImport(){return new Promise(resolve=>probe.reads.push(resolve));},
  };
});
const page=await context.newPage();
const writes=[],errors=[];
let modelReads=0;
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.url()===api+'/api/llm/config' && request.method()==='GET') modelReads++;
  if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
});
const imports=page.getByRole('dialog',{name:'导入已保存战局',exact:true});
const settings=page.getByRole('dialog',{name:'DSH · LLM配置',exact:true});
const importButton=page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true});
const model=settings.getByLabel('模型ID',{exact:true});
const cancel=imports.getByRole('button',{name:'取消',exact:true});
const check=imports.getByRole('button',{name:'核对导入结果',exact:true});
const openCount=()=>page.locator('dialog[open]').count();
const active=locator=>locator.evaluate(input=>input===document.activeElement);
const frames=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
const menuSettings=()=>page.evaluate(()=>window.__qaImportModal.menu('open-llm-settings'));
const release=(index,value)=>page.evaluate(([i,result])=>window.__qaImportModal.reads[i](result),[index,value]);
const ticket={session_id:'abea551278ab',request_id:'aba1'.repeat(8),dataset_hash:'907d'.repeat(16)};
async function openFirst(){
  await importButton.press('Enter');
  await page.waitForFunction(()=>window.__qaImportModal.reads.length===1);
}
try{
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await openFirst();
  if(baseline){
    assert.equal(await openCount(),0);
    await menuSettings();
    await model.waitFor();
    await model.focus();
    assert(await active(model));
    await release(0,ticket);
    await check.waitFor();
    await frames();
    assert.equal(await openCount(),2);
    assert(await active(check) && !await active(model));
    await page.screenshot({path:path.join(out,'old-modal-takeover.png')});
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,baseline:true,simultaneousModalCount:2,settingsLostFocus:true,browserWrites:0,pageErrors:errors}));
  }else{
    await imports.getByRole('status').filter({hasText:'正在读取上次导入记录'}).waitFor();
    assert.equal(await openCount(),1);
    assert(await imports.getByLabel('战局 JSON 文件',{exact:true}).isDisabled());
    assert(await active(cancel));
    await page.screenshot({path:path.join(out,'import-reading-owns-focus.png')});
    const initialReads=modelReads;
    await menuSettings();
    await frames();
    assert.equal(modelReads,initialReads);
    assert.equal(await settings.count(),0);
    assert(await active(cancel));
    await cancel.press('Enter');
    await imports.waitFor({state:'hidden'});
    await menuSettings();
    await model.waitFor();
    await model.fill('unsaved-modal-test-draft');
    await release(0,ticket);
    await frames();
    assert.equal(await openCount(),1);
    assert.equal(await imports.count(),0);
    assert(await active(model) && await model.inputValue()==='unsaved-modal-test-draft');
    await page.screenshot({path:path.join(out,'settings-still-owned-focus.png')});
    await settings.getByRole('button',{name:'完成',exact:true}).press('Enter');
    await importButton.press('Enter');
    await page.waitForFunction(()=>window.__qaImportModal.reads.length===2);
    await imports.getByRole('status').filter({hasText:'正在读取上次导入记录'}).waitFor();
    await release(1,ticket);
    await check.waitFor();
    await frames();
    assert(await active(check) && await imports.getByText(/上次导入的保存结果未核对/).isVisible());
    assert.equal(await openCount(),1);
    await imports.getByRole('button',{name:'另选文件',exact:true}).press('Enter');
    await cancel.press('Enter');
    await importButton.press('Enter');
    await page.waitForFunction(()=>window.__qaImportModal.reads.length===3);
    await page.keyboard.press('Escape');
    await imports.waitFor({state:'hidden'});
    await importButton.press('Enter');
    await page.waitForFunction(()=>window.__qaImportModal.reads.length===4);
    await release(2,ticket);
    await frames();
    await imports.getByRole('status').filter({hasText:'正在读取上次导入记录'}).waitFor();
    assert.equal(await check.count(),0,'An old open changed the state of a newer dialog');
    await release(3,null);
    const file=imports.getByLabel('战局 JSON 文件',{exact:true});
    await file.and(page.locator('input:enabled')).waitFor();
    await frames();
    assert(await active(file) && await file.inputValue()==='');
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,baseline:false,openedImmediately:true,settingsShortcutIgnoredWhileImportOpen:true,
      cancelledReadDidNotReopen:true,settingsDraftAndFocusPreserved:true,reopenedTicketAccessible:true,
      escapedReadIgnoredAfterReopen:true,newFileFocusWhenNoTicket:true,
      browserWrites:0,pageErrors:errors}));
  }
}catch(error){
  await page.screenshot({path:path.join(out,'modal-failed.png'),timeout:3000}).catch(()=>{});
  throw error;
}finally{await browser.close();}
