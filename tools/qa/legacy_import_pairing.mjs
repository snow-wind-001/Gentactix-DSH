import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, engine, out, document, companion, wrong, localCheckpoint, futureBackup} = JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(9000);
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
const page=await context.newPage();
const requests=[], pageErrors=[];
page.on('pageerror',error=>pageErrors.push(error.message));
page.on('request',request=>{
  if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) requests.push(request.url());
});
const sessions=api+'/api/sessions', importer=sessions+'/import', validation=importer+'/preview';
const dialog=page.getByRole('dialog',{name:'导入已保存战局',exact:true});
const main=dialog.getByLabel('战局 JSON 文件',{exact:true});
const side=dialog.getByLabel('原会话快照 JSON',{exact:true});
const confirm=dialog.getByTestId('import-confirm');
const preview=dialog.getByTestId('import-preview');
const error=dialog.getByTestId('import-error');
const localNotice='这是本机检查点，不能作为备份直接导入。';
const futureNotice='当前版本不支持此备份格式。';
const select=(file,name,data)=>file.setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
const list=async()=>{
  const response=await context.request.get(sessions);
  assert(response.ok());
  return (await response.json()).sessions;
};
try{
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true}).press('Enter');
  const selectBlocked=async(file,name,data,text,code)=>{
    const [response]=await Promise.all([
      page.waitForResponse(candidate=>candidate.url()===validation && candidate.request().method()==='POST'),
      select(file,name,data),
    ]);
    assert.equal(response.status(),422);
    assert.equal((await response.json()).detail.code,code);
    await error.filter({hasText:text}).waitFor();
    assert(!(await error.innerText()).includes('ApiError:'));
    assert(!await preview.count() && await confirm.isDisabled() && !(await list()).length);
  };
  const localCode='import_local_checkpoint_not_portable', futureCode='import_format_unsupported';
  await selectBlocked(main,'local-checkpoint.json',localCheckpoint,localNotice,localCode);
  assert.match(await error.innerText(), /导出紧凑史料存档.*导出战局/);
  await page.screenshot({path:path.join(out,'local-checkpoint-rejected.png')});
  await dialog.getByText('旧版导出兼容',{exact:true}).press('Enter');
  await selectBlocked(side,'matching-record.json',companion,localNotice,localCode);
  await selectBlocked(main,'future-version.json',futureBackup,futureNotice,futureCode);
  await selectBlocked(side,'matching-record.json',companion,futureNotice,futureCode);
  await page.screenshot({path:path.join(out,'unsupported-version-rejected.png')});

  await select(main,'legacy-export.json',document);
  await error.filter({hasText:'旧版导出还需要原会话快照'}).waitFor();
  await select(side,'different-record.json',wrong);
  await error.filter({hasText:'档案内容不匹配'}).waitFor();
  assert(!await preview.count() && await confirm.isDisabled() && !(await list()).length);
  await page.screenshot({path:path.join(out,'wrong-companion-rejected.png')});

  const {war_state,turn_count,...metadata}=companion;
  await select(side,'metadata-only.json',metadata);
  const warning=preview.getByText(/无法核对.*原会话快照/);
  await warning.waitFor();
  assert(await confirm.isEnabled(),'Metadata-only legacy compatibility unexpectedly changed');
  await select(side,'matching-record.json',companion);
  await preview.getByRole('heading',{name:companion.scenario,exact:true}).waitFor();
  assert(await confirm.isEnabled() && !await warning.count() && !(await list()).length);
  assert.deepEqual(requests,Array(8).fill(validation));
  await confirm.press('Enter');
  await dialog.waitFor({state:'hidden'});
  await page.locator('.workspace-clock').getByText('T+1',{exact:true}).waitFor();
  const restored=await context.request.get(sessions+'/'+companion.session_id);
  assert(restored.ok());
  const snapshot=await restored.json();
  assert.equal(snapshot.scenario,companion.scenario);
  assert.equal(snapshot.turn_count,companion.turn_count);
  assert.deepEqual(snapshot.war_state,document.war_state);
  assert.deepEqual((await list()).map(row=>row.session_id),[companion.session_id]);
  assert.deepEqual(requests,[...Array(8).fill(validation),importer]);
  assert.deepEqual(pageErrors,[]);
  console.log(JSON.stringify({engine,mismatchedPreviewBlocked:true,metadataOnlyWarningVisible:true,
    localCheckpointRejectedWithCompanion:true,unknownVersionRejectedWithCompanion:true,
    matchingPreviewUnblocked:true,nothingWrittenBeforeConfirm:true,actualImports:1,restoredTurn:1,pageErrors}));
}catch(error){
  await page.screenshot({path:path.join(out,'failed.png'),timeout:3000}).catch(()=>{});
  throw error;
}finally{await browser.close();}
