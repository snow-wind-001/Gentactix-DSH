// Isolated, fixed-source manual opening QA. The &baseline=1 mode measures the old hang.
async page => {
  const api = 'http://127.0.0.1:18776', origin = 'http://127.0.0.1:15174';
  const url = origin + '/?backend=' + api;
  const baseline = page.url() === url + '&baseline=1';
  const capture = await page.evaluate(() => new URLSearchParams(location.search).get('capture'));
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  assert(baseline || page.url() === url || (capture && page.url().startsWith(url + '&capture=')), 'Open the isolated manual-read QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Do not use a model or native runtime');
  const errors = [], writes = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const seed = async version => {
    const created = await page.request.post(api + '/api/sessions', {data:{
      scenario:'固定史料课堂档案', battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:version,
    }});
    assert(created.ok(), 'Cannot create a fixed archive');
    const {session_id:id} = await created.json();
    const path = api + '/api/sessions/' + id;
    assert((await page.request.post(path + '/init')).ok(), 'Cannot initialize a fixed archive');
    return {id,path};
  };
  const hold = async path => {
    let ready, release, finished;
    const started = new Promise(resolve => { ready = resolve; });
    const gate = new Promise(resolve => { release = resolve; });
    const done = new Promise(resolve => { finished = resolve; });
    await page.route(path, async route => {
      try {
        const response = await route.fetch();
        ready(response.status());
        await gate;
        try { await route.fulfill({response}); } catch { /* Cancelling must make old replies harmless. */ }
      } catch { ready(0); } finally { finished(); }
    }, {times:1});
    return {started,release,done};
  };
  const a = await seed('1.2.0'), b = await seed('1.2.4');
  const row = fixture => page.locator('[data-session-id="' + fixture.id + '"]');
  const open = fixture => row(fixture).getByRole('button',{name:/打开战局/});
  const launcher = () => page.getByRole('tab',{name:/已保存战局/}).click();
  const workbench = page.getByTestId('map-workbench');
  const pointer = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const cancel = page.getByTestId('manual-open-cancel');
  const feedback = page.getByTestId('manual-open-feedback');
  const returnToList = async () => {
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    await launcher();
  };
  await page.setViewportSize({width:390,height:844});
  await page.reload({waitUntil:'domcontentloaded'});
  await launcher();
  if (baseline) {
    const slow = await hold(a.path);
    await open(a).click();
    try {
      assert(await slow.started === 200, 'Cannot capture successful snapshot response');
      const t = Date.now();
      await page.evaluate(() => new Promise(resolve => setTimeout(resolve,16200)));
      return {heldMs:Date.now() - t, originalRowDisabled:await open(a).isDisabled(),
        otherRowDisabled:await open(b).isDisabled(), hasCancel:await cancel.isVisible(),
        hasError:await page.getByRole('alert').isVisible(), selected:await pointer()};
    } finally { slow.release(); await slow.done; }
  }

  const slow = await hold(a.path);
  await open(a).focus();
  await open(a).press('Enter');
  try {
    assert(await slow.started === 200, 'Cannot hold original read');
    await cancel.waitFor();
    await page.waitForFunction(() => document.activeElement === document.querySelector('[data-testid=manual-open-cancel]'));
    assert(await cancel.evaluate(el => {
      const box = el.getBoundingClientRect();
      return box.left >= 0 && box.right <= innerWidth;
    }), 'Cancel is off-screen at 390 pixels');
    if (capture) await page.screenshot({path:capture});
    await cancel.press('Enter');
    await feedback.filter({hasText:'已取消读取'}).waitFor();
    await open(a).waitFor();
    assert(await open(a).evaluate(el => el === document.activeElement) && await pointer() === null,
      'Keyboard cancel did not return focus or changed the selection');
    await open(b).click();
    await workbench.waitFor();
    assert(await pointer() === b.id, 'A subsequent choice did not reopen');
  } finally { slow.release(); await slow.done; }
  assert(await pointer() === b.id && await workbench.isVisible(), 'The cancelled reply replaced the new selection');

  await returnToList();
  const delayed = await hold(a.path);
  const startedAt = Date.now();
  await open(a).click();
  let observedMs;
  try {
    assert(await delayed.started === 200, 'Cannot hold the timeout response');
    await feedback.filter({hasText:'读取存档超时'}).waitFor({timeout:21000});
    observedMs = Date.now() - startedAt;
    assert(await open(a).isEnabled() && await open(b).isEnabled() && await pointer() === b.id,
      'The timed-out read blocked the list or changed the active archive');
    assert(await feedback.evaluate(el => el === document.activeElement && el.getAttribute('role') === 'alert'),
      'Timeout did not expose a focused error');
  } finally { delayed.release(); await delayed.done; }
  await open(a).click();
  await workbench.waitFor();
  assert(await pointer() === a.id, 'Explicit retry did not work');

  await returnToList();
  const saved = await (await page.request.get(b.path + '/export')).json();
  saved.session.id = a.id;
  await page.route(a.path + '/progress', route => route.fulfill({status:200,json:{active:false,progress:{}},
    headers:{'Access-Control-Allow-Origin':origin}}));
  assert((await page.request.delete(a.path)).ok(), 'Cannot remove the old archive fixture');
  assert((await page.request.post(api + '/api/sessions/import',{data:{export:saved}})).ok(), 'Cannot import replacement');
  await open(a).click();
  await feedback.filter({hasText:'存档已替换'}).waitFor();
  assert(!await workbench.isVisible() && !await page.getByRole('button',{name:'返回当前战局',exact:true}).count(),
    'A stale row still opened the old workspace or selected the replacement without consent');
  await row(a).getByText(/档案 1\.2\.4/).waitFor();
  await page.unroute(a.path + '/progress');
  await open(a).click();
  await workbench.waitFor();
  assert(await pointer() === a.id && !errors.length && !writes.length, 'Reopening generated an unexpected error or write');
  await returnToList();
  await page.route(b.path, route => route.fulfill({status:503,json:{detail:'QA transient read failure'},
    headers:{'Access-Control-Allow-Origin':origin}}), {times:1});
  await open(b).click();
  await feedback.filter({hasText:'暂时无法读取'}).waitFor();
  assert(await pointer() === a.id && await row(b).isVisible(), 'Temporary failure lost a saved read or changed the selection');
  assert((await page.request.delete(b.path)).ok(), 'Could not remove the independent fixture');
  await open(b).click();
  await feedback.filter({hasText:'此存档已不存在'}).waitFor();
  await row(b).waitFor({state:'detached'});
  assert(await pointer() === a.id && await row(a).isVisible(), 'Confirmed missing read affected the other archive');
  return {keyboardCancel:true, lateReadIgnored:true, timeoutMs:observedMs, explicitRetry:true,
    replacementRequiredNewSelection:true, transientPreserved:true, confirmedMissingRemovedRow:true,
    writes:writes.length, uncaughtErrors:errors.length};
}
