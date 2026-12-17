// Real API through the isolated revision-fault fixture, not a browser-mocked response.
async page => {
  const url = await page.evaluate(() => ({origin:location.origin, href:location.href,
    backend:new URLSearchParams(location.search).get('backend')}));
  const api = 'http://127.0.0.1:18762';
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  assert(url.origin === 'http://127.0.0.1:15174' && url.backend === api,
    'Open the isolated frontend and revision-fault fixture first.');
  const results = [];
  const errors = [];
  const writes = [];
  page.on('pageerror', error => errors.push(String(error)));
  page.on('request', req => {
    if (req.url().startsWith(api + '/api/') && !['GET','OPTIONS','HEAD'].includes(req.method()))
      writes.push(req.method() + ' ' + req.url().slice(api.length).split('?')[0]);
  });
  await page.route('**/*', route => {
    const requestUrl = route.request().url();
    return [api, url.origin].some(origin => requestUrl.startsWith(origin + '/')) ? route.continue() : route.abort();
  });

  const unavailable = page.getByTestId('backend-revision-unavailable');
  const changed = page.getByTestId('backend-revision-changed');
  const retry = page.getByRole('button', {name:'重新检查运行状态', exact:true});
  const header = page.locator('.connection-state');
  const setMode = async mode => {
    assert((await page.request.post(api + '/__qa/build-revision/' + mode)).ok(), 'Fixture mode failed: ' + mode);
    const reply = await page.request.get(api + '/api/health');
    assert(reply.ok(), 'Health HTTP error in mode ' + mode);
    const health = await reply.json();
    assert(health.status === 'ok' && health.build.revision_status === mode, 'Wrong health in mode ' + mode);
    return health;
  };
  const refreshHealth = () => Promise.all([page.waitForResponse(r => r.url() === api + '/api/health'), retry.click()]);
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

  try {
    const baseline = await setMode('current');
    assert(baseline.build.loaded_revision === baseline.build.disk_revision && baseline.build.restart_required === false,
      'Fixture must begin with a verified running revision');
    await page.evaluate(() => localStorage.removeItem('gentactix-session'));
    await page.setViewportSize({width:390,height:844});
    const degraded = await setMode('unavailable');
    assert(degraded.build.disk_revision === null && degraded.build.restart_required &&
      degraded.build.loaded_revision === baseline.build.loaded_revision && degraded.build.pid === baseline.build.pid,
      'Revision fault must preserve identity and fail closed for the deployment gate');
    assert(degraded.build.launch_id === baseline.build.launch_id, 'Revision fault changed the launch marker');
    await page.goto(url.href);
    await unavailable.waitFor();
    assert(await header.innerText() === '后端就绪' && !await changed.isVisible() && await fits(),
      'Launch UI incorrectly reports offline or an update, or overflows at 390px');
    assert(!(await page.getByTestId('launch-runtime-status').innerText()).includes('运行状态未知'),
      'A source-version fault should not conceal runtime availability');
    results.push('narrow cold launch remains connected with a distinct version warning');

    const search = page.getByRole('textbox', {name:'搜索战役'});
    await search.fill('第二次长沙');
    await page.locator('.battle-option').first().click();
    await page.getByRole('button', {name:'阅读固定史料', exact:true}).click();
    await page.locator('#replay-source-version').selectOption('1.2.4');
    const [creation] = await Promise.all([
      page.waitForResponse(r => r.url() === api + '/api/sessions/fixed-launch' && r.request().method() === 'POST'),
      page.getByTestId('launch-start').click()
    ]);
    assert(creation.ok() && (await creation.json()).settings.history_source_only,
      'Could not open fixed archival reader during degraded version check');
    await page.getByTestId('map-workbench').waitFor();
    const id = await page.evaluate(() => localStorage.getItem('gentactix-session'));
    assert(id, 'Launch did not remember the archive id');
    const details = page.getByTestId('archive-reader-details');
    await page.getByTestId('left-toggle').click();
    await details.getByTestId('backend-revision-unavailable').waitFor();
    assert(await details.getByTestId('archive-reader-edition').innerText() === '1.2.4' && await fits(),
      'Wrong archive edition or horizontal overflow after opening');
    const readPosition = await details.getByTestId('archive-reader-position').innerText();
    const launchWrites = ['POST /api/sessions/fixed-launch'];
    assert(JSON.stringify(writes) === JSON.stringify(launchWrites), 'Unexpected write during archive initialization');
    results.push('archive creation and narrow reader work during source-version failure');

    await page.reload();
    await page.getByTestId('map-workbench').waitFor();
    if (!await details.isVisible()) await page.getByTestId('left-toggle').click();
    await details.getByTestId('backend-revision-unavailable').waitFor();
    assert(await details.getByTestId('archive-reader-position').innerText() === readPosition &&
      await page.evaluate(() => localStorage.getItem('gentactix-session')) === id,
      'Reload lost the archive id or reading position');
    assert(JSON.stringify(writes) === JSON.stringify(launchWrites), 'Restore replayed a write');
    results.push('reload preserves archive identity and position without a repeated write');

    await page.setViewportSize({width:1440,height:900});
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    await unavailable.waitFor();
    assert(await fits(), 'Launch overflows at 1440px');
    const replacement = await setMode('changed');
    assert(replacement.build.disk_revision !== replacement.build.loaded_revision &&
      replacement.build.loaded_revision === baseline.build.loaded_revision &&
      replacement.build.restart_required === true, 'Real change was not verified');
    await refreshHealth();
    await changed.waitFor();
    assert(!await unavailable.isVisible() && await changed.getAttribute('role') === 'alert',
      'Confirmed change must replace the advisory with an alert');
    await setMode('current');
    await refreshHealth();
    await changed.waitFor({state:'hidden'});
    assert(!await unavailable.isVisible() && await header.innerText() === '后端就绪',
      'Recovered version did not clear the notice');
    results.push('wide launch distinguishes confirmed update and clears warning after recovery');
    assert(errors.length === 0, errors.join('; '));
    return {checks:results, pageErrors:errors, writes};
  } finally {
    await page.request.post(api + '/__qa/build-revision/current');
  }
}
