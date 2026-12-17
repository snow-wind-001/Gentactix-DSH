// Same frontend origin, two isolated loopback archives. No model or native runtime.
async page => {
  const origin = 'http://127.0.0.1:15174';
  const a = 'http://127.0.0.1:18780', b = 'http://127.0.0.1:18782';
  const options = await page.evaluate(() => Object.fromEntries(new URLSearchParams(location.search)));
  const baseline = options.case === 'baseline', fallback = options.case === 'fallback', legacy = options.case === 'legacy';
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  assert(options.backend === a && page.url().startsWith(origin), 'Open QA frontend against the first isolated API');
  const url = backend => origin + '/?backend=' + backend + (options.case ? '&case=' + options.case : '');
  if (fallback) await page.addInitScript(() => Object.defineProperty(window,'indexedDB',{
    get() { throw Error('IndexedDB unavailable in this isolated QA case'); },
  }));
  const reads = [], writes = [], errors = [];
  page.on('request', request => {
    if (![a,b].some(base => request.url().startsWith(base + '/api/'))) return;
    if (request.method() === 'GET') reads.push(request.url());
    else if (request.method() !== 'OPTIONS') writes.push(request.url());
  });
  page.on('pageerror', error => errors.push(error.message));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const seed = async (api, version) => {
    const health = await (await page.request.get(api + '/api/health')).json();
    assert(health.runtime?.enabled === false && !health.harness_started, 'Use real isolated fixed-reader APIs');
    const created = await page.request.post(api + '/api/sessions',{data:{
      scenario:'课堂固定史料 ' + version, battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis',simulation_mode:'replay',history_source_only:true,historical_source_version:version,
    }});
    assert(created.ok(), 'Cannot create fixed archive fixture');
    const {session_id:id} = await created.json();
    const path = api + '/api/sessions/' + id;
    assert((await page.request.post(path + '/init')).ok(), 'Cannot initialize fixed archive fixture');
    return {id,path};
  };
  const first = await seed(a,'1.2.0'), second = await seed(b,'1.2.4');
  const portable = await (await page.request.get(second.path + '/export')).json();
  portable.session.id = first.id;
  const sharedPath = b + '/api/sessions/' + first.id;
  assert((await page.request.post(b + '/api/sessions/import',{data:{export:portable}})).ok(), 'Cannot register the shared ID');
  const workbench = page.getByTestId('map-workbench');
  const option = page.locator('.battle-option').first();
  const open = async id => {
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="' + id + '"]').getByRole('button',{name:/打开战局/}).click();
    await workbench.waitFor();
  };
  const edition = version => page.getByTestId('archive-reader-edition').filter({hasText:version}).waitFor({state:'attached'});
  await page.goto(url(a),{waitUntil:'domcontentloaded'});
  if (legacy) {
    await option.waitFor();
    await page.evaluate(id => localStorage.setItem('gentactix-session',id), first.id);
    await page.reload({waitUntil:'domcontentloaded'});
    await workbench.waitFor();
    await edition('1.2.0');
    const saved = await page.evaluate(backend => ({
      marker:JSON.parse(localStorage.getItem('gentactix-session-binding:' + backend)),
      owner:localStorage.getItem('gentactix-session-backend'),
    }), a);
    const selection = saved.marker?.selection ?? saved.marker;
    assert(saved.owner === a && selection.id === first.id && selection.archiveIdentity?.instance,
      'Legacy selection did not acquire its archive registration and backend address');
    await page.goto(url(b),{waitUntil:'domcontentloaded'});
    await option.waitFor();
    assert(!reads.includes(sharedPath) && !await workbench.isVisible() && !writes.length && !errors.length,
      'Legacy migration opened the archive in a different backend, or caused a write or error');
    return {legacyIdMigrated:true, firstVisitStayedInCatalog:true, pageWrites:writes.length};
  }
  await open(first.id);
  await edition('1.2.0');
  if (fallback) {
    // Simulate an upgrade from the previous release with a scoped archive
    // binding, but no owner on the global compatibility id.
    await page.evaluate(() => localStorage.removeItem('gentactix-session-backend'));
  }

  if (baseline) {
    const speculative = page.waitForResponse(response => response.url() === sharedPath);
    await page.goto(url(b),{waitUntil:'domcontentloaded'});
    assert((await speculative).ok(), 'Baseline did not fetch the other API’s unrelated archive');
    await workbench.waitFor();
    await edition('1.2.4');
    return {openedUnselectedOnOtherBackend:true, edition:'1.2.4'};
  }

  const started = reads.length;
  await page.goto(url(b),{waitUntil:'domcontentloaded'});
  await option.waitFor();
  assert(!await workbench.isVisible() && !reads.slice(started).includes(sharedPath),
    'The first visit read or opened an archive selected in the other backend');
  await open(second.id);
  await edition('1.2.4');

  await page.goto(url(a),{waitUntil:'domcontentloaded'});
  await workbench.waitFor();
  await edition('1.2.0');
  await page.goto(url(b),{waitUntil:'domcontentloaded'});
  await workbench.waitFor();
  await edition('1.2.4');
  const restored = await page.evaluate(() => localStorage.getItem('gentactix-session'));
  assert(restored === second.id, 'Second backend did not resume its own explicit choice');
  await page.route(second.path + '/progress', route => route.fulfill({status:200,
    json:{active:false,progress:{}},headers:{'access-control-allow-origin':origin}}));
  assert((await page.request.delete(second.path)).ok(), 'Cannot remove the second backend’s selected test archive');
  const removed = page.waitForResponse(response => response.url() === second.path && response.status() === 404);
  await page.reload({waitUntil:'domcontentloaded'});
  assert((await (await removed).json()).detail.code === 'saved_session_missing', 'Expected confirmed missing archive');
  await page.waitForFunction(() => localStorage.getItem('gentactix-session') === null);

  await page.goto(url(a),{waitUntil:'domcontentloaded'});
  await workbench.waitFor();
  await edition('1.2.0');
  const recheck = reads.length;
  await page.goto(url(b),{waitUntil:'domcontentloaded'});
  await option.waitFor();
  assert(!await workbench.isVisible() && !reads.slice(recheck).some(path => path === sharedPath || path === second.path),
    'Confirmed absence did not persist, or clearing one backend affected the other');
  assert(!writes.length && !errors.length, 'Read-only restoration produced a browser write or error');
  return {firstVisitStayedInCatalog:true, ownSelectionsRestored:true, deletionClearedOnlyOne:true,
    indexedDBUnavailable:fallback, pageWrites:writes.length, uncaughtErrors:errors.length};
}
