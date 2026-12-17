import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [module,raw]=process.argv.slice(2);
const {front,api,engine,sid,edition,output,baseline}=JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url))&&/^[a-f0-9]{12}$/.test(sid));
const browser=await createRequire(import.meta.url)(module)[engine].launch();
const context=await browser.newContext({viewport:{width:1024,height:860}});
context.setDefaultTimeout(18000);
const writes=[],errors=[],blocked=[],configLoads=[],comparisonLoads=[];
let replaceAssets=false;
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
await context.route(url=>url.origin===front&&/^\/assets\/.+\.(?:js|css)$/.test(url.pathname),route=>{
  const file=new URL(route.request().url()).pathname;
  // Older builds start the model settings import before the workspace opens.
  if(!replaceAssets&&!/^\/assets\/(LlmSettings|ArchiveObjectiveComparison)-/.test(file))return route.continue();
  blocked.push(file);
  return route.fulfill({status:404,body:'QA: old frontend asset unavailable'});
});
const page=await context.newPage();
page.on('pageerror',error=>errors.push(error.message));
page.on('request',r=>{
  const url=new URL(r.url());
  if(url.origin!==api||!url.pathname.startsWith('/api/'))return;
  if(!['GET','OPTIONS'].includes(r.method()))writes.push([r.method(),url.pathname]);
  if(r.method()==='GET'&&url.pathname==='/api/llm/config')configLoads.push(url.pathname);
  if(r.method()==='GET'&&url.pathname==='/api/history-archives/comparison')comparisonLoads.push(url.searchParams.get('bound_version'));
});
const button=(root,name)=>root.getByRole('button',{name,exact:true});
const entry=page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
const appMenu=page.getByRole('navigation',{name:'应用菜单'});
const workspaceMenu=page.getByRole('navigation',{name:'工作台菜单'});
const setting=page.getByRole('dialog',{name:'DSH · LLM配置',exact:true});
const archiveImport=page.getByRole('dialog',{name:'导入已保存战局',exact:true});
const compare=page.getByTestId('archive-objective-overview');
const current=compare.getByTestId('comparison-current-edition');
const summary=page.getByText('对照档案目标资料登记',{exact:true});

try{
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator('[data-session-id="'+sid+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
  await entry.waitFor();
  replaceAssets=true;
  await page.getByTestId('analysis-tab-history').press('Enter');
  await summary.press('Enter');
  let draftSurvived=false;
  if(baseline){
    await page.waitForFunction(()=>window.performance.getEntriesByType('resource')
      .some(entry=>entry.name.includes('/assets/ArchiveObjectiveComparison-')));
    assert.equal(comparisonLoads.length,0);
    assert.equal(await current.count(),0);
  }else{
    await current.waitFor();
    assert.equal(await current.textContent(),'当前档案 '+edition);
    assert.deepEqual(comparisonLoads,[edition]);
  }
  assert(await entry.isVisible());
  await page.getByTestId('top-controls').press('Enter');
  await button(workspaceMenu,'导入战局').press('Enter');
  await archiveImport.waitFor();
  await archiveImport.getByText('战局 JSON 文件',{exact:true}).waitFor();
  await button(archiveImport,'取消').press('Enter');
  await archiveImport.waitFor({state:'hidden'});
  assert(await entry.isVisible());
  await button(workspaceMenu,'想定管理').press('Enter');
  await appMenu.waitFor();
  assert.equal(configLoads.length,0);
  await button(appMenu,'模型配置').press('Enter');
  await setting.waitFor();
  if(baseline){
    assert.equal(await setting.getByLabel('API Base URL',{exact:true}).count(),0);
    assert.equal(configLoads.length,0);
    assert(blocked.some(path=>path.includes('/LlmSettings-'))&&blocked.some(path=>path.includes('/ArchiveObjectiveComparison-')));
  }else{
    const model=setting.locator('#llm-model:enabled');
    await model.waitFor();
    assert.equal(await model.inputValue(),'offline-backup-qa');
    assert.equal(configLoads.length,1);
    assert.deepEqual(blocked,[]);
    assert.deepEqual(errors,[]);
    await model.fill('unsaved-asset-upgrade-draft');
    await button(setting,'完成').press('Enter');
    await setting.waitFor({state:'hidden'});
    await button(appMenu,'模型配置').press('Enter');
    await setting.waitFor();
    assert.equal(await model.inputValue(),'unsaved-asset-upgrade-draft');
    assert.equal(configLoads.length,1);
    await button(setting,'撤销未保存更改').press('Enter');
    assert.equal(await model.inputValue(),'offline-backup-qa');
    draftSurvived=true;
  }
  await button(setting,'完成').press('Enter');
  await setting.waitFor({state:'hidden'});
  if(!baseline){
    await page.getByRole('tab',{name:/^战役资料库/}).press('Enter');
    await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
    await page.locator('.battle-option').first().press('Enter');
    await button(page,'阅读固定史料').press('Enter');
    await page.locator('#replay-source-version').selectOption(edition);
    await page.getByText('查看本版勘误与目标出处',{exact:true}).press('Enter');
    await current.waitFor();
    assert.equal(await current.textContent(),'当前档案 '+edition);
    assert.deepEqual(comparisonLoads,[edition,edition]);
    await button(page,'返回选择').press('Enter');
  }
  await button(page,'返回当前战局').press('Enter');
  await entry.waitFor();
  assert.deepEqual(writes,[]);
  const deniedAssets=[...blocked];
  const assetCutoffStatus=await page.evaluate(async()=>{
    const entry=document.querySelector('script[type="module"][src]');
    return (await fetch(entry.src,{cache:'no-store'})).status;
  });
  assert.equal(assetCutoffStatus,404);
  assert.equal(blocked.length,deniedAssets.length+1);
  console.log(JSON.stringify({engine,baseline,deniedAssets,assetCutoffStatus,configLoads:configLoads.length,
    comparisonLoads:comparisonLoads.length,comparedEdition:baseline?null:edition,importDialogUsable:true,
    settingsUsable:!baseline,draftSurvived,entryAfterActions:2,apiWrites:writes,uncaughtPageErrors:errors}));
}catch(error){
  await page.screenshot({path:join(output,'failure.png'),timeout:2500}).catch(()=>{});
  console.error(JSON.stringify({blocked,configLoads,comparisonLoads,writes,errors}));
  throw error;
}finally{await browser.close();}
