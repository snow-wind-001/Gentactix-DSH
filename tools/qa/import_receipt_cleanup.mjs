import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [modulePath, raw]=process.argv.slice(2);
const {engine,front,api,sid,archive,ticket,baseline}=JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const importPath=api+'/api/sessions/import';
const statusUrl=importPath+'/receipts/'+ticket.session_id+'/'+ticket.request_id;
const oldError='暂未找到本次导入的存档';
const exact=name=>({name,exact:true});

async function setup() {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  context.setDefaultTimeout(15000);
  await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
  await context.addInitScript(pending=>{
    const probe={pending,release:null};
    window.qaImportCleanup=probe;
    window.gentactix={
      readPendingFixedImport: async () => probe.pending,
      clearPendingFixedImport(id,request){
        if(probe.pending?.session_id!==id || probe.pending.request_id!==request) return Promise.resolve(false);
        return new Promise(resolve=>{
          probe.release=()=>{probe.pending=null;resolve(true);probe.release=null;};
        });
      },
    };
  },ticket);
  const page=await context.newPage();
  const reads=[],posts=[],errors=[];
  page.on('request',request=>{
    if(request.url()===importPath && request.method()==='POST') posts.push(request.url());
    if(request.url()===statusUrl && request.method()==='GET') reads.push(request.url());
  });
  page.on('pageerror',error=>errors.push(error.message));
  const dialog=page.getByRole('dialog',exact('导入已保存战局'));
  const file=dialog.getByLabel('战局 JSON 文件',{exact:true});
  const check=dialog.getByTestId('import-check-receipt');
  const error=dialog.getByTestId('import-error');
  const confirm=dialog.getByTestId('import-confirm');
  const open=()=>page.getByRole('navigation',exact('应用菜单')).getByRole('button',exact('导入战局')).press('Enter');
  const frames=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  const active=locator=>locator.evaluate(element=>element===document.activeElement);
  async function pickFile() {
    await file.setInputFiles(archive);
    await dialog.getByTestId('import-preview').getByText(sid,{exact:false}).waitFor();
    assert(await confirm.isEnabled());
    await confirm.focus();
    assert(await active(confirm));
  }
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await open();
  const status=page.waitForResponse(response=>response.url()===statusUrl && response.request().method()==='GET');
  await check.press('Enter');
  assert.equal((await (await status).json()).state,'missing');
  await page.waitForFunction(()=>Boolean(window.qaImportCleanup.release));
  return {context,page,dialog,file,check,error,confirm,open,reads,posts,errors,frames,active,pickFile};
}

try {
  {
    const {context,page,file,error,confirm,reads,posts,errors,frames,active,pickFile}=await setup();
    if(!baseline) await error.filter({hasText:oldError}).waitFor();
    await pickFile();
    await page.evaluate(()=>window.qaImportCleanup.release());
    if(baseline){
      await error.filter({hasText:oldError}).waitFor();
      await frames();
      assert(await active(file) && !await active(confirm));
    }else{
      await frames();
      assert.equal(await error.count(),0);
      assert(await active(confirm));
    }
    assert.equal(reads.length,1);
    assert.deepEqual(posts,[]);
    assert.deepEqual(errors,[]);
    await context.close();
  }

  const {context,page,dialog,file,check,error,confirm,open,reads,posts,errors,frames,pickFile}=await setup();
  await page.keyboard.press('Escape');
  await dialog.waitFor({state:'hidden'});
  await open();
  if(baseline){
    await check.waitFor();
    assert(await file.isDisabled());
    await page.evaluate(()=>window.qaImportCleanup.release());
    assert.deepEqual(posts,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,oldErrorAppearedInNewPreview:true,oldCleanupStoleFocus:true,oldReceiptReappeared:true}));
  }else{
    await file.and(page.locator('input:enabled')).waitFor();
    assert.equal(await check.count(),0);
    await pickFile();
    await page.evaluate(()=>window.qaImportCleanup.release());
    await frames();
    assert.equal(await error.count(),0);
    assert.equal(await check.count(),0);
    assert.deepEqual(posts,[]);
    const imported=page.waitForResponse(response=>response.url()===importPath && response.request().method()==='POST');
    await confirm.press('Enter');
    const result=await imported;
    assert(result.ok());
    assert.equal((await result.json()).session_id,sid);
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),sid);
    assert.equal(reads.length,1);
    assert.equal(posts.length,1);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,missingReadCompleted:true,previewRetainedFocus:true,reopenIgnoredSettledTicket:true,
      postsBeforeConfirmation:0,postsAfterConfirmation:1,openedEntry:2,pageErrors:errors}));
  }
  await context.close();
}finally{await browser.close();}
