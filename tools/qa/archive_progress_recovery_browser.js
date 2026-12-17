// Use the isolated fixed-reader fixture backend on 18752 and the built UI on 15174.
async page => {
  const backend = 'http://127.0.0.1:18752';
  const origin = 'http://127.0.0.1:15174';
  const ui = origin + '/?backend=' + backend;
  if (page.url() !== ui) throw Error('Open the dedicated progress QA page first');
  const assert = (condition, message) => { if (!condition) throw Error(message); };
  const archive = sid => backend + '/api/sessions/' + sid;
  const entry = n => page.locator('.workspace-clock').getByText('史料事件 ' + n, {exact:true});
  const advance = page.getByRole('button', {name:'推进下一史料事件', exact:true});
  const cancel = page.locator('.workspace-quick-actions button').filter({hasText:/^取消(中)?$/});
  const offline = page.getByTestId('operation-status-offline');
  const errors = [], writes = [], checks = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(backend + '/api/') && ['POST','DELETE','PUT','PATCH'].includes(request.method()))
      writes.push(request.url().slice(backend.length));
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  async function fixture(label) {
    const response = await page.request.post(backend + '/api/sessions', {data:{scenario:label,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09', product_mode:'analysis',
      simulation_mode:'replay', historical_source_version:'1.2.4', history_source_only:true}});
    assert(response.ok(), 'Could not create source fixture');
    const {session_id:sid} = await response.json();
    assert((await page.request.post(archive(sid) + '/init')).ok(), 'Could not initialize source fixture');
    return sid;
  }
  const failStatus = route => route.fulfill({status:503, json:{detail:'QA status fault'},
    headers:{'access-control-allow-origin':origin}});
  const waitForAdvance = enabled => page.waitForFunction(value => {
    const button = document.querySelector('.workspace-quick-actions .advance-button');
    return button && button.disabled === !value;
  }, enabled);
  async function selectSaved(sid) {
    if (await advance.isVisible()) {
      await page.getByTestId('top-controls').click();
      await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    } else await page.reload({waitUntil:'domcontentloaded'});
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+sid+'"]').getByRole('button',{name:/打开战局/}).click();
    await entry(1).waitFor();
    await waitForAdvance(true);
    await page.waitForFunction(id => localStorage.getItem('gentactix-session')===id,sid);
  }
  const waitForCancel = enabled => page.waitForFunction(value => {
    const button = [...document.querySelectorAll('.workspace-quick-actions button')].find(b => /^取消(中)?$/.test(b.textContent.trim()));
    return button && button.disabled === !value;
  }, enabled);
  const turn = async sid => (await (await page.request.get(archive(sid))).json()).turn_count;
  const active = async sid => (await (await page.request.get(archive(sid) + '/progress')).json()).active;
  const onscreen = selector => page.locator(selector).evaluate(element => {
    const box = element.getBoundingClientRect();
    return box.width > 0 && box.left >= 0 && box.right <= innerWidth;
  });

  await page.setViewportSize({width:390,height:844});
  const idle = await fixture('进度恢复验收 · 无后台任务');
  const idlePath = archive(idle);
  await selectSaved(idle);
  let failedPolls = 0;
  const unavailable = route => { failedPolls++; return failStatus(route); };
  await page.route(idlePath + '/progress', unavailable);
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(1).waitFor();
  await offline.waitFor();
  await waitForAdvance(true);
  assert(await onscreen('[data-testid="operation-status-offline"]') && await onscreen('.workspace-quick-actions .advance-button'),
    'Narrow header clipped the unavailable status or advance action');
  assert(!await active(idle) && await turn(idle) === 0 && writes.length === 0 && await cancel.count() === 0,
    'A missing status was mistaken for an active operation or triggered a write');

  assert((await page.request.post(idlePath + '/next', {data:{expected_turn:0}})).ok(), 'Second reader could not save entry 2');
  const clickAdvance = async expected => {
    const [reply] = await Promise.all([
      page.waitForResponse(r => r.url() === idlePath + '/next' && r.request().method() === 'POST'), advance.click(),
    ]);
    assert(reply.request().postDataJSON().expected_turn === expected, 'Incorrect archive cursor precondition');
    return reply;
  };
  assert((await clickAdvance(0)).status() === 409, 'Stale browser passed the cursor precondition');
  await entry(2).waitFor();
  assert(await turn(idle) === 1, 'Stale request silently advanced past the new position');
  assert((await clickAdvance(1)).ok(), 'Explicit follow-up did not advance while only progress was down');
  await entry(3).waitFor();
  assert(await offline.isVisible() && await turn(idle) === 2 && failedPolls > 0,
    'Progress failure was mistaken for a cursor failure or was hidden');
  await page.unroute(idlePath + '/progress', unavailable);
  await offline.waitFor({state:'hidden'});
  checks.push({check:'progress 503, stale revision, explicit advance, reconnection', width:390, finalEntry:3,
    noAdditionalWritesBeforeClick:true, layoutFits:true, failedPolls});

  const hung = await fixture('进度恢复验收 · 无响应');
  await selectSaved(hung);
  let enteredHold, releaseHold;
  const routeEntered = new Promise(resolve => { enteredHold = resolve; });
  const held = new Promise(resolve => { releaseHold = resolve; });
  const holdStatus = async route => {
    enteredHold(); await held;
    try { await route.abort(); } catch { /* Request may have already timed out. */ }
  };
  await page.route(archive(hung) + '/progress', holdStatus);
  const timeoutStarted = Date.now();
  try {
    await page.reload({waitUntil:'domcontentloaded'});
    await routeEntered;
    await entry(1).waitFor();
    assert(await advance.isDisabled(), 'Expected a bounded initial confirmation');
    await offline.waitFor({timeout:8000});
    await waitForAdvance(true);
    assert(await turn(hung) === 0 && writes.length === 2, 'Timeout triggered a write');
    checks.push({check:'no response releases the initial read gate', recoveredAfterMs:Date.now()-timeoutStarted});
  } finally {
    releaseHold();
    await page.unroute(archive(hung) + '/progress', holdStatus);
  }

  await page.setViewportSize({width:1440,height:900});
  const running = await fixture('进度恢复验收 · 已知后台任务');
  await selectSaved(running);
  const control = backend + '/__qa/archive-hold/' + running;
  assert((await page.request.post(control)).ok(), 'Cannot hold the active fixture');
  let isolated = false;
  const interrupted = route => isolated ? failStatus(route) : route.continue();
  await page.route(archive(running) + '/progress', interrupted);
  let external;
  try {
    external = page.request.post(archive(running) + '/next', {data:{expected_turn:0}});
    await page.reload({waitUntil:'domcontentloaded'});
    await entry(1).waitFor();
    await page.getByTestId('archive-receipt-stop').waitFor();
    await waitForCancel(true);
    assert(await active(running) && await advance.isDisabled(), 'Known operation not gated');
    isolated = true;
    await offline.waitFor();
    await waitForCancel(false);
    assert(await advance.isDisabled() && await active(running) && await turn(running) === 0,
      'A confirmed operation was released during a status outage');
    isolated = false;
    await offline.waitFor({state:'hidden'});
    await waitForCancel(true);
  } finally {
    await page.request.delete(control);
    if (external) assert((await external).ok(), 'Original held advance did not commit');
  }
  await entry(2).waitFor();
  await waitForAdvance(true);
  assert(await turn(running) === 1 && writes.length === 2, 'Reconnect retried or lost the original write');
  checks.push({check:'confirmed operation stays gated and recovers its receipt', width:1440,
    finalEntry:2, additionalWrites:0});
  assert(errors.length === 0, errors.join('\n'));
  return {checks, uncaughtErrors:errors.length};
}
