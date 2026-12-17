import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';

const [dependency,raw]=process.argv.slice(2);
const {engine,front,api,peer,baseline,vault}=JSON.parse(raw);
assert([front,api,peer].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(dependency)[engine].launch();
const config='/api/llm/config', url=api+config, testUrl=api+'/api/llm/test';
const name=value=>({name:value,exact:true});
const writes=[],errors=[];
try {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  context.setDefaultTimeout(15000);
  await context.route(address=>![front,api,peer].includes(address.origin),route=>route.abort());
  const page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',req=>{ if(req.url()===url && req.method()==='PUT') writes.push(req.url()); });
  const dialog=page.getByRole('dialog',name('DSH · LLM配置'));
  const button=label=>dialog.getByRole('button',name(label));
  const timeout=dialog.getByLabel('超时（秒）',{exact:true});
  const model=dialog.getByLabel('模型ID',{exact:true});
  const status=text=>dialog.getByRole('status').filter({hasText:text});
  const alert=text=>dialog.getByRole('alert').filter({hasText:text});
  const check=button('读取当前配置并核对保存结果');
  const save=button('保存配置'), test=button('测试当前连接');
  const read=async address=>{
    const r=await page.request.get(address+config);
    assert(r.ok());
    const value=await r.json();
    assert(!('api_key' in value));
    return value;
  };
  const open=async()=>{
    await page.getByRole('button',name('模型配置')).press('Enter');
    await timeout.and(page.locator(':enabled')).waitFor();
  };
  const transportError=(route,detail)=>route.fulfill({status:503,headers:{'access-control-allow-origin':front},json:{detail}});

  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await open();
  const before=await read(api);
  await timeout.fill('67');
  await page.route(url,async route=>{
    assert.equal(route.request().method(),'PUT');
    const stored=await route.fetch({maxRetries:0});
    assert(stored.ok());
    await transportError(route,'QA gateway lost the successful response');
  },{times:1});
  await save.press('Enter');
  if(baseline){
    await alert('QA gateway lost the successful response').waitFor();
    assert(await save.isEnabled() && !await check.count());
    await page.reload({waitUntil:'domcontentloaded'});
    await open();
  }else{
    await alert('未确认保存结果').waitFor();
    assert(await save.isDisabled() && await test.isDisabled() && await check.isEnabled());
    await check.press('Enter');
    await status('已读取当前生效配置').waitFor();
    assert(await test.isEnabled());
  }
  const saved=await read(api);
  assert.equal(saved.timeout_seconds,67);
  assert.notEqual(saved.configuration_revision,before.configuration_revision);
  assert.equal(writes.length,1);
  const cipher=readFileSync(vault);
  if(!baseline){
    await timeout.fill('68');
    await page.route(url,route=>transportError(route,{code:'llm_config_write_rejected',message:'验收：原配置未改动，请检查写入权限'}),{times:1});
    await save.press('Enter');
    await alert('原配置未改动').waitFor();
    assert(await save.isEnabled() && !await check.count());
    assert.deepEqual(readFileSync(vault),cipher);
    await button('撤销未保存更改').press('Enter');
    assert(await test.isEnabled());
  }

  let release, notify;
  const gate=new Promise(resolve=>{release=resolve;});
  const upstream=new Promise(resolve=>{notify=resolve;});
  await page.route(testUrl,async route=>{
    try{
      const actual=await route.fetch({maxRetries:0,timeout:10000});
      notify(actual.ok()?(await actual.json()):null);
      await gate;
      await route.fulfill({response:actual});
    }catch(error){notify(null);throw error;}
  },{times:1});
  let updated;
  try{
    await test.press('Enter');
    const firstReceipt=await Promise.race([upstream,page.waitForTimeout(12500)]);
    assert(firstReceipt?.model==='fixture-before' && firstReceipt.configuration_revision===saved.configuration_revision);
    const previous=await read(peer);
    const response=await page.request.put(peer+config,{data:{
      base_url:previous.base_url,model:'fixture-after',api_key:null,max_tokens:previous.max_tokens,
      context_window:previous.context_window,timeout_seconds:previous.timeout_seconds,role_policies:previous.role_policies,
      max_steps:previous.max_steps,max_tool_calls:previous.max_tool_calls,expected_configuration_revision:previous.configuration_revision,
    }});
    assert(response.ok());
    updated=readFileSync(vault);
  }finally{release();}
  if(baseline){
    await status(/连接通过.*fixture-before/).waitFor();
    assert.deepEqual(readFileSync(vault),updated);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,committed503ShownAsRejection:true,lateStaleSuccessShown:true,pageErrors:errors}));
  }else{
    await alert('其他窗口或后端已更新模型配置').waitFor();
    assert(await test.isDisabled() && !await status(/连接通过/).count());
    await button('读取最新配置并核对草稿').press('Enter');
    await status('已读取最新配置').waitFor();
    assert.equal(await model.inputValue(),'fixture-after');

    for(const fault of ['missing-revision','wrong-model']){
      await page.route(testUrl,async route=>{
        const actual=await route.fetch({maxRetries:0});
        assert(actual.ok());
        const altered=await actual.json();
        if(fault==='missing-revision') delete altered.configuration_revision;
        else altered.model='fixture-before';
        await route.fulfill({response:actual,json:altered});
      },{times:1});
      await test.press('Enter');
      await alert(/未收到可确认的连接测试结果/).waitFor();
      assert(!await status(/连接通过/).count());
    }

    await test.press('Enter');
    await status(/连接通过.*fixture-after/).waitFor();
    await page.route(url,route=>{
      assert.equal(route.request().method(),'GET');
      return transportError(route,'QA could not read the current configuration');
    },{times:1});
    await test.press('Enter');
    await alert('未能核对当前生效配置').waitFor();
    assert(await test.isEnabled() && !await status(/连接通过/).count());
    await test.press('Enter');
    await status(/连接通过.*fixture-after/).waitFor();
    await page.route(testUrl,route=>route.fulfill({status:502,headers:{'access-control-allow-origin':front},
      json:{detail:'QA service disconnected'}}),{times:1});
    await test.press('Enter');
    await alert('QA service disconnected').waitFor();
    assert(!await status(/连接通过/).count());
    assert.deepEqual(readFileSync(vault),updated);
    assert.equal(writes.length,2);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,committed503Rechecked:true,typedRejectionStillRetryable:true,
      lateStaleSuccessSuppressed:true,missingRevisionRejected:true,wrongModelRejected:true,
      lostConfigReadSuppressedSuccess:true,retestSucceeded:true,disconnectClearedSuccess:true,
      configuredVaultUnchanged:true,browserPuts:writes.length,pageErrors:errors}));
  }
}finally{await browser.close();}
