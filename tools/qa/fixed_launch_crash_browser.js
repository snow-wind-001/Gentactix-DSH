// The native runtime is disabled. Exercise only a fixed archive's first saved entry.
async (page, action) => {
  const insist=(condition,message)=>{if(!condition) throw Error(message);};
  const {api,origin}=await page.evaluate(()=>({api:new URLSearchParams(location.search).get('backend'),origin:location.origin}));
  insist(/^http:\/\/127\.0\.0\.1:\d+$/.test(api || ''),'Use isolated loopback QA');
  const health=await (await page.request.get(api+'/api/health')).json();
  insist(health.runtime?.enabled===false && !health.harness_started,'Use a fixed reader without a model');
  const create=api+'/api/sessions/fixed-launch';
  const check=page.getByTestId('fixed-launch-check');
  const retry=page.getByTestId('fixed-launch-retry');
  const workbench=page.getByTestId('map-workbench');
  const writes=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method()))
    writes.push(request);});
  const rows=async()=> (await (await page.request.get(api+'/api/sessions')).json()).sessions;

  if(action.phase==='hold'){
    await page.setViewportSize({width:390,height:844});
    await page.route(url=>![api,origin].includes(url.origin),route=>route.abort());
    await page.getByRole('textbox',{name:'搜索战役'}).fill('第二次长沙');
    await page.locator('.battle-option').first().click();
    await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
    const edition=page.locator('#replay-source-version');
    await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
    await edition.selectOption('1.2.4');
    let signal;
    const intercepted=new Promise(resolve=>{signal=resolve;});
    await page.route(create,async route=>{
      const payload=route.request().postDataJSON();
      try{
        const id=payload.launch_id.slice(0,12);
        const response=await page.request.post(api+'/__qa/archive-hold/'+id+'?before_launch=true&phase=publish');
        if(!response.ok()) throw Error('Could not hold the first publication');
        await route.continue();
        signal(payload);
      }catch{signal(null);await route.abort().catch(()=>{});}
    },{times:1});
    await page.getByTestId('launch-start').press('Enter');
    const payload=await intercepted;
    insist(payload && writes.length===1 && !errors.length,'The browser did not submit one fixed archive');
    return payload;
  }

  await page.reload();
  await check.waitFor();
  insist(!await retry.isVisible() && !await workbench.isVisible() && !writes.length,
    'Reload opened a half-created archive or resubmitted the request');
  const [checked]=await Promise.all([page.waitForResponse(r=>r.url()===create+'/'+action.ticket && r.request().method()==='GET'),
    check.press('Enter')]);
  insist((await checked.json()).state==='missing','The dead writer published the first entry');
  await retry.waitFor();
  insist(await retry.evaluate(el=>el===document.activeElement) && !writes.length,'Read-only verification resubmitted a launch or lost focus');
  const [created]=await Promise.all([page.waitForResponse(r=>r.url()===create && r.request().method()==='POST'),page.keyboard.press('Enter')]);
  const saved=await created.json();
  insist(created.ok() && created.request().postDataJSON().launch_id===action.ticket && saved.session_id===action.id &&
    saved.archive_progress?.entry===1,'Retry did not publish the original request at the first entry');
  await workbench.waitFor();
  await page.getByTestId('fixed-archive-map-entry').getByText('地图为已保存第 1 条',{exact:true}).waitFor();
  insist((await rows()).filter(r=>r.session_id===action.id).length===1 && writes.length===1,'Retry published duplicate archives');
  await page.reload();
  await workbench.waitFor();
  insist(!await check.isVisible() && writes.length===1 && !errors.length,'The saved archive did not resume cleanly');
  return {entry:1,readOnlyCheckBeforeRetry:true,sameRequestRetried:true,writes:writes.length,pageErrors:errors};
}
