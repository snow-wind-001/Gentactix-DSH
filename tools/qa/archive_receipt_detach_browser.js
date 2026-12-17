// Local browser QA for a fixed-source checkpoint held by the isolated fixture.
async page => {
  const api = 'http://127.0.0.1:18797', origin = 'http://127.0.0.1:15174';
  const ui = origin + '/?backend=' + api, baseline = page.url() === ui + '&baseline=1';
  const deadline = page.url() === ui + '&deadline=1';
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  assert(baseline || deadline || page.url() === ui, 'Use the dedicated loopback QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Use the isolated fixed reader');
  if (deadline) await page.setViewportSize({width:390,height:844});
  const seed = async version => {
    const made = await page.request.post(api + '/api/sessions', {data:{
      scenario:'课堂阅读 · 中断核对 ' + version,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis',simulation_mode:'replay',historical_source_version:version,history_source_only:true,
    }});
    assert(made.ok(), 'Cannot create fixed reader');
    const {session_id:id} = await made.json();
    const path = api+'/api/sessions/'+id;
    assert((await page.request.post(path+'/init')).ok(), 'Cannot initialize archive');
    return {id,path};
  };
  const a = await seed('1.2.0'), b = await seed('1.2.4');
  const gate = api+'/__qa/archive-hold/'+a.id;
  const operation = page.getByTestId('operation-progress');
  const advance = page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const pause = page.getByTestId('archive-receipt-stop');
  const check = page.getByTestId('archive-receipt-check');
  const entry = n => page.locator('.workspace-clock b').getByText('史料事件 '+n,{exact:true});
  const recent = page.getByRole('tab',{name:/已保存战局/});
  const read = async url => (await (await page.request.get(url)).json());
  const writes = [], errors = [];
  page.on('request', r => {
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  page.on('pageerror', e => errors.push(e.message));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const open = async item => {
    await recent.click();
    await page.locator('[data-session-id="'+item.id+'"]').getByRole('button',{name:/打开战局/}).click();
    await entry(1).waitFor();
    await page.waitForFunction(id => localStorage.getItem('gentactix-session')===id,item.id);
  };
  const manager = async () => {
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  };
  await page.reload();
  await open(a);
  let availability = true, httpStatus = 503;
  const statusPath = a.path+'/progress';
  await page.route(statusPath, route => availability ? route.continue() :
    route.fulfill({status:httpStatus,json:{detail:'QA lost status'},headers:{'access-control-allow-origin':origin}}));
  assert((await page.request.post(gate)).ok(), 'Cannot hold durable write');
  try {
    const started = Date.now();
    await advance.click();
    if (baseline) {
      const snapshot = await page.waitForResponse(r => r.url()===a.path && r.request().method()==='GET');
      assert(snapshot.ok() && (await read(gate)).reached, 'The test did not reach the lost receipt check');
      availability = false;
      await page.evaluate(() => new Promise(resolve => setTimeout(resolve,13100)));
      await page.getByTestId('top-controls').click();
      const managerButton = page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true});
      return {elapsedMs:Date.now()-started,waitStillLocked:await operation.isVisible() && await managerButton.isDisabled(),
        stopAvailable:await pause.isVisible(),savedEntry:(await read(a.path)).turn_count+1};
    }
    await pause.waitFor({timeout:14000});
    assert((await read(gate)).reached && (await read(statusPath)).active && (await read(a.path)).turn_count===0,
      'The original write is not really pending');
    if (deadline) {
      availability = false;
      await check.waitFor({timeout:14500});
    } else {
      await pause.focus();
      await page.keyboard.press('Enter');
      await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='archive-receipt-check');
    }
    assert(await advance.isDisabled() && await entry(1).isVisible() && writes.length===1,
      'Stopping waiting exposed an unconfirmed advance or sent another write');
    if (!deadline) {
      // Leaving progress available while the checkpoint is active must not relock the app.
      await Promise.all([page.waitForResponse(r => r.url()===statusPath && r.ok()),check.waitFor()]);
      assert(!await pause.isVisible(),'Background polling locked the reader again');
      availability = false;
    }
    await manager();
    await open(b);
    await page.waitForFunction(()=>!!document.querySelector('.workspace-quick-actions .advance-button:not(:disabled)'));
    assert(!await check.isVisible(),'The independent archive inherited the first pending write');
    await manager();
    await open(a);
    assert(await advance.isDisabled() && await check.isEnabled(),'Reopening bypassed the unresolved advance');
    httpStatus = 404;
    await check.click();
    await page.waitForFunction(()=>!document.querySelector('[data-testid=archive-receipt-check]')?.disabled);
    assert(await check.isVisible() && await advance.isDisabled() && writes.length===1,
      'A proxy 404 released the write gate or retired the saved archive');
    assert((await page.request.delete(gate)).ok(),'Cannot release fixture');
    await page.waitForFunction(async ({path})=>(await (await fetch(path)).json()).turn_count===1,{path:a.path});
    availability = true;
    await check.click();
    await entry(2).waitFor();
    await check.waitFor({state:'hidden'});
    assert(await advance.isEnabled() && writes.length===1 && !errors.length,
      'Read-only reconciliation did not advance display, or emitted writes/errors');
    return {backgroundWaitReleased: true,deadline,elapsedMs:Date.now()-started,otherArchiveOpened:true,
      reopenedStillGuarded:true,proxy404Preserved:true,finalEntry:2,posts:writes.length,uncaughtErrors:errors.length};
  } finally { await page.request.delete(gate); }
}
