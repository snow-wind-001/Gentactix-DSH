// Use the packaged nginx origin and its real storage. Only fixed reading is exercised.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [dependency,raw]=process.argv.slice(2);
const {phase,engine,origin,backup,importedId,browserState}=JSON.parse(raw);
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(origin) && /^[a-f0-9]{12}$/.test(importedId));
const browser=await createRequire(import.meta.url)(dependency)[engine].launch();
const autoResume=phase==='resume' && engine==='chromium';
const context=await browser.newContext({viewport:{width:390,height:844},...(autoResume?{storageState:browserState}:{})});
context.setDefaultTimeout(25000);
await context.route(url=>url.origin!==origin,route=>route.abort());
const page=await context.newPage();
const writes=[],errors=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',req=>{
  const url=new URL(req.url());
  if(url.origin===origin && url.pathname.startsWith('/api/') && !['GET','OPTIONS'].includes(req.method()))
    writes.push([req.method(),url.pathname]);
});
const get=async(path)=>{
  const response=await page.request.get(origin+path,{timeout:20000});
  assert(response.ok(),path+' returned HTTP '+response.status());
  return response.json();
};
const receipt=(path,method='POST')=>page.waitForResponse(r=>r.url()===origin+path && r.request().method()===method,{timeout:65000});
const archive=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
const terminal=page.getByRole('button',{name:'固定史料已读完',exact:true});
const choice=name=>({name,exact:true});
const saved=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
const menu=page.getByRole('navigation',{name:'应用菜单'});
const controls=page.getByTestId('top-controls');
const expectedModel='offline-web-qa-verified';

try{
  await page.goto(origin+'/');
  await page.waitForFunction(()=>window.gentactix?.backendUrl===location.origin);
  const health=await get('/api/health');
  assert(!health.runtime.enabled && !health.harness_started);
  const files=await page.evaluate(()=>Array.from(document.scripts,x=>x.src));
  const bundle=files.find(x=>x.startsWith(origin+'/assets/') && x.endsWith('.js'));
  assert(bundle && files.includes(origin+'/container-config.js'));
  const manifest=await page.request.get(origin+'/container-config.js');
  const asset=await page.request.get(bundle);
  assert(manifest.ok() && /no-store/.test(manifest.headers()['cache-control']||''));
  assert(asset.ok() && /immutable/.test(asset.headers()['cache-control']||''));

  if(phase==='warm'){
    assert.equal(health.session_count,0);
    await menu.getByRole('button',choice('模型配置')).press('Enter');
    const dialog=page.getByRole('dialog',{name:'DSH · LLM配置'});
    await dialog.getByRole('textbox',choice('模型ID')).fill(expectedModel);
    const [config]=await Promise.all([receipt('/api/llm/config','PUT'),dialog.getByRole('button',choice('保存配置')).press('Enter')]);
    assert(config.ok() && (await config.json()).storage.path==='/data/config/llm.enc');
    await dialog.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
    await dialog.getByRole('button',choice('完成')).press('Enter');
    await dialog.waitFor({state:'hidden'});

    await page.getByRole('textbox',choice('搜索战役')).fill('受降总览');
    await page.locator('.battle-option').first().press('Enter');
    await page.getByRole('button',choice('阅读固定史料')).press('Enter');
    assert.equal(await page.getByLabel('执行方式',{exact:true}).inputValue(),'source');
    await page.getByLabel('回溯史料版本',{exact:true}).selectOption('1.4.0');
    const [opened]=await Promise.all([receipt('/api/sessions/fixed-launch'),page.getByRole('button',choice('进入回溯分析')).press('Enter')]);
    assert(opened.ok());
    const firstId=(await opened.json()).session_id;
    assert(/^[a-f0-9]{12}$/.test(firstId) && firstId!==importedId);
    await archive(1).waitFor();
    const next=page.getByRole('button',choice('推进下一史料事件')).and(page.locator(':enabled'));
    const [advanced]=await Promise.all([receipt('/api/sessions/'+firstId+'/next'),next.press('Enter')]);
    assert(advanced.ok());
    await archive(2).waitFor();

    const importButton=page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',choice('导入战局'));
    if(!await importButton.isVisible())await controls.press('Enter');
    await importButton.press('Enter');
    const transfer=page.getByRole('dialog',{name:'导入已保存战局'});
    const [preview]=await Promise.all([receipt('/api/sessions/import/preview'),
      transfer.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(backup)]);
    assert(preview.ok(),'Gateway rejected backup preview: HTTP '+preview.status());
    await transfer.getByTestId('import-replay-details').getByText(/第 67 条 \/ 共 67 条/).waitFor();
    assert.equal((await get('/api/sessions')).sessions.length,1);
    const [confirmed]=await Promise.all([receipt('/api/sessions/import'),transfer.getByTestId('import-confirm').press('Enter')]);
    assert(confirmed.ok(),'Gateway rejected confirmed backup: HTTP '+confirmed.status());
    await archive(67).waitFor();
    assert(await terminal.isDisabled());
    assert.equal(await saved(),importedId);
    const restored=await get('/api/sessions/'+importedId);
    assert(restored.settings.history_source_only && restored.turn_count===66);
    assert.deepEqual(writes,[['PUT','/api/llm/config'],['POST','/api/sessions/fixed-launch'],['POST','/api/sessions/'+firstId+'/next'],
      ['POST','/api/sessions/import/preview'],['POST','/api/sessions/import']]);
    assert.deepEqual(errors,[]);
    await context.storageState({path:browserState});
    console.log(JSON.stringify({firstId,openedEntry:1,advancedEntry:2,importedEntry:67,backupPreviewReadOnly:true,
      configurationSaved:true,assetsFromSameOrigin:true,writes:5,pageErrors:errors}));
  }else{
    assert.equal(phase,'resume');
    if(!autoResume){
      await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
      await page.locator('[data-session-id="'+importedId+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
    }
    await archive(67).waitFor();
    assert(await terminal.isDisabled());
    assert.equal(await saved(),importedId);
    assert.equal((await get('/api/sessions')).sessions.length,2);
    assert.equal((await get('/api/llm/config')).model,expectedModel);
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,restoredEntry:67,configurationRestored:true,automaticSelection:autoResume,
      writes:0,pageErrors:errors}));
  }
}finally{
  await browser.close();
}
