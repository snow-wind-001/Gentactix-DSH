import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {promises as fs} from 'node:fs';

const [module, raw]=process.argv.slice(2);
const {engine,case:testCase,front,api,baseline,sid,backup,target,filler,old,oldId}=JSON.parse(raw);
assert([api,front].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) && api!==front);
const browser=await createRequire(import.meta.url)(module)[engine].launch();
const page=await browser.newPage({viewport:{width:390,height:844}});
page.setDefaultTimeout(12000);
await page.route(url=>![api,front].includes(url.origin),route=>route.abort());
const endpoint=api+'/api/sessions/import';
const openPath=api+'/api/sessions/'+sid;
const imports=[], checks=[], opens=[], pageErrors=[];
page.on('pageerror',error=>pageErrors.push(error.message));
page.on('request',req=>{
  if (req.url()===endpoint && req.method()==='POST') imports.push(req.postDataJSON().import_request_id);
  if (req.method()==='GET' && req.url().startsWith(endpoint+'/receipts/')) checks.push(req.url());
  const url=new URL(req.url());
  // The workspace can also perform a read-only snapshot refresh on mounting.
  // Count only the identity-bound opening initiated by the import dialog.
  if (req.method()==='GET' && url.pathname===new URL(openPath).pathname &&
      url.searchParams.has('expected_archive_instance')) opens.push(req.url());
});
const openImport=()=>page.getByRole('button',{name:'导入战局',exact:true}).press('Enter');
const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
const confirm=dialog.getByTestId('import-confirm');
const check=dialog.getByTestId('import-check-receipt');
const alert=dialog.getByTestId('import-error');
const preview=dialog.getByRole('region',{name:'导入预览'});
const submit=async()=> (await Promise.all([
  page.waitForResponse(r=>r.url()===endpoint && r.request().method()==='POST'),
  confirm.and(dialog.locator('button:enabled')).press('Enter'),
]))[0];

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await openImport();
  await dialog.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(backup);
  await preview.getByText(/第 2 条 \/ 共/).waitFor();
  let reply,confirmed;
  if (testCase==='rejected') {
    const failure=await submit();
    assert.equal(failure.status(),507);
    reply=await failure.json();
    assert.equal(reply.detail.session_id,sid);
    assert.equal(reply.detail.code,'import_storage_full');
    if (!baseline) assert.equal(reply.detail.import_request_id,imports[0]);
    await alert.filter({hasText:'本次未导入'}).waitFor();
    assert.equal(await check.count(),0);
    await assert.rejects(fs.stat(target),{code:'ENOENT'});
    await fs.unlink(filler);
  } else reply=old;

  await page.route(endpoint,async route=>{
    const response=await route.fetch();
    assert.equal(response.status(),200);
    confirmed=await response.json();
    assert.equal(confirmed.session_id,sid);
    if (testCase==='legacy') await route.fulfill({response});
    else await route.fulfill({response,status:testCase==='rejected'?507:200,json:reply});
  },{times:1});
  assert.equal((await submit()).status(),testCase==='rejected'?507:200);
  const sent=imports.at(-1);
  assert.notEqual(sent,testCase==='rejected'?imports[0]:oldId);
  if (testCase==='legacy') assert.equal(confirmed.import_request_id,undefined);
  else if (!baseline) assert.equal(confirmed.import_request_id,sent);
  if (testCase==='success') assert.notEqual(confirmed.archive_identity.instance,reply.archive_identity.instance);
  const committed=await fs.readFile(target);
  let data;
  if (baseline) {
    if (testCase==='rejected') {
      await alert.filter({hasText:'本次未导入'}).waitFor();
      assert(await confirm.isEnabled());
      assert.equal(opens.length,0);
    } else {
      await alert.filter({hasText:'此存档已替换或不属于本次导入'}).waitFor();
      assert.equal(opens.length,1);
      assert.equal(new URL(opens[0]).searchParams.get('expected_archive_instance'),reply.archive_identity.instance);
    }
    assert.equal(await check.count(),0);
    data={staleResponseLostRecovery:true};
  } else {
    await alert.filter({hasText:'未收到本次导入的确认'}).waitFor();
    await check.waitFor();
    assert(await confirm.isDisabled());
    assert.equal(opens.length,0);
    await page.reload();
    await openImport();
    await alert.filter({hasText:'上次导入的保存结果未核对'}).waitFor();
    if (testCase==='success') {
      // Older status responses bind the outer receipt, not its inner object.
      // Keep the genuine storage lookup and return that older response shape.
      await page.route(endpoint+'/receipts/'+sid+'/'+sent,async route=>{
        const actual=await route.fetch();
        assert(actual.ok());
        const binding=await actual.json();
        assert.equal(binding.request_id,sent);
        assert.equal(binding.receipt.import_request_id,sent);
        delete binding.receipt.import_request_id;
        await route.fulfill({response:actual,json:binding});
      },{times:1});
    }
    await check.press('Enter');
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    assert.equal(checks.length,1);
    assert(checks[0].endsWith('/receipts/'+sid+'/'+sent));
    assert.equal(opens.length,1);
    assert.equal(new URL(opens[0]).searchParams.get('expected_archive_instance'),confirmed.archive_identity.instance);
    assert.equal(await dialog.isVisible(),false);
    data={unboundReplyKeepsRecovery:true,readOnlyRecoveryAfterReload:true,openedCorrectRegistration:true,
      ...(testCase==='success'||testCase==='legacy'?{legacyReadOnlyEnvelopeAccepted:true}:{})};
  }
  assert.deepEqual(await fs.readFile(target),committed);
  assert.equal(imports.length,testCase==='rejected'?2:1);
  assert.deepEqual(pageErrors,[]);
  console.log(JSON.stringify({...data, UICommits:imports.length, recoveryReads:checks.length, verifiedCheckpoint:true,pageErrors}));
} finally { await browser.close(); }
