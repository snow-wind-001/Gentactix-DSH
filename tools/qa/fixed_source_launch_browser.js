// Run against a new isolated fixed-reader backend. Baseline mode serves the old UI.
async page => {
  const api = 'http://127.0.0.1:18798', origin = 'http://127.0.0.1:15174', url = origin+'/?backend='+api;
  const baseline = page.url() === url+'&baseline=1', narrow = page.url() === url+'&width=390';
  const lostRequest = page.url() === url+'&retry=1';
  const restoredTicket = await page.evaluate(()=>new URLSearchParams(location.search).get('restore'));
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  assert(baseline || narrow || lostRequest || /^[a-f0-9]{32}$/.test(restoredTicket || '') || page.url() === url,
    'Use the documented isolated URL');
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Use a fixed-reader backend');
  if (narrow) await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route=>route.abort());
  const start = page.getByTestId('launch-start');
  const edition = page.locator('#replay-source-version');
  const choose = async () => {
    await page.getByRole('textbox',{name:'搜索战役'}).fill('第二次长沙');
    await page.locator('.battle-option').first().click();
    await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
    await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
    await edition.selectOption('1.2.4');
  };
  const rows = async () => (await (await page.request.get(api+'/api/sessions')).json()).sessions;
  const createPath = api + '/api/sessions'+(baseline?'':'/fixed-launch');
  const stop = page.getByTestId('fixed-launch-stop'), check = page.getByTestId('fixed-launch-check');
  const workspace = page.getByTestId('map-workbench');
  const read = label => page.getByTestId('fixed-launch-feedback').getByText(label);
  const faults = (route,status) => route.fulfill({status,json:{detail:'QA transport fault'},headers:{'access-control-allow-origin':origin}});
  const writes = [], errors = [];
  page.on('request', request => {
    if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request);
  });
  page.on('pageerror', error => errors.push(error.message));
  if (restoredTicket) {
    const saved = await (await page.request.get(createPath+'/'+restoredTicket)).json();
    const selection = saved.snapshot;
    assert(saved.state==='ready' && selection.war_state.historical_initial?.version==='1.2.4' &&
      selection.turn_count===0,'Backend restart did not restore the exact launch');
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+selection.session_id+'"]').getByRole('button',{name:/打开战局/}).click();
    await workspace.waitFor();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    assert(!writes.length && !errors.length,'Cold open caused a write or browser error');
    return {coldProcessRestored:true,entry:1,session_id:selection.session_id,launch_id:restoredTicket,writes:writes.length};
  }
  await choose();
  if (lostRequest) {
    await page.route(createPath,route=>route.abort(),{times:1});
    await start.click();
    await check.waitFor();
    const ticket = writes[0]?.postDataJSON()?.launch_id;
    assert(ticket && !(await rows()).some(row=>row.session_id===ticket.slice(0,12)), 'Undelivered POST left a partial file');
    await check.click();
    const retry = page.getByTestId('fixed-launch-retry');
    await retry.waitFor();
    assert(writes.length===1,'Missing response caused an automatic write');
    await retry.click();
    await workspace.waitFor();
    assert(writes.length===2 && writes[1].postDataJSON()?.launch_id===ticket &&
      (await rows()).filter(row=>row.session_id===ticket.slice(0,12)&&row.initialized).length===1 && !errors.length,
      'Explicit retry did not reuse one launch ticket');
    return {missingVerified:true,retryUsedSameTicket:true,writes:writes.length,uncaughtErrors:errors.length};
  }
  let forwarded, release, finished, requestId;
  const result = new Promise(resolve => {forwarded=resolve;});
  const latch = new Promise(resolve => {release=resolve;});
  const done = new Promise(resolve => {finished=resolve;});
  await page.route(createPath,async route=>{
    try {
      requestId=route.request().postDataJSON()?.launch_id;
      const response=await route.fetch();
      forwarded(await response.json());
      await latch;
      await route.fulfill({response});
    } catch {forwarded(null);} finally {finished();}
  },{times:1});
  const t0 = Date.now();
  try {
    await start.click();
    const opened=await result;
    assert(opened && typeof opened.session_id==='string','Create did not reach the real server');
    const registered=(await rows()).find(row=>row.session_id===opened.session_id);
    if (baseline) {
      await page.evaluate(()=>new Promise(resolve=>setTimeout(resolve,12500)));
      return {elapsedMs:Date.now()-t0,formLocked:await start.isDisabled(),
        stopAvailable:await stop.isVisible(),incompleteRegistration:registered?.initialized===false};
    }
    assert(registered?.initialized===true,'The first saved record has no first entry');
    if (narrow) {
      await check.waitFor({timeout:16000});
    } else {
      await stop.focus();
      await page.keyboard.press('Enter');
      await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='fixed-launch-check');
    }
    assert(await start.isDisabled() && await edition.inputValue()==='1.2.4' && !await workspace.isVisible(),
      'Unknown receipt lost the draft or reported success');
    const reconcile=createPath+'/'+requestId;
    await page.route(reconcile,route=>faults(route,404),{times:1});
    await check.click();
    await read(/暂时无法核对/).waitFor();
    assert(await start.isDisabled(),'Proxy 404 permitted another creation');
    const status = page.waitForResponse(r=>r.url()===reconcile && r.ok() && r.request().method()==='GET');
    await check.click();
    await status;
    await workspace.waitFor();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    assert(writes.length===1 && !errors.length,'Reading a durable receipt issued another write or threw');
  } finally {release(); await done;}
  return {atomicFirstCheckpoint:true,unknownReceiptReconciled:true,proxy404Preserved:true,
    narrow,elapsedMs:Date.now()-t0,launch_id:requestId,writes:writes.length,uncaughtErrors:errors.length};
}
