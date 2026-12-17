// Run on the dedicated loopback UI and API described in tools/qa/README.md.
async page => {
  const backend = 'http://127.0.0.1:18750';
  const origin = 'http://127.0.0.1:15174';
  const ui = origin + '/?backend=' + backend;
  if (page.url() !== ui) throw Error('Open the dedicated startup QA page first');
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  const archive = id => backend + '/api/sessions/' + id;
  const listing = backend + '/api/sessions';
  const catalog = backend + '/api/battles';
  const workspace = page.getByTestId('map-workbench');
  const recentTab = page.getByRole('tab', {name:/已保存战局/});
  const row = id => page.locator('.saved-battle[data-session-id="' + id + '"]');
  const entry = n => page.locator('.workspace-clock').getByText('史料事件 ' + n, {exact:true});
  const getPointer = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const setPointer = id => page.evaluate(({id,backend}) => new Promise((resolve,reject) => {
    // Seed a legacy, unversioned selection in both mirrors.
    localStorage.removeItem('gentactix-session-binding:' + backend);
    localStorage.setItem('gentactix-session',id);
    const open = indexedDB.open('gentactix-web-resume',1);
    open.onupgradeneeded = () => open.result.createObjectStore('active');
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result;
      const write = db.transaction('active','readwrite');
      write.objectStore('active').put(id,backend);
      write.oncomplete = () => { db.close(); resolve(); };
      write.onabort = () => { db.close(); reject(write.error); };
    };
  }), {id,backend});
  const removePointer = () => page.evaluate(() => localStorage.removeItem('gentactix-session'));
  const writes = [], pageErrors = [], results = [];
  const corrupt = 'daa000000bad';
  const corruptResponse = await page.request.get(archive(corrupt));
  assert(corruptResponse.status() === 409, 'Expected disk-only startup fixture, check docs');
  page.on('pageerror', error => pageErrors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(backend + '/api/') && ['POST','DELETE','PUT','PATCH'].includes(request.method()))
      writes.push(request.method() + ' ' + request.url().slice(backend.length).split('?')[0]);
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  async function seed(scenario, advance) {
    const created = await page.request.post(listing, {data:{scenario,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09', product_mode:'analysis',
      simulation_mode:'replay', historical_source_version:'1.2.4', history_source_only:true}});
    assert(created.ok(), 'Could not create a dedicated fixed-source fixture');
    const {session_id:id} = await created.json();
    assert((await page.request.post(archive(id) + '/init')).ok(), 'Could not open fixed-source fixture');
    if (advance) assert((await page.request.post(archive(id) + '/next', {data:{expected_turn:0}})).ok(), 'Could not set fixture entry');
    return id;
  }
  // Capture the real API response, then hold it until the acceptance check asserts the visible state.
  async function hold(url) {
    let release, captured, finished;
    const gate = new Promise(resolve => { release = resolve; });
    const started = new Promise(resolve => { captured = resolve; });
    const done = new Promise(resolve => { finished = resolve; });
    const handler = async route => {
      if (route.request().method() !== 'GET') return route.continue();
      try {
        const response = await route.fetch();
        captured(response);
        await gate;
        try { await route.fulfill({response}); } catch { /* The browser may have cancelled this read. */ }
      } finally { finished(); }
    };
    await page.route(url, handler, {times:1});
    return {started, release, done};
  }
  const listEntry = async index => {
    const response = await page.request.get(archive(index));
    assert(response.ok(), 'Fixture cannot be read from real API');
    return (await response.json()).turn_count + 1;
  };
  const A = await seed('启动验收 · 原存档', true);
  const B = await seed('启动验收 · 手动选择', false);
  await page.setViewportSize({width:390,height:844});
  await setPointer(A);
  const slowCatalog = await hold(catalog);
  const slowList = await hold(listing);
  const reloadStarted = Date.now();
  await page.reload({waitUntil:'domcontentloaded'});
  try {
    await Promise.all([slowCatalog.started, slowList.started]);
    await Promise.all([entry(2).waitFor({timeout:4500}), workspace.waitFor({timeout:4500})]);
    const reloadToVisibleMs = Date.now() - reloadStarted;
    assert(await workspace.isVisible() && await getPointer() === A, 'Saved entry did not reopen independently');
    assert(writes.length === 0 && await listEntry(A) === 2, 'Opening a save changed its data');
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Narrow workspace overflow');
    results.push({check:'slow catalog and list do not block cold restore', width:390, restoredEntry:2, reloadToVisibleMs, writes:0});
  } finally {
    slowCatalog.release(); slowList.release();
    await Promise.all([slowCatalog.done, slowList.done]);
  }

  await page.setViewportSize({width:1440,height:900});
  const slowRestore = await hold(archive(A));
  await page.reload({waitUntil:'domcontentloaded'});
  try {
    await slowRestore.started;
    await recentTab.click();
    await row(B).getByRole('button', {name:/打开战局/}).click();
    await entry(1).waitFor();
    assert(await getPointer() === B, 'Manual selection was not saved');
  } finally { slowRestore.release(); await slowRestore.done; }
  await entry(1).waitFor();
  assert(await getPointer() === B && writes.length === 0, 'Late automatic response changed the manual selection');
  results.push({check:'explicit choice wins over old automatic restore', width:1440, reopenedEntry:1});

  const staleList = await hold(listing);
  const deliveredList = page.waitForResponse(response => response.url() === listing && response.request().method() === 'GET');
  await page.reload({waitUntil:'domcontentloaded'});
  try {
    const response = await staleList.started;
    assert((await response.json()).sessions.some(s => s.session_id === B), 'Stale list did not contain the target');
    await entry(1).waitFor();
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation', {name:'工作台菜单'}).getByRole('button', {name:'想定管理'}).click();
    await recentTab.click();
    await page.getByText('正在读取存档列表…', {exact:true}).waitFor();
    await row(B).getByRole('button', {name:'删除战局 ' + B}).click();
    await page.getByRole('dialog', {name:'删除已保存战局'}).getByRole('button', {name:'确认删除', exact:true}).click();
    await row(B).waitFor({state:'detached'});
    assert(await getPointer() === null, 'Successful deletion retained the pointer');
  } finally { staleList.release(); await staleList.done; }
  await (await deliveredList).finished();
  await page.getByText('正在读取存档列表…', {exact:true}).waitFor({state:'hidden'});
  assert(await row(B).count() === 0 && await row(A).isVisible(), 'Old list revived deleted save or hid unrelated save');
  assert(await listEntry(A) === 2 && (await page.request.get(archive(B))).status() === 404, 'Disk outcome does not match the UI');
  results.push({check:'confirmed deletion wins over captured list', otherEntry:2});

  await setPointer(corrupt);
  await page.reload({waitUntil:'domcontentloaded'});
  await page.getByRole('alert').filter({hasText:'暂时无法恢复上次会话。已保留存档标识，可重新连接后继续。'}).waitFor();
  assert(await getPointer() === corrupt, 'Corrupt but existing file lost its recovery pointer');
  await recentTab.click();
  const warning = page.getByText(/本次启动有 1 份存档未能恢复/);
  await warning.click();
  await page.getByText(corrupt + '.json', {exact:true}).waitFor();
  await setPointer(B);
  const missingRead = page.waitForResponse(response => response.url() === archive(B) && response.status() === 404);
  await page.reload({waitUntil:'domcontentloaded'});
  await missingRead;
  await page.waitForFunction(() => localStorage.getItem('gentactix-session') === null);
  results.push({check:'real 409 retains ID, real 404 clears ID', retainedFilenameShown:true});

  let listRequests = 0, catalogRequests = 0, blockCatalog = true;
  const listFailure = async route => {
    if (route.request().method() !== 'GET') return route.continue();
    if (++listRequests > 1) return route.continue();
    await route.fulfill({status:503,json:{detail:'QA list fault'},headers:{'access-control-allow-origin':origin}});
  };
  const catalogFailure = async route => {
    if (route.request().method() !== 'GET') return route.continue();
    catalogRequests++;
    if (!blockCatalog) return route.continue();
    await route.fulfill({status:503,json:{detail:'QA catalog fault'},headers:{'access-control-allow-origin':origin}});
  };
  await page.route(listing, listFailure);
  await page.route(catalog, catalogFailure);
  await page.reload({waitUntil:'domcontentloaded'});
  await recentTab.click();
  await page.getByRole('button', {name:'重试读取存档',exact:true}).click();
  await row(A).waitFor();
  assert(listRequests === 2 && !await workspace.isVisible(), 'Saved list retry did not stay on the launcher');
  await page.getByRole('tab',{name:'战役资料库'}).click();
  await page.waitForFunction(() => [...document.querySelectorAll('button')].some(button =>
    button.textContent === '重试读取战役目录' && !!button.offsetParent));
  const retry = page.getByRole('button', {name:'重试读取战役目录',exact:true});
  blockCatalog = false;
  await retry.click();
  await page.locator('.battle-option').first().waitFor();
  assert(await getPointer() === null, 'Retry selected a saved workspace automatically');
  results.push({check:'independent retry and error states for catalog and list', catalogRequests, listRequests});
  assert(writes.length === 1 && writes[0] === 'DELETE /api/sessions/' + B, 'Unexpected background mutation: ' + writes.join(', '));
  assert(pageErrors.length === 0, pageErrors.join('\n'));
  await removePointer();
  return {results, uncaughtErrors:pageErrors.length, userRequestedDeletions:1};
}
