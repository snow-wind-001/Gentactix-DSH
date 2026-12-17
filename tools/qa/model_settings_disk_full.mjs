import assert from 'node:assert/strict';
import {promises as fs} from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';

const [module, raw] = process.argv.slice(2);
const {front, api, engine, phase, key, vault, filler} = JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) && front!==api);
const browser = await createRequire(import.meta.url)(module)[engine].launch();
const context = await browser.newContext({viewport:{width:390,height:844}});
const endpoint=api+'/api/llm/config';
await context.route(url=>![front,api].includes(url.origin), route=>route.abort());
const page=await context.newPage();
page.setDefaultTimeout(10000);
const writes=[], connections=[], errors=[];
page.on('pageerror', error=>errors.push(error.message));
page.on('request', req=>{
  if (req.url()===endpoint && req.method()==='PUT') writes.push(req.method());
  if (req.url()===api+'/api/llm/test') connections.push(req.method());
});
const panel=page.getByRole('dialog',{name:'DSH · LLM配置'});
const button=name=>panel.getByRole('button',{name,exact:true});
const alert=panel.getByRole('alert');
const timeout=panel.getByLabel('超时（秒）',{exact:true});
const keyField=panel.locator('#llm-key');
const save=button('保存配置');
const test=button('测试当前连接');
const draftKey='qa-model-settings-placeholder';
const read=async()=>{
  const response=await page.request.get(endpoint);
  assert(response.ok());
  const value=await response.json();
  assert(!('api_key' in value));
  return value;
};
async function submit(status){
  await save.and(panel.locator('button:enabled')).waitFor();
  const [response]=await Promise.all([
    page.waitForResponse(r=> r.url()===endpoint && r.request().method()==='PUT'),
    save.press('Enter'),
  ]);
  assert.equal(response.status(),status);
  return response.json();
}

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('button',{name:'模型配置',exact:true}).press('Enter');
  await panel.locator('#llm-timeout:enabled').waitFor();
  const before=await read();
  const existing=phase==='existing';
  const target=existing?72:71;
  const priorVault=existing?await fs.readFile(vault):null;
  const priorKey=existing?await fs.readFile(key):null;
  assert.equal(before.api_key_configured,existing);
  await timeout.fill(String(target));
  if (!existing) await keyField.fill(draftKey);

  const refused=await submit(503);
  assert.equal(refused.detail.code,'llm_config_write_rejected');
  await alert.filter({hasText:'原配置未改动'}).waitFor();
  if (phase!=='baseline') assert.match(refused.detail.message,/磁盘空间或配额不足/);
  assert.deepEqual(await read(),before);
  assert.equal(await timeout.inputValue(),String(target));
  assert.equal(await keyField.inputValue(),existing?'':draftKey);
  assert.equal(await button('读取当前配置并核对保存结果').count(),0);
  assert(await test.isDisabled());
  const leftovers=(await fs.readdir(path.dirname(filler))).filter(name=>name.endsWith('.tmp'));
  assert.deepEqual(leftovers,[]);
  if (existing) {
    assert.deepEqual(await fs.readFile(vault),priorVault);
    assert.deepEqual(await fs.readFile(key),priorKey);
  } else {
    await assert.rejects(fs.stat(vault),{code:'ENOENT'});
    if (phase==='baseline' || phase==='legacy') assert.equal((await fs.stat(key)).size,0);
    else await assert.rejects(fs.stat(key),{code:'ENOENT'});
  }

  await fs.unlink(filler);
  let result;
  if (phase==='baseline') {
    const stillRefused=await submit(503);
    assert.equal(stillRefused.detail.code,'llm_config_write_rejected');
    assert.equal((await fs.stat(key)).size,0);
    assert.deepEqual(await read(),before);
    result={createdEmptyKey:true,manualRetryStillRejectedAfterSpaceRecovered:true};
  } else {
    const stored=await submit(200);
    await panel.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
    assert.equal(stored.timeout_seconds,target);
    assert.notEqual(stored.configuration_revision,before.configuration_revision);
    assert(stored.api_key_configured);
    assert(!('api_key' in stored));
    assert.equal(await keyField.inputValue(),'');
    assert(await test.isEnabled());
    const encrypted=await fs.readFile(vault);
    assert(encrypted.subarray(0,23).toString().startsWith('GENTACTIX-LLM-VAULT-v1'));
    assert(!encrypted.includes(draftKey));
    if (existing) assert.deepEqual(await fs.readFile(key),priorKey);
    result={retryFromOriginalDraft:true,savedTimeout:target,activeConfigUnchangedOnFailure:true,
      ...(existing ? {oldVaultBytesUnchangedOnFailure:true} : phase==='legacy' ? {legacyEmptyKeyRecovered:true}
        : {noEmptyKeyAfterFailure:true})};
  }
  assert.equal(writes.length,2);
  assert.deepEqual(connections,[]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({...result,writes:2,connectionRequests:0,pageErrors:errors}));
} finally { await browser.close(); }
