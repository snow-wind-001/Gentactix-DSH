import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [module, raw] = process.argv.slice(2);
const {front, api, engine, baseline, out} = JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) && front!==api);
assert(['chromium','firefox','webkit'].includes(engine));
const pw = createRequire(import.meta.url)(module);
const browser = await pw[engine].launch();
const context = await browser.newContext({viewport:{width:390,height:844}});
const target = api+'/api/llm/config';
await context.route(url=>![front,api].includes(url.origin), route=>route.abort());
const page = await context.newPage();
page.setDefaultTimeout(9000);
const writes=[], provider=[], pageErrors=[];
let reads=0;
page.on('pageerror', error=>pageErrors.push(error.message));
page.on('request', req=>{
  if (req.url()===target && req.method()==='GET') reads++;
  if (req.url()===target && req.method()==='PUT') writes.push(req.method());
  if (req.url()===api+'/api/llm/test') provider.push(req.method());
});
const dialog=page.getByRole('dialog',{name:'DSH · LLM配置'});
const timeout=dialog.getByLabel('超时（秒）',{exact:true});
const save=dialog.getByRole('button',{name:'保存配置',exact:true});
const test=dialog.getByRole('button',{name:'测试当前连接',exact:true});
const recheck=dialog.getByRole('button',{name:'读取当前配置并核对保存结果',exact:true});
const alert=dialog.getByRole('alert');
const status=text=>dialog.getByRole('status').filter({hasText:text});
const config=async()=>{
  const r=await page.request.get(target);
  assert(r.ok());
  const value=await r.json();
  assert(!('api_key' in value));
  return value;
};
const intercept=fn=>page.route(target,fn,{times:1});
const independentlySaved=[];
try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('button',{name:'模型配置',exact:true}).click();
  await dialog.locator('#llm-timeout:enabled').waitFor();
  const before=await config();
  await timeout.fill('71');
  await intercept(async route=>{
    assert.equal(route.request().method(),'PUT');
    const actual=await route.fetch({maxRetries:0});
    independentlySaved.push(actual.status());
    assert(actual.ok());
    await route.abort();
  });
  await save.click();
  await alert.waitFor();
  const saved=await config();
  assert.equal(saved.timeout_seconds,71);
  assert.notEqual(saved.configuration_revision,before.configuration_revision);
  if (baseline) {
    assert(await save.isEnabled());
    assert.equal(await recheck.count(),0);
    assert.deepEqual(writes,['PUT']);
    assert.deepEqual(provider,[]);
    assert.deepEqual(pageErrors,[]);
    console.log(JSON.stringify({timeout:71,backendCommitted:true,recheckOffered:false,saveEnabled:true,
      independentWriteStatuses:independentlySaved, browserWrites:writes.length, providerRequests:0, pageErrors}));
  } else {
    assert((await alert.textContent()).includes('未确认保存结果'));
    assert(await save.isDisabled() && await test.isDisabled());
    assert.equal(await timeout.inputValue(),'71');
    await intercept(async route=>{assert.equal(route.request().method(),'GET'); await route.abort();});
    await recheck.click();
    await alert.filter({hasText:'无法读取模型配置'}).waitFor();
    assert(await save.isDisabled() && await recheck.isEnabled());
    assert.equal(await timeout.inputValue(),'71');
    const afterFailedRead=reads;
    await recheck.press('Enter');
    await status('已读取当前生效配置').waitFor();
    assert.equal(reads,afterFailedRead+1);
    assert.equal(writes.length,1);
    assert.equal(await timeout.inputValue(),'71');
    assert(await test.isEnabled());

    await timeout.fill('72');
    await intercept(async route=>{assert.equal(route.request().method(),'PUT'); await route.abort();});
    await save.click();
    await alert.filter({hasText:'未确认保存结果'}).waitFor();
    assert(await save.isDisabled());
    assert.equal((await config()).configuration_revision,saved.configuration_revision);
    await recheck.click();
    await status('保留本窗口的修改').waitFor();
    assert.equal(await timeout.inputValue(),'72');
    assert(await save.isEnabled() && await test.isDisabled());
    assert.equal(writes.length,2);
    await save.click();
    await status('配置已加密保存').waitFor();
    assert.equal((await config()).timeout_seconds,72);

    await timeout.fill('73');
    await dialog.locator('#llm-key').fill('fixture-not-a-real-credential');
    await intercept(async route=>{
      assert.equal(route.request().method(),'PUT');
      const actual=await route.fetch({maxRetries:0});
      independentlySaved.push(actual.status());
      await route.fulfill({response:actual,body:'{}'});
    });
    await save.click();
    await alert.filter({hasText:'未确认保存结果'}).waitFor();
    assert(await save.isDisabled());
    await recheck.click();
    await status('无法通过读取确认新密钥').waitFor();
    assert.equal(await timeout.inputValue(),'73');
    assert(await test.isDisabled());
    await dialog.getByRole('button',{name:'撤销未保存更改',exact:true}).click();
    assert.equal(await dialog.locator('#llm-key').inputValue(),'');
    assert(await test.isEnabled());

    await timeout.fill('74');
    let releaseReply;
    const heldReply=new Promise(resolve=>{releaseReply=resolve;});
    await intercept(async route=>{
      assert.equal(route.request().method(),'PUT');
      const actual=await route.fetch({maxRetries:0});
      independentlySaved.push(actual.status());
      await heldReply;
      await route.fulfill({response:actual}).catch(()=>{});
    });
    try {
      await save.click();
      await alert.filter({hasText:'未确认保存结果'}).waitFor({timeout:16000});
    } finally {releaseReply();}
    assert(await save.isDisabled());
    const beforeReopen=reads;
    await dialog.getByRole('button',{name:'完成',exact:true}).click();
    await dialog.waitFor({state:'hidden'});
    await page.getByRole('button',{name:'模型配置',exact:true}).click();
    await recheck.waitFor();
    assert.equal(reads,beforeReopen);
    assert.equal(await timeout.inputValue(),'74');
    assert(await test.isDisabled());
    await recheck.click();
    await status('已读取当前生效配置').waitFor();
    assert.equal(reads,beforeReopen+1);
    const final=await config();
    assert.equal(final.timeout_seconds,74);
    assert.equal(final.api_key_configured,true);
    assert.deepEqual(independentlySaved,[200,200,200]);
    assert.equal(writes.length,5);
    assert.deepEqual(provider,[]);
    assert.deepEqual(pageErrors,[]);
    console.log(JSON.stringify({timeout:74,backendCommitted:true,recheckOffered:true,recheckReadOnly:true,
      rejectedReadRetainsDraft:true,uncommittedDraftRetained:true,malformedReplyRechecked:true,keyNotClaimed:true,
      saveTimeoutRechecked:true,reopenPreservedPendingReview:true,
      independentWriteStatuses:independentlySaved,browserWrites:writes.length,providerRequests:0,pageErrors}));
  }
} catch (error) {
  if (baseline) await page.screenshot({path:path.join(out,'baseline-failure.png'),timeout:2000}).catch(()=>{});
  throw error;
} finally {await browser.close();}
