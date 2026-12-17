// Import one genuine desktop backup into an empty isolated backend.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [modulePath,raw]=process.argv.slice(2);
const {engine,phase,front,api,source,id,version,entry,datasetHash}=JSON.parse(raw);
assert([front,api].every(marker=>/^http:\/\/127\.0\.0\.1:\d+$/.test(marker)));
assert(/^[a-f0-9]{12}$/.test(id) && /^[a-f0-9]{64}$/.test(datasetHash) && entry===67);
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(22000);
const origins=new Set([front,api]);
await context.route(url=>!origins.has(url.origin),route=>route.abort());
const page=await context.newPage();
const endpoint=api+'/api/sessions', uploads=[], errors=[];
page.on('pageerror',error=>errors.push(error.name));
page.on('request',req=>{
  if(req.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(req.method())) uploads.push(req.url());
});
const layout=page.getByRole('navigation',{name:'工作台菜单'});
const top=page.getByTestId('top-controls');
const importLabel={name:'导入战局',exact:true};
const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
const confirm=dialog.getByTestId('import-confirm');
const input=dialog.getByLabel('战局 JSON 文件',{exact:true});
const cancel=dialog.getByRole('button',{name:'取消',exact:true});
const terminal=page.getByRole('button',{name:'固定史料已读完',exact:true});
const post=url=>page.waitForResponse(r=>r.url()===url && r.request().method()==='POST',{timeout:55000});
const get=async url=>{
  const response=await page.request.get(url,{timeout:20000});
  assert(response.ok(),url+' returned HTTP '+response.status());
  return response.json();
};
const openImport=async workspace=>{
  const invoke=workspace?layout.getByRole('button',importLabel):page.getByRole('button',importLabel);
  if(workspace && !await invoke.isVisible())await top.press('Enter');
  await invoke.press('Enter');
  await input.and(page.locator(':enabled')).waitFor();
  assert.equal(await input.inputValue(),'');
};
const selectFile=async()=>{
  const [preview]=await Promise.all([post(endpoint+'/import/preview'),input.setInputFiles(source)]);
  assert(preview.ok(),'Preview failed: HTTP '+preview.status());
  const detail=dialog.getByTestId('import-replay-details');
  await detail.getByText(/第 67 条 \/ 共 67 条/).waitFor();
  const versionLabel=detail.getByText('固定史料版本',{exact:true});
  assert.equal(await versionLabel.count(),1);
  const versionValue=versionLabel.locator('xpath=following-sibling::dd[1]');
  assert.equal(await versionValue.innerText(),version);
};
const savedEntry=async()=>{
  await page.locator('.workspace-clock').getByText('史料事件 67',{exact:true}).waitFor();
  await terminal.waitFor();
  assert(await terminal.isDisabled());
  const data=await get(endpoint+'/'+id);
  assert(data.settings.history_source_only && !data.afsim && data.turn_count===66);
  assert.equal(data.archive_progress.version,version);
  assert.equal(data.archive_identity.dataset_hash,datasetHash);
  assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),id);
  return data.archive_identity.instance;
};

try{
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  const health=await get(api+'/api/health');
  assert(!health.runtime.enabled && !health.harness_started);
  let instance;
  if(phase==='receive'){
    assert.equal(health.session_count,0);
    await openImport(false);
    await selectFile();
    await cancel.press('Enter');
    await dialog.waitFor({state:'hidden'});
    assert.equal((await get(endpoint)).sessions.length,0);
    await openImport(false);
    await selectFile();
    const [accepted]=await Promise.all([post(endpoint+'/import'),confirm.press('Enter')]);
    assert(accepted.ok(),'Import failed: HTTP '+accepted.status());
    instance=await savedEntry();
    assert.deepEqual(uploads,[endpoint+'/import/preview',endpoint+'/import/preview',endpoint+'/import']);
  }else{
    assert.equal(phase,'cold');
    // On cold startup the checkpoint list can still be loading. Wait for
    // the actual saved row, then check the library count after opening it.
    await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
    await page.locator('[data-session-id="'+id+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
    instance=await savedEntry();
    await openImport(true);
    await selectFile();
    await dialog.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
    assert(await confirm.isDisabled());
    await cancel.press('Enter');
    await dialog.waitFor({state:'hidden'});
    assert.deepEqual(uploads,[endpoint+'/import/preview']);
    assert.equal(await savedEntry(),instance);
  }
  assert.equal((await get(endpoint)).sessions.length,1);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({entry,version,instance,completed:true,previewRequests:uploads.filter(url=>url.endsWith('/preview')).length,
    commits:uploads.filter(url=>url===endpoint+'/import').length,
    cancelledPreviewPreservedEmptyLibrary:phase==='receive',duplicateRejected:phase==='cold',pageErrors:errors}));
}finally{
  await browser.close();
}
