// Run against the isolated fixed-reader fixture on port 18754. No model calls.
async page => {
  const backend = 'http://127.0.0.1:18754';
  const origin = 'http://127.0.0.1:15174';
  const ui = origin + '/?backend=' + backend;
  if (page.url() !== ui) throw Error('Open the dedicated archive-receipt QA page first');
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  const next = page.getByRole('button', {name:'推进下一史料事件', exact:true});
  const entry = n => page.locator('.workspace-clock b').getByText('史料事件 ' + n,{exact:true});
  const check = page.getByTestId('archive-receipt-check');
  const stopWait = page.getByTestId('archive-receipt-stop');
  const recovery = page.getByTestId('archive-receipt-recovery');
  const notice = text => page.getByRole('alert').filter({hasText:text});
  const checks = [], errors = [], posted = [];
  page.on('pageerror', err => errors.push(err.message));
  page.on('request', request => {
    if (request.url().startsWith(backend + '/api/') && request.method() === 'POST')
      posted.push({url:request.url(),turn:request.postDataJSON()?.expected_turn});
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const responses = (url, method, status) => page.waitForResponse(r =>
    r.request().method() === method && r.url().split('?')[0] === url && (status === undefined || r.status() === status));
  const reads = async url => (await (await page.request.get(url)).json());
  const wasPosted = (path, expected) => posted.filter(p => p.url === path + '/next' && p.turn === expected).length;
  const setWidth = width => page.setViewportSize({width,height:900});
  const serviceFault = (route,status=503) => route.fulfill({status,json:{detail:'QA transport fault'},headers:{'access-control-allow-origin':origin}});
  const enableAdvance = () => page.waitForFunction(() => {
    const button = document.querySelector('.workspace-quick-actions .advance-button');
    return button && !button.disabled;
  });
  async function fixture(label) {
    const response = await page.request.post(backend + '/api/sessions',{data:{scenario:label,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09', product_mode:'analysis', simulation_mode:'replay',
      historical_source_version:'1.2.4',history_source_only:true}});
    assert(response.ok(), 'Unable to create source fixture');
    const {session_id:sid} = await response.json();
    const path = backend + '/api/sessions/' + sid;
    assert((await page.request.post(path + '/init')).ok(), 'Unable to initialize source fixture');
    if (await next.isVisible()) {
      await page.getByTestId('top-controls').click();
      await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    } else await page.reload({waitUntil:'domcontentloaded'});
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+sid+'"]').getByRole('button',{name:/打开战局/}).click();
    await entry(1).waitFor();
    await page.waitForFunction(id => localStorage.getItem('gentactix-session')===id,sid);
    await enableAdvance();
    return {sid,path};
  }

  await setWidth(390);
  const saved = await fixture('翻页回执验收 · 成功回执延迟');
  let release, resolveOriginal, resolveHandler;
  const gate = new Promise(resolve => {release = resolve;});
  const original = new Promise(resolve => {resolveOriginal = resolve;});
  const handlerDone = new Promise(resolve => {resolveHandler = resolve;});
  await page.route(saved.path + '/next', async route => {
    try {
      const reply = await route.fetch();
      resolveOriginal(reply.status());
      await gate;
      try { await route.fulfill({response:reply}); } catch { /* The browser may already have dropped the old receipt. */ }
    } finally {resolveHandler();}
  }, {times:1});
  const sentAt = Date.now();
  try {
    await next.click();
    assert(await original === 200 && (await reads(saved.path)).turn_count === 1, 'Real write was not captured');
    await entry(2).waitFor({timeout:15000});
    await enableAdvance();
    await notice('已同步到存档第 2 条。没有自动重试翻页。').waitFor();
    assert(wasPosted(saved.path,0) === 1 && (await reads(saved.path)).turn_count === 1, 'Lost receipt repeated the write');
    assert(!await page.getByTestId('operation-progress').isVisible(), 'The browser claimed an operation outcome it did not receive');
    checks.push({check:'committed but reply held through real client timeout',width:390,persistedEntry:2,
      recoveryMs:Date.now()-sentAt,browserPosts:1});
  } finally { release(); await handlerDone; }
  await entry(2).waitFor();
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(2).waitFor();
  assert((await reads(saved.path)).turn_count === 1, 'Late reply or reload changed stored position');

  await setWidth(1440);
  const dropped = await fixture('翻页回执验收 · 请求未到达');
  await page.route(dropped.path + '/next', route => route.abort(), {times:1});
  await next.click();
  await notice('目前仍保存于第 1 条。没有自动重试').waitFor();
  await enableAdvance();
  assert(await entry(1).isVisible() && (await reads(dropped.path)).turn_count === 0 && wasPosted(dropped.path,0) === 1,
    'An unsent request changed the position or was retried without consent');
  await Promise.all([responses(dropped.path + '/next','POST',200), next.click()]);
  await entry(2).waitFor();
  assert(wasPosted(dropped.path,0) === 2 && (await reads(dropped.path)).turn_count === 1,'Explicit retry did not commit exactly once');
  checks.push({check:'request never reached backend, user advances after a read-only check',width:1440,storedBeforeRetry:1,storedAfterRetry:2});

  const waiting = await fixture('翻页回执验收 · 检查点正在提交');
  const control = backend + '/__qa/archive-hold/' + waiting.sid;
  assert((await page.request.post(control)).ok(), 'Could not pause the test checkpoint');
  try {
    await next.click();
    await stopWait.waitFor();
    assert((await reads(waiting.path + '/progress')).active && await next.isDisabled() && await entry(1).isVisible(),
      'The action gate was released while a real request was still active');
    assert(wasPosted(waiting.path,0) === 1 && (await reads(waiting.path)).turn_count === 0,'Pending request was sent twice');
  } finally { await page.request.delete(control); }
  await entry(2).waitFor();
  await notice('已同步到存档第 2 条。没有自动重试翻页。').waitFor();
  await enableAdvance();
  assert(wasPosted(waiting.path,0) === 1 && (await reads(waiting.path)).turn_count === 1,'No correct read after the real commit');
  checks.push({check:'actual active checkpoint remains gated after client timeout',persistedEntry:2,browserPosts:1});

  await setWidth(390);
  const unreadable = await fixture('翻页回执验收 · 暂时无法读回');
  let readMode = 'live';
  await page.route(url => url.origin + url.pathname === unreadable.path, async route => {
    if (readMode === 'offline') return serviceFault(route);
    if (readMode === 'mismatch') {
      const real = await route.fetch();
      const json = await real.json();
      json.war_state.history_replay.dataset_hash = 'f'.repeat(64);
      return route.fulfill({response:real,json});
    }
    return route.continue();
  });
  await page.route(unreadable.path + '/progress', route => readMode === 'offline' ? serviceFault(route) : route.continue());
  await page.route(unreadable.path + '/next', async route => {
    const reply = await route.fetch();
    assert(reply.status() === 200,'Fixture did not write before the proxy failed');
    readMode = 'offline';
    await serviceFault(route,404);
  }, {times:1});
  await next.click();
  await recovery.waitFor();
  assert(await next.isDisabled() && await entry(1).isVisible() && (await reads(unreadable.path)).turn_count === 1,
    'Unverifiable state was displayed as a committed success');
  readMode = 'mismatch';
  await Promise.all([responses(unreadable.path,'GET',200), check.click()]);
  await page.waitForFunction(() => !document.querySelector('[data-testid=archive-receipt-check]')?.disabled);
  assert(await recovery.isVisible() && await next.isDisabled() && await entry(1).isVisible(),'Applied a response for the wrong archive');
  readMode = 'live';
  await check.focus();
  await check.press('Enter');
  await entry(2).waitFor();
  await recovery.waitFor({state:'hidden'});
  await page.waitForFunction(() => document.activeElement?.classList.contains('advance-button'));
  assert(wasPosted(unreadable.path,0) === 1 && (await reads(unreadable.path)).turn_count === 1,'Explicit verification wrote another turn');
  checks.push({check:'untyped proxy 404 after commit, unreadable recovery, mismatched archive and keyboard recheck',
    width:390,persistedEntry:2,focusReturned:true,browserPosts:1});

  assert(errors.length === 0, errors.join('\n'));
  assert(posted.length === 5 && posted.every(r => r.url.endsWith('/next')), 'Unexpected automatic writes');
  return {checks,uncaughtErrors:errors.length};
}
