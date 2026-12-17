import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw]=process.argv.slice(2);
const {engine,front,first,second,out,vault,baseline}=JSON.parse(raw);
assert([front,first,second].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(11000);
await context.route(url=>![front,first,second].includes(url.origin),route=>route.abort());
const page=await context.newPage();
const config='/api/llm/config', test=first+'/api/llm/test';
const dialog=page.getByRole('dialog',{name:'DSH · LLM配置',exact:true});
const model=dialog.getByLabel('模型ID',{exact:true});
const testButton=dialog.getByRole('button',{name:'测试当前连接',exact:true});
const reads=[], writes=[], errors=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.url()===test && request.method()==='POST') reads.push(request);
  else if(request.url().startsWith(first+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
});
const json=async response=>{
  assert(response.ok(),response.status()+' '+response.url());
  return response.json();
};
const button=name=>dialog.getByRole('button',{name,exact:true});
const testResponse=()=>page.waitForResponse(r=>r.url()===test && r.request().method()==='POST');

try{
  await page.goto(front+'/?backend='+encodeURIComponent(first));
  await page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'模型配置',exact:true}).press('Enter');
  await model.waitFor();
  assert.equal(await model.inputValue(),'fixture-before');
  await context.request.post(first+'/__qa/model-test-hold',{data:{outcome:'success'}}).then(json);
  const previousResult=testResponse();
  await testButton.press('Enter');
  await dialog.getByRole('status').filter({hasText:'正在通过 DSH 测试连接'}).waitFor();
  await page.waitForFunction(async api=>(await (await fetch(api+'/__qa/model-test-state')).json()).waiting,first);
  const cached=await context.request.get(second+config).then(json);
  const fields=['base_url','max_tokens','context_window','timeout_seconds','role_policies','max_steps','max_tool_calls'];
  const published=await context.request.put(second+config,{data:{
    ...Object.fromEntries(fields.map(field=>[field,cached[field]])),
    model:'fixture-after', expected_configuration_revision:cached.configuration_revision,
  }}).then(json);
  assert.equal(published.model,'fixture-after');
  const publishedCipher=readFileSync(vault);
  await context.request.post(first+'/__qa/model-test-release').then(json);
  const status=(await previousResult).status();
  if(baseline){
    assert.equal(status,200);
    await dialog.getByRole('status').filter({hasText:/连接通过.*fixture-before/}).waitFor();
    await page.screenshot({path:path.join(out,'old-test-shown-as-current.png')});
  }else{
    assert.equal(status,409);
    const conflict=dialog.getByRole('alert').filter({hasText:'其他窗口或后端已更新模型配置'});
    await conflict.waitFor();
    assert.equal(await dialog.getByText(/连接通过/).count(),0);
    assert(await testButton.isDisabled());
    await conflict.scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(out,'outdated-result-rejected.png')});
    await button('读取最新配置并核对草稿').press('Enter');
    await dialog.getByRole('status').filter({hasText:'已读取最新配置'}).waitFor();
    assert.equal(await model.inputValue(),'fixture-after');
    const freshResult=testResponse();
    await testButton.press('Enter');
    assert.equal((await freshResult).status(),200);
    await dialog.getByRole('status').filter({hasText:/连接通过.*fixture-after/}).waitFor();
    assert.deepEqual((await context.request.get(first+'/__qa/model-test-state').then(json)).calls,
      ['fixture-before','fixture-after']);
  }
  assert.equal(reads.length,baseline?1:2);
  assert.deepEqual(writes,[]);
  assert.deepEqual(errors,[]);
  assert.deepEqual(readFileSync(vault),publishedCipher);
  console.log(JSON.stringify({engine,baseline,staleResponseStatus:status,readLatestAndRetest:!baseline,
    sourcesReconciled:!baseline,connectionTests:reads.length,extraWrites:0,vaultUnchangedByTests:true,pageErrors:errors}));
}catch(error){
  await page.screenshot({path:path.join(out,'test-failed.png'),timeout:3000}).catch(()=>{});
  throw error;
}finally{await browser.close();}
