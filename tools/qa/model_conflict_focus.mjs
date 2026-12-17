import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw]=process.argv.slice(2);
const {engine,front,first,second,out,vault,baseline}=JSON.parse(raw);
assert([front,first,second].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:320,height:420}});
context.setDefaultTimeout(11000);
await context.route(url=>![front,first,second].includes(url.origin),route=>route.abort());
const page=await context.newPage();
const config='/api/llm/config', test=first+'/api/llm/test';
const dialog=page.getByRole('dialog',{name:'DSH · LLM配置',exact:true});
const model=dialog.getByLabel('模型ID',{exact:true});
const testButton=dialog.getByRole('button',{name:'测试当前连接',exact:true});
const review=dialog.getByRole('button',{name:'读取最新配置并核对草稿',exact:true});
const done=dialog.getByRole('button',{name:'完成',exact:true});
const conflict=dialog.getByRole('alert').filter({hasText:'其他窗口或后端已更新模型配置'});
const reads=[],writes=[],errors=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.url()===test && request.method()==='POST') reads.push(request.url());
  else if(request.url().startsWith(first+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
});
const json=async response=>{
  assert(response.ok(),response.status()+' '+response.url());
  return response.json();
};
const focused=locator=>locator.evaluate(element=>element===document.activeElement);
const fullyVisible=locator=>locator.evaluate(element=>{
  const region=element.closest('.llm-settings').getBoundingClientRect(), box=element.getBoundingClientRect();
  return box.height>0 && box.top>=Math.max(0,region.top)-.5 && box.bottom<=Math.min(innerHeight,region.bottom)+.5;
});
const frames=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
const testResponse=()=>page.waitForResponse(r=>r.url()===test && r.request().method()==='POST');
async function produceConflict(name, explicitlyLeaveFocus){
  await context.request.post(first+'/__qa/model-test-hold',{data:{outcome:'success'}}).then(json);
  const previous=testResponse();
  await testButton.press('Enter');
  await dialog.getByRole('status').filter({hasText:'正在通过 DSH 测试连接'}).waitFor();
  await page.waitForFunction(async api=>(await (await fetch(api+'/__qa/model-test-state')).json()).waiting,first);
  if(explicitlyLeaveFocus){
    await done.focus();
    assert(await focused(done));
  }
  const cached=await context.request.get(second+config).then(json);
  const fields=['base_url','max_tokens','context_window','timeout_seconds','role_policies','max_steps','max_tool_calls'];
  const published=await context.request.put(second+config,{data:{
    ...Object.fromEntries(fields.map(field=>[field,cached[field]])), model:name,
    expected_configuration_revision:cached.configuration_revision,
  }}).then(json);
  assert.equal(published.model,name);
  const saved=readFileSync(vault);
  await context.request.post(first+'/__qa/model-test-release').then(json);
  assert.equal((await previous).status(),409);
  await conflict.waitFor();
  await review.and(page.locator('button:enabled')).waitFor();
  await frames();
  assert.deepEqual(readFileSync(vault),saved);
}
try{
  await page.goto(front+'/?backend='+encodeURIComponent(first));
  await page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'模型配置',exact:true}).press('Enter');
  await model.waitFor();
  assert.equal(await model.inputValue(),'fixture-before');
  await produceConflict('fixture-after',false);
  if(baseline){
    const buttonInView=await fullyVisible(review), alertInView=await fullyVisible(conflict);
    assert(!await focused(review) && !(buttonInView && alertInView),'Old settings already surfaced both conflict controls');
    await page.screenshot({path:path.join(out,'before-keyboard-recovery.png')});
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,baseline:true,recoveryNotFocused:true,buttonInView,alertInView,extraWrites:0,pageErrors:errors}));
  }else{
    assert(await focused(review) && await fullyVisible(review) && await fullyVisible(conflict),
      'The conflict explanation and focused action are not both visible');
    await page.screenshot({path:path.join(out,'focused-keyboard-recovery.png')});
    await page.keyboard.press('Enter');
    await dialog.getByRole('status').filter({hasText:'已读取最新配置'}).waitFor();
    await frames();
    assert(await focused(testButton) && await fullyVisible(testButton));
    assert.equal(await model.inputValue(),'fixture-after');
    const fresh=testResponse();
    await page.keyboard.press('Enter');
    assert.equal((await fresh).status(),200);
    await dialog.getByRole('status').filter({hasText:/连接通过.*fixture-after/}).waitFor();
    await produceConflict('fixture-after-second',true);
    assert(await focused(done) && await dialog.isVisible(),'The late result moved focus away from the user');
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    assert.equal(reads.length,3);
    console.log(JSON.stringify({engine,baseline:false,width:320,height:420,conflictActionFocused:true,
      conflictExplanationVisible:true,reloadAndRetestByKeyboard:true,userMovedFocusPreserved:true,
      connectionTests:3,extraWrites:0,pageErrors:errors}));
  }
}catch(error){
  await page.screenshot({path:path.join(out,'keyboard-focus-failed.png'),timeout:3000}).catch(()=>{});
  throw error;
}finally{await browser.close();}
