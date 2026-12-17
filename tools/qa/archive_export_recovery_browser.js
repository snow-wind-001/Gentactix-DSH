// Run against the isolated archive-export fixture on port 18756.
async page => {
  const backend = 'http://127.0.0.1:18756', origin = 'http://127.0.0.1:15174';
  const config = await page.evaluate(() => ({origin:location.origin, backend:new URLSearchParams(location.search).get('backend'),
    idle:new URLSearchParams(location.search).get('case') === 'idle'}));
  if (config.origin !== origin || config.backend !== backend) throw Error('Use the isolated export QA page');
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  const checks = [], errors = [], downloads = [], writes = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('download', download => downloads.push(download.suggestedFilename()));
  page.on('request', request => {
    if (request.url().startsWith(backend + '/api/') && ['POST','PUT','DELETE','PATCH'].includes(request.method()))
      writes.push(request.url().slice(backend.length));
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route => route.abort());
  const menu = page.getByRole('navigation',{name:'工作台菜单'});
  const compact = menu.getByRole('button',{name:'导出紧凑史料存档',exact:true});
  const expanded = menu.getByRole('button',{name:'展开 JSON（外部工具）',exact:true});
  const cancel = page.getByTestId('archive-export-cancel');
  const feedback = page.getByTestId('archive-export-feedback');
  const tools = page.getByTestId('top-controls');
  const entry = n => page.locator('.workspace-clock b').getByText('史料事件 ' + n,{exact:true});
  const openActions = async () => {if (!await menu.isVisible()) await tools.click();};
  const data = async fixture => (await (await page.request.get(fixture.path)).json());
  async function seed(scenario, advance) {
    const response = await page.request.post(backend + '/api/sessions', {data:{scenario,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',product_mode:'analysis',simulation_mode:'replay',
      historical_source_version:'1.2.4',history_source_only:true}});
    assert(response.ok(), 'Cannot create source fixture');
    const {session_id:sid} = await response.json();
    const path = backend + '/api/sessions/' + sid;
    assert((await page.request.post(path + '/init')).ok(), 'Cannot initialize source fixture');
    if (advance) assert((await page.request.post(path + '/next',{data:{expected_turn:0}})).ok(), 'Cannot advance source fixture');
    return {sid,path,isCompactExport:url => String(url).startsWith(path + '/export?compact=true&')};
  }
  async function open(fixture, position) {
    await page.evaluate(id => localStorage.setItem('gentactix-session',id),fixture.sid);
    await page.reload({waitUntil:'domcontentloaded'});
    await entry(position).waitFor();
    await openActions();
  }
  async function hold(fixture) {
    let captured, finish, release;
    const started = new Promise(resolve => { captured = resolve; });
    const done = new Promise(resolve => { finish = resolve; });
    const latch = new Promise(resolve => { release = resolve; });
    await page.route(fixture.isCompactExport,async route => {
      try {
        const response = await route.fetch();
        captured(response.status());
        await latch;
        try { await route.fulfill({response}); } catch { /* A subsequent session or cancellation owns the UI. */ }
      } finally {finish();}
    },{times:1});
    return {started,done,release};
  }

  await page.setViewportSize({width:390,height:844});
  const first = await seed('导出恢复 · 原档案', false);
  const second = config.idle ? null : await seed('导出恢复 · 当前档案',true);
  await open(first,1);
  if (config.idle) {
    const control = backend + '/__qa/export-hold/' + first.sid;
    assert((await page.request.post(control)).ok(), 'Cannot pause the real response body');
    try {
      const beginning = Date.now();
      const [header] = await Promise.all([
        page.waitForResponse(response => first.isCompactExport(response.url())), compact.click(),
      ]);
      assert(header.ok() && Number(await header.headerValue('content-length')) > 4096, 'Expected a successful, partially sent response');
      await cancel.waitFor();
      await feedback.getByText('导出超过 60 秒未收到数据，请重试。',{exact:true}).waitFor({timeout:72000});
      assert(await compact.isEnabled() && !downloads.length && (await data(first)).turn_count === 0,
        'Idle timeout downloaded a partial file, changed the archive or left export disabled');
      checks.push({check:'real 200 response stalls mid-body',observableMs:Date.now()-beginning,partialFiles:0});
    } finally { await page.request.delete(control); }
    const [complete] = await Promise.all([page.waitForEvent('download'),compact.click()]);
    assert(!await complete.failure() && downloads.length === 1, 'Explicit retry could not download after timeout');
    assert(errors.length === 0 && writes.length === 0, 'Timeout triggered an uncaught error or write');
    return {checks,successfulRetry:true,uncaughtErrors:errors.length,writes:writes.length};
  }

  const initial = await hold(first);
  await compact.click();
  try {
    assert(await initial.started === 200,'Real initial export was not captured');
    await cancel.waitFor();
    assert(await cancel.evaluate(el => {const r=el.getBoundingClientRect();return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight;}),
      'Cancel was clipped in the narrow workspace');
    await cancel.focus();
    await cancel.press('Enter');
    await feedback.getByText('已取消导出，未保存下载文件。',{exact:true}).waitFor();
    await page.waitForFunction(() => document.activeElement === document.querySelector('[data-testid=top-controls]'));
  } finally {initial.release(); await initial.done;}
  assert(await compact.isEnabled() && downloads.length === 0 && (await data(first)).turn_count === 0,'Cancel did not leave the original archive and export ready');
  checks.push({check:'keyboard cancel before the headers, narrow viewport',width:390,downloads:0,focusReturned:true});

  await page.setViewportSize({width:1440,height:900});
  const previous = await hold(first);
  await compact.click();
  try {
    assert(await previous.started === 200,'Real old archive response was not captured');
    await menu.getByRole('button',{name:'想定管理',exact:true}).click();
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="' + second.sid + '"]').getByRole('button',{name:/打开战局/}).click();
    await entry(2).waitFor();
    await openActions();
    await compact.waitFor();
    assert(await compact.isEnabled() && !await feedback.isVisible(),'Old pending export affected the new archive');
  } finally {previous.release(); await previous.done;}
  assert(downloads.length === 0 && await entry(2).isVisible(), 'Old export downloaded into the next archive');
  checks.push({check:'old response is ignored after a session switch',width:1440,downloads:0,newEntry:2});

  const bad = async (contentType,body,message) => {
    await page.route(second.isCompactExport,route => route.fulfill({status:200,contentType,body,
      headers:{'access-control-allow-origin':origin}}),{times:1});
    await compact.click();
    await feedback.getByText(message,{exact:false}).waitFor();
    assert(await compact.isEnabled() && downloads.length === 0 && await entry(2).isVisible(),'Invalid file was downloaded or blocked retry');
  };
  await bad('text/html','<!doctype html><title>Isolated gateway error</title>','服务器没有返回 JSON 存档');
  await bad('application/json','{"detail":"Isolated gateway error"}','服务器没有返回可识别的便携存档');
  await bad('application/json','{"format":"gentactix-session-v2","session":','服务器没有返回可识别的便携存档');
  checks.push({check:'200 HTML, error JSON and truncated portable envelope fail closed',invalidDownloads:0});

  const [portable] = await Promise.all([page.waitForEvent('download'),compact.click()]);
  assert(!await portable.failure() && portable.suggestedFilename().endsWith('_T1_compact.json'),'Could not download current compact file');
  const [plain] = await Promise.all([page.waitForEvent('download'),expanded.click()]);
  assert(!await plain.failure() && plain.suggestedFilename().endsWith('_T1.json'),'Could not download current expanded file');
  const before = await data(second);
  await menu.getByRole('button',{name:'导入战局',exact:true}).click();
  const dialog = page.getByRole('dialog',{name:'导入已保存战局'});
  await dialog.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(await portable.path());
  await dialog.getByTestId('import-replay-details').filter({hasText:'第 2 条'}).waitFor();
  await dialog.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
  const after = await data(second);
  assert(before.turn_count === after.turn_count && before.war_state.history_replay.dataset_hash === after.war_state.history_replay.dataset_hash,
    'Read and download did not preserve source identity');
  assert(writes.length === 1 && writes[0] === '/api/sessions/import/preview', 'Export or preview caused another write request');
  assert(errors.length === 0,errors.join('\n'));
  checks.push({check:'both export formats retry successfully and compact file previews the correct archive',downloaded:downloads.length,entry:2});
  return {checks,uncaughtErrors:errors.length};
}
