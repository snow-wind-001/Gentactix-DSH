import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile, rename, writeFile} from 'node:fs/promises';
import {join} from 'node:path';

const [modulePath, raw]=process.argv.slice(2);
const {engine,front,api,out,a,b,baseline}=JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
assert([a,b].every(id=>/^[a-f0-9]{12}$/.test(id)) && a!==b);
const browser=await createRequire(import.meta.url)(modulePath)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(9000);
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
const page=await context.newPage();
const errors=[],writes=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
});
const listing=api+'/api/sessions';
const panel=page.getByRole('tabpanel',{name:/已保存战局/});
const search=panel.getByRole('searchbox',{name:'搜索已保存战局'});
const row=id=>panel.locator('[data-session-id="'+id+'"]');
const refreshButton=page.getByRole('button',{name:'刷新存档列表',exact:true});
const status=panel.locator('.saved-filter .saved-filter-count').first();
const falseAbsence='没有匹配的已保存战局。';
const unavailable='1 份编号匹配的存档暂无法读取';
const file=id=>join(out,'session_dir',id+'.json');
const cleanA=await readFile(join(out,'clean-first-checkpoint.json'));
const cleanB=await readFile(file(b));
const damaged=await readFile(file(a));
const setFile=async(id, bytes)=>{
  const stage=file(id)+'.replacement';
  await writeFile(stage,bytes);
  await rename(stage,file(id));
};
const refresh=async()=>{
  const [response]=await Promise.all([
    page.waitForResponse(item=>item.url()===listing && item.ok() && item.request().method()==='GET'),
    refreshButton.press('Enter'),
  ]);
  return response.json();
};
const searchFor=async(term, label)=>{
  await search.fill(term);
  await status.getByText(label).waitFor();
};

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/战役资料库/}).press('End');
  await row(b).waitFor();
  await refreshButton.waitFor();
  const initial=await refresh();
  assert(initial.startup_restore_errors.includes(a+'.json') && !initial.sessions.some(item=>item.session_id===a));
  assert(!await row(a).count());
  if(baseline){
    await searchFor(a.toUpperCase(), falseAbsence);
    await panel.getByText(/有 1 份存档未能恢复，原文件已保留/).waitFor();
    assert.deepEqual(await readFile(file(a)),damaged);
    await page.screenshot({path:join(out,'baseline-false-absence.png')});
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine, coldSearchMisreportsAbsent:true, checkpointUnchanged:true,pageErrors:errors}));
  } else {
    await searchFor(a.toUpperCase(), new RegExp(unavailable));
    assert.equal(await status.getByText(falseAbsence,{exact:true}).count(),0);
    await page.setViewportSize({width:320,height:760});
    assert(await status.evaluate(element=>element.scrollWidth<=element.clientWidth+1),
      'Search notice does not fit the narrow pane');
    assert(await search.isVisible() && await refreshButton.isVisible());
    await page.screenshot({path:join(out,'identified-unreadable-id.png')});
    await page.setViewportSize({width:390,height:844});
    await searchFor('不存在的档案名称', /没有匹配的可读战局.*无法核对是否匹配/);
    await searchFor('CAFE12AB', /已匹配 1 份已核验存档。.*1 份编号匹配的存档暂无法读取/);
    assert(await row(b).isVisible());
    assert(!await row(a).count());
    assert.deepEqual(await readFile(file(a)),damaged);
    await searchFor(a, new RegExp(unavailable));
    await setFile(a,cleanA);
    const recovered=await refresh();
    assert(!recovered.startup_restore_errors.includes(a+'.json'));
    await row(a).waitFor();
    assert.equal(await search.inputValue(),a);
    assert(!await status.getByText(new RegExp(unavailable)).count());
    await setFile(b,damaged);
    const warm=await refresh();
    assert(b+'.json' in warm.checkpoint_issues);
    await searchFor(b.toUpperCase(), new RegExp(unavailable));
    assert(!await row(b).count());
    assert.deepEqual(await readFile(file(b)),damaged);
    await setFile(b,cleanB);
    await refresh();
    await row(b).waitFor();
    await searchFor('不存在的档案名称',falseAbsence);
    await searchFor(a,/已匹配 1 份已核验存档/);
    await row(a).getByRole('button',{name:/打开战局/}).press('Enter');
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    assert.deepEqual(await readFile(file(a)),cleanA);
    assert.deepEqual(await readFile(file(b)),cleanB);
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,coldAndWarmDamageIdentified:true,unknownTitleNotFinal:true,narrowNoticeFits:true,
      mixedMatchDistinguished:true,filterRetainedAfterRepair:true,trueAbsenceDistinguished:true,
      restoredEntry:2,checkpointsUnchanged:true,writes:0,pageErrors:errors}));
  }
} catch(error) {
  await page.screenshot({path:join(out,'failure.png'),timeout:2500}).catch(()=>{});
  throw error;
} finally {
  await browser.close();
}
