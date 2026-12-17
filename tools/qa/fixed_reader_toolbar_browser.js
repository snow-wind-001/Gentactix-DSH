// Run on the fixed-reader cancellation fixture at port 18758 and built UI on 15174.
async page => {
  const backend = 'http://127.0.0.1:18758', origin = 'http://127.0.0.1:15174';
  const ui = origin + '/?backend=' + backend;
  if (page.url() !== ui) throw Error('Use the isolated fixed-reader fixture');
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  const writes = [], errors = [], checks = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(backend + '/api/') && ['POST','PUT','DELETE','PATCH'].includes(request.method()))
      writes.push(request.url().slice(backend.length));
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route => route.abort());
  const created = await page.request.post(backend + '/api/sessions',{data:{scenario:'固定史料工作台验收',
    battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',product_mode:'analysis',simulation_mode:'replay',
    historical_source_version:'1.2.4',history_source_only:true}});
  assert(created.ok(),'Could not create source fixture');
  const {session_id:id} = await created.json();
  const path = backend + '/api/sessions/' + id;
  assert((await page.request.post(path + '/init')).ok(),'Could not initialize source fixture');
  const pinned = async () => (await (await page.request.get(path)).json());
  const entry = n => page.locator('.workspace-clock b').getByText('史料事件 ' + n,{exact:true});
  const headerNext = page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const drawerNext = page.getByTestId('archive-drawer-advance');
  const controls = page.getByTestId('top-controls');
  const drawer = page.getByTestId('top-panel');
  const left = page.getByTestId('left-toggle');
  const details = page.getByTestId('archive-reader-details');
  const desktopRecovery = page.getByTestId('desktop-backend-recovery');
  const openControls = async () => { if (!await drawerNext.isVisible()) await controls.click(); await drawerNext.waitFor(); };
  const both = disabled => page.waitForFunction(expected => {
    const header = document.querySelector('.workspace-quick-actions .advance-button');
    const drawer = document.querySelector('[data-testid=archive-drawer-advance]');
    return header && drawer && header.disabled === expected && drawer.disabled === expected;
  },disabled);

  await page.setViewportSize({width:390,height:844});
  await page.addInitScript(({backend,id}) => {
    let receive;
    const ready = {phase:'ready',reason:'',canRestart:false};
    window.gentactix = {backendUrl:backend,backendStatus:async () => ready,
      onBackendState(handler) { receive = handler; return () => {receive = undefined;}; }};
    window.qaBackendStatus = online => receive(online ? ready : {phase:'offline',reason:'exited',canRestart:true});
    if (!localStorage.getItem('gentactix-session')) localStorage.setItem('gentactix-session',id);
  },{backend,id});
  await page.evaluate(sid => localStorage.setItem('gentactix-session',sid),id);
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(1).waitFor();
  const baseline = await pinned();
  await left.focus();
  await left.press('Enter');
  await details.waitFor();
  assert(await left.getAttribute('aria-label') === '档案资料' &&
    await details.getByText(baseline.war_state.history_replay.battle,{exact:true}).isVisible(), 'Wrong archive sidebar');
  assert(await page.getByTestId('archive-reader-edition').innerText() === '1.2.4' &&
    (await page.getByTestId('archive-reader-position').innerText()).includes('第 1 条'), 'Reader metadata did not match checkpoint');
  assert(await page.getByTestId('left-panel').locator('input,select,textarea').count() === 0,
    'Fixed reader exposes mutable settings or the demo switch');
  const closeLeft = page.getByRole('button',{name:'收起档案资料',exact:true});
  await closeLeft.press('Escape');
  await details.waitFor({state:'hidden'});
  assert(await left.evaluate(el => document.activeElement === el),'Keyboard focus did not return to archive rail');
  await openControls();
  await both(false);
  assert(await page.getByRole('button',{name:'阅读操作',exact:true}).isVisible() &&
    await page.getByRole('button',{name:'阅读状态',exact:true}).isVisible(),
    'Reader still looks like an operational workspace');
  assert(await drawer.getByRole('button',{name:'导出紧凑史料存档',exact:true}).count() === 1 &&
    await drawer.getByRole('button',{name:/初始化沙盘|呼叫总参谋长复盘|模型配置/}).count() === 0 &&
    await drawer.locator('textarea').count() === 0,'Fixed reader still exposes duplicate, editing or model commands');
  assert(await page.locator('.fire-marker').count() === 0 && writes.length === 0,'Opening panels changed the archive map or wrote state');
  checks.push({check:'fixed reader controls, read-only metadata and keyboard return',width:390,portableExportButtons:1});

  const control = backend + '/__qa/archive-hold/' + id;
  assert((await page.request.post(control)).ok(),'Could not pause a real archive commit');
  try {
    await drawerNext.focus();
    await page.keyboard.press('Enter');
    await both(true);
    await drawer.getByRole('button',{name:'取消当前操作',exact:true}).waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('.workspace-quick-actions button')].some(b =>
      b.textContent.trim() === '取消' && !b.disabled));
    assert((await pinned()).turn_count === 0 && writes.length === 1,'Pending turn changed state early or submitted twice');
  } finally {await page.request.delete(control);}
  await entry(2).waitFor();
  await both(false);
  assert(await drawerNext.evaluate(button => document.activeElement === button),
    'Keyboard focus was not restored to the archive drawer advance');
  assert(writes.length === 1 && (await pinned()).turn_count === 1,'One drawer advance did not commit exactly once');
  checks.push({check:'both controls and the cancel state follow a real busy checkpoint',commits:1});

  let canRead = true;
  const fail = route => route.fulfill({status:503,json:{detail:'Isolated receipt outage'},headers:{'access-control-allow-origin':origin}});
  await page.route(url => url.origin + url.pathname === path,route => canRead ? route.continue() : fail(route));
  await page.route(path + '/next',async route => {
    assert((await route.fetch()).ok(),'The real archive advance did not succeed');
    canRead = false;
    await fail(route);
  },{times:1});
  await headerNext.click();
  const recovery = page.getByTestId('archive-receipt-recovery');
  await recovery.waitFor();
  await both(true);
  assert(await entry(2).isVisible() && (await pinned()).turn_count === 2 && writes.length === 2,
    'Unacknowledged commit was lost or submitted again');
  canRead = true;
  await page.getByTestId('archive-receipt-check').click();
  await entry(3).waitFor();
  await both(false);
  checks.push({check:'both controls wait for an unreadable receipt; verification sends no POST',visibleAfterCheck:3});

  await page.setViewportSize({width:1440,height:900});
  await page.evaluate(() => window.qaBackendStatus(false));
  await desktopRecovery.waitFor();
  await both(true);
  assert(await entry(3).isVisible() && writes.length === 2,'Offline UI replaced the saved view or retried a write');
  await page.evaluate(() => window.qaBackendStatus(true));
  await desktopRecovery.waitFor({state:'hidden'});
  await both(false);
  assert(await entry(3).isVisible() && writes.length === 2,'Reconnection changed the cursor');
  checks.push({check:'both controls honor desktop status events against the real read API',width:1440});

  const total = baseline.war_state.history_replay.total;
  assert(total >= 4 && total <= 20,'Expected the short completion fixture');
  for (let turn = 2; turn < total - 1; turn++)
    assert((await page.request.post(path + '/next',{data:{expected_turn:turn}})).ok(),'Could not reach the last source entry');
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(total).waitFor();
  await openControls();
  await both(true);
  assert((await page.getByRole('button',{name:'固定史料已读完',exact:true}).innerText()).includes('已读完') &&
    (await drawerNext.innerText()) === '已读完',
    'Completed archive does not explain disabled advance');
  await page.getByTestId('top-layers').click();
  assert(await page.getByTestId('top-panel').isVisible(),'Reader lost the map controls');
  await page.getByTestId('analysis-tab-history').click();
  await page.getByTestId('history-replay').waitFor();
  assert((await pinned()).turn_count === total - 1 && writes.length === 2,'Read-only tools changed a completed archive');
  assert(errors.length === 0,errors.join('\n'));
  checks.push({check:'completion disables both advances but leaves sources and layers available',finalEntry:total,browserPosts:writes.length});
  return {checks,uncaughtErrors:errors.length};
}
