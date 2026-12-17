// Fixed-source archive search and roster citation reads, no model or simulator.
async page => {
  const api = 'http://127.0.0.1:18788', origin = 'http://127.0.0.1:15174';
  const url = origin + '/?backend=' + api;
  const baseline = page.url() === url + '&baseline=1';
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  assert(baseline || page.url() === url, 'Open the isolated archive citation QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Use the fixed reader with native runtime disabled');
  const created = await page.request.post(api + '/api/sessions',{data:{
    scenario:'课堂史料出处测试',battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
    product_mode:'analysis',simulation_mode:'replay',history_source_only:true,historical_source_version:'1.2.4',
  }});
  assert(created.ok(), 'Could not create archival fixture');
  const {session_id:id} = await created.json();
  const path = api + '/api/sessions/' + id;
  const init = await page.request.post(path + '/init');
  assert(init.ok(), 'Could not initialize archival fixture');
  const original = (await init.json()).archive_identity;
  const portable = await (await page.request.get(path + '/export')).json();
  const replace = async () => {
    assert((await page.request.delete(path)).ok(), 'Could not remove original fixture');
    assert((await page.request.post(api + '/api/sessions/import',{data:{export:portable}})).ok(),
      'Could not reimport the identical file');
    return (await (await page.request.get(path)).json()).archive_identity;
  };
  const writes = [], errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  await page.route(path + '/progress', route => route.fulfill({status:200,json:{active:false,progress:{}},
    headers:{'access-control-allow-origin':origin}}));
  const workbench = page.getByTestId('map-workbench');
  const notice = page.getByTestId('archive-was-replaced');
  const history = page.getByTestId('history-replay');
  const search = history.getByText('查找史料条目',{exact:true});
  const event = history.getByRole('button',{name:'查看第 3 条史料',exact:true});
  const eventPath = path + '/history-events/2?';
  const indexPath = path + '/history-review-sources?';
  const parentPath = path + '/history-parent-reviews?';
  const sent = (response, prefix) => response.url().startsWith(prefix) && response.request().method()==='GET';
  const open = async () => {
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="' + id + '"]').getByRole('button',{name:/打开战局/}).click();
    await workbench.waitFor();
  };
  const openHistory = async () => {
    if (!await history.isVisible()) await page.getByTestId('analysis-tab-history').click();
    await history.waitFor();
  };
  await page.reload({waitUntil:'domcontentloaded'});
  await open();
  await openHistory();
  await search.click();
  await event.waitFor();
  const second = await replace();
  assert(second.dataset_hash===original.dataset_hash && second.instance!==original.instance,
    'The same file should receive a new registration');
  const [preview] = await Promise.all([page.waitForResponse(r => sent(r,eventPath)),event.click()]);
  if (baseline) {
    await history.getByTestId('archival-preview-heading').waitFor();
    return {oldRegistrationPreviewOpened:true,http:preview.status()};
  }
  assert(preview.status()===409 && preview.url().includes('expected_archive_instance=' + original.instance),
    'The stale preview did not carry the registration of its open archive');
  await notice.waitFor();
  assert(!await workbench.isVisible(), 'Obsolete preview left the workspace open');

  await open();
  await openHistory();
  const third = await replace();
  await page.route(address => String(address).startsWith(indexPath),async route => {
    const response = await route.fetch({url:indexPath + 'dataset_hash=' + third.dataset_hash});
    await route.fulfill({response});
  },{times:1});
  const [index] = await Promise.all([page.waitForResponse(r => sent(r,indexPath)),search.click()]);
  assert(index.ok() && (await index.json()).archive_identity.instance === third.instance &&
    index.url().includes('expected_archive_instance=' + second.instance), 'Proxy did not deliver the replacement index');
  await notice.waitFor();
  assert(!await workbench.isVisible(), 'Renderer accepted the replacement index from the proxy');

  await open();
  let capture, release, finish;
  const started = new Promise(resolve => { capture = resolve; });
  const latch = new Promise(resolve => { release = resolve; });
  const done = new Promise(resolve => { finish = resolve; });
  await page.route(address => String(address).startsWith(parentPath),async route => {
    try {
      const response = await route.fetch();
      capture(response.status());
      await latch;
      try { await route.fulfill({response}); } catch { /* The timed-out request may have been aborted. */ }
    } catch { capture(0); } finally { finish(); }
  },{times:1});
  const begun = Date.now();
  await page.getByTestId('analysis-tab-roster').click();
  const loading = page.getByText('正在读取本版名单出处复核…',{exact:true});
  const unavailable = page.getByTestId('parent-review-unavailable');
  try {
    assert(await started===200, 'Could not hold the live roster citation response');
    await loading.waitFor();
    await unavailable.waitFor({timeout:12500});
  } finally { release(); await done; }
  const elapsed = Date.now()-begun;
  assert(await unavailable.isVisible() && !await loading.isVisible(), 'Late reviews replaced the timeout state');
  await page.getByTestId('historical-roster-counts').waitFor();
  const [retried] = await Promise.all([page.waitForResponse(r => sent(r,parentPath)),
    unavailable.getByRole('button',{name:'重试名单出处复核',exact:true}).click()]);
  assert(retried.ok() && retried.url().includes('expected_archive_instance=' + third.instance),
    'Retry did not read the current archive registration');
  await loading.waitFor({state:'hidden'});
  const current = (await (await page.request.get(path)).json());
  assert(current.turn_count===0 && !writes.length && !errors.length,
    'Read retry wrote to the archive or caused an uncaught browser error');
  await openHistory();
  if (!await event.isVisible()) await search.click();
  await event.click();
  await history.getByTestId('archival-preview-heading').waitFor();
  const fourth = await replace();
  const positionPath = path + '/history-position?';
  await page.route(address => String(address).startsWith(positionPath),async route => {
    const response = await route.fetch({url:positionPath + 'dataset_hash=' + fourth.dataset_hash});
    await route.fulfill({response});
  },{times:1});
  const [position] = await Promise.all([page.waitForResponse(r => sent(r,positionPath)),
    history.getByRole('button',{name:'返回已保存位置',exact:true}).click()]);
  assert(position.ok() && (await position.json()).archive_identity.instance===fourth.instance,
    'Proxy did not return the replacement’s reading position');
  await notice.waitFor();
  assert(!await workbench.isVisible() && !writes.length && !errors.length,
    'Returning from preview applied the replacement cursor');
  return {sameFilePreviewBlocked:true, wrongProxyIndexBlocked:true, wrongProxyPositionBlocked:true, reviewTimeoutMs:elapsed,
    reviewRetrySucceeded:true, untouchedArchive:true, uncaughtErrors:errors.length};
}
