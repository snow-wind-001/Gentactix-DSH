// Test only a real fixed-reader registration whose response is held locally.
async (page, desktopStage) => {
  const address = await page.evaluate(()=>({desktop:window.gentactix?.backendUrl,
    web:new URLSearchParams(location.search).get('backend'),
    baseline:new URLSearchParams(location.search).get('baseline')==='1'}));
  const api = address.desktop || address.web;
  const assert = (ok,message) => { if (!ok) throw Error(message); };
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api ?? ''),'Use an isolated reader');
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Use an isolated reader');
  if (!address.desktop) await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const create = api+'/api/sessions/fixed-launch';
  const check = page.getByTestId('fixed-launch-check');
  const workbench = page.getByTestId('map-workbench');
  const writes=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request);
  });
  const rows=async()=> (await(await page.request.get(api+'/api/sessions')).json()).sessions;
  async function checkOriginal(ticket,id){
    await check.waitFor();
    assert(!await workbench.isVisible(),'Pending launch did not get priority over a prior archive');
    const reply=page.waitForResponse(r=>r.url()===create+'/'+ticket && r.request().method()==='GET');
    await check.click();
    const status=await(await reply).json();
    assert(status.state==='ready' && status.snapshot.session_id===id,'Wrong receipt or registration');
    await workbench.waitFor();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    assert(await page.evaluate(()=>localStorage.getItem('gentactix-session'))===id,'Wrong saved selection');
    assert((await rows()).filter(r=>r.session_id===id).length===1,'Duplicate registration');
  }
  if (desktopStage?.phase==='restore') {
    const {ticket,id} = desktopStage;
    await checkOriginal(ticket,id);
    assert(!writes.length && !errors.length,'Cold recovery caused a write or an error');
    return {id,ticket,entry:1,writes:0,pageErrors:errors};
  }
  if (desktopStage?.phase==='prepare') await workbench.waitFor();
  if (await workbench.isVisible()) {
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  }
  await page.getByRole('textbox',{name:'搜索战役'}).fill('第二次长沙');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
  const edition=page.locator('#replay-source-version');
  await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
  await edition.selectOption('1.2.4');
  let notify, release;
  const submitted=new Promise(resolve=>{notify=resolve;});
  const held=new Promise(resolve=>{release=resolve;});
  await page.route(create,async route=>{
    const ticket=route.request().postDataJSON().launch_id;
    try {
      const response=await route.fetch();
      const archived=await response.json();
      notify({ticket,id:archived.session_id});
      await held;
      await route.abort();
    } catch {notify(null);}
  },{times:1});
  try {
    await page.getByTestId('launch-start').click();
    const saved=await submitted;
    assert(saved?.id && (await rows()).some(r=>r.session_id===saved.id && r.archive_progress?.entry===1),
      'No durable first entry to recover');
    assert(writes.length===1 && !await workbench.isVisible(),'The withheld receipt did not stop at the window boundary');
    if (desktopStage?.phase==='prepare') return {...saved,withheld:true,writes:1};
    await page.reload();
    await page.getByRole('textbox',{name:'搜索战役'}).waitFor();
    if(address.baseline){
      assert(!await check.isVisible(),'This is not the old frontend');
      return {...saved,durableEntry:1,recoveryPrompt:false,writes:writes.length};
    }
    await check.waitFor();
    assert(writes.length===1,'Reload silently created another archive');
    if (!address.desktop) {
      const another=await page.context().newPage();
      try {
        await another.goto(page.url());
        await another.getByRole('textbox',{name:'搜索战役'}).waitFor();
        assert(!await another.getByTestId('fixed-launch-check').isVisible(),'Pending launch leaked across tabs');
      } finally {await another.close();}
    }
    await checkOriginal(saved.ticket,saved.id);
    await page.reload();
    await workbench.waitFor();
    assert(!await check.isVisible() && writes.length===1 && !errors.length,
      'Successful reconciliation did not clear the receipt, or caused a write');
    return {...saved,reloaded:true,entry:1,readOnlyRecovery:true,isolatedTab:!address.desktop,
      writes:writes.length,pageErrors:errors};
  } finally {
    if (desktopStage?.phase!=='prepare') release();
  }
}
