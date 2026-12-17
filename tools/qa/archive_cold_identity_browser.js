// Isolated fixed archive cold restore QA. Appending &baseline=1 records the old behavior.
async page => {
  const api = 'http://127.0.0.1:18778', origin = 'http://127.0.0.1:15174';
  const url = origin + '/?backend=' + api;
  const baseline = page.url() === url + '&baseline=1';
  const fallback = page.url() === url + '&fallback=1';
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  assert(baseline || fallback || page.url() === url, 'Use the dedicated loopback UI');
  if (fallback) await page.addInitScript(() => Object.defineProperty(window,'indexedDB',{
    get() { throw new Error('Isolated QA browser storage fallback'); },
  }));
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Use the fixed reader with native runtime off');
  const errors = [], writes = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const fixture = async version => {
    const created = await page.request.post(api + '/api/sessions', {data:{
      scenario:'课堂档案', battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:version,
    }});
    assert(created.ok(), 'Cannot create fixed archive fixture');
    const {session_id:id} = await created.json();
    const path = api + '/api/sessions/' + id;
    const opened = await page.request.post(path + '/init');
    assert(opened.ok(), 'Cannot initialize fixed archive fixture');
    return {id,path,identity:(await opened.json()).archive_identity};
  };
  const original = await fixture('1.2.0'), replacement = await fixture('1.2.4');
  const archive = await (await page.request.get(replacement.path + '/export')).json();
  archive.session.id = original.id;
  const replace = async () => {
    assert((await page.request.delete(original.path)).ok(), 'Cannot remove isolated original');
    assert((await page.request.post(api + '/api/sessions/import',{data:{export:archive}})).ok(), 'Cannot register new edition');
    return (await (await page.request.get(original.path)).json()).archive_identity;
  };
  const workspace = page.getByTestId('map-workbench');
  const edition = page.getByTestId('archive-reader-edition');
  const notice = page.getByTestId('archive-was-replaced');
  const tab = page.getByRole('tab',{name:/已保存战局/});
  const row = page.locator('[data-session-id="' + original.id + '"]');
  const open = async version => {
    await tab.click();
    await row.getByText(new RegExp('档案 ' + version.replaceAll('.','[.]'))).waitFor();
    await row.getByRole('button',{name:/打开战局/}).click();
    await workspace.waitFor();
    await edition.filter({hasText:version}).waitFor({state:'attached'});
  };
  // Ensure polling cannot retire the old view before the new page reads its saved choice.
  const deferPoll = () => page.route(original.path + '/progress', route => route.fulfill({status:200,
    json:{active:false,progress:{}},headers:{'Access-Control-Allow-Origin':origin}}));
  const reload = async () => {
    const inspected = page.waitForResponse(r => r.url()===original.path && r.request().method()==='GET');
    await page.reload({waitUntil:'domcontentloaded'});
    assert((await inspected).ok(), 'Cold restore did not inspect the registered archive');
  };
  const rawMarker = () => fallback
    ? page.evaluate(backend => JSON.parse(localStorage.getItem('gentactix-session-binding:' + backend)), api)
    : page.evaluate(backend => new Promise((resolve,reject) => {
    const open = indexedDB.open('gentactix-web-resume',1);
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result;
      const read = db.transaction('active','readonly').objectStore('active').get(backend);
      read.onsuccess = () => { db.close(); resolve(read.result); };
      read.onerror = () => { db.close(); reject(read.error); };
    };
  }), api);
  const marker = async () => {
    const raw = await rawMarker();
    return raw && Object.hasOwn(raw,'selection') ? raw.selection : raw;
  };
  await page.reload({waitUntil:'domcontentloaded'});
  await open('1.2.0');
  const pinned = await marker();
  await deferPoll();
  const distinct = await replace();
  assert(distinct.dataset_hash !== original.identity.dataset_hash, 'Fixture versions are not different');
  await reload();
  if (baseline) {
    await workspace.waitFor();
    return {openedWithoutSelection:await workspace.isVisible(), edition:await edition.textContent(), markerType:typeof pinned};
  }
  await notice.waitFor();
  assert(!await workspace.isVisible() && pinned.id===original.id && pinned.archiveIdentity.instance===original.identity.instance,
    'Different edition was automatically selected or original binding missing');
  assert((await marker()).archiveIdentity.instance === original.identity.instance,
    'Automatic read acted as explicit consent to the replacement');
  await reload();
  await notice.waitFor();
  await open('1.2.4');
  assert((await marker()).archiveIdentity.instance===distinct.instance, 'Explicit opening did not remember the new copy');
  await reload();
  await workspace.waitFor();
  await edition.filter({hasText:'1.2.4'}).waitFor({state:'attached'});

  const identical = await replace();
  assert(identical.dataset_hash===distinct.dataset_hash && identical.instance!==distinct.instance,
    'Expected a new registration of the same file');
  await reload();
  await notice.waitFor();
  assert(!await workspace.isVisible() && (await marker()).archiveIdentity.instance===distinct.instance,
    'Same-file reimport automatically reopened');
  await open('1.2.4');
  await page.unroute(original.path + '/progress');
  await reload();
  await workspace.waitFor();
  assert((await marker()).archiveIdentity.instance===identical.instance && !writes.length && !errors.length,
    'Reopen changed a checkpoint or triggered a browser error');
  let missing;
  await page.route(original.path + '/progress', route => missing
    ? route.fulfill({response:missing,headers:{...missing.headers(),'access-control-allow-origin':origin}})
    : route.fulfill({status:200,json:{active:false,progress:{}},headers:{'access-control-allow-origin':origin}}));
  assert((await page.request.delete(original.path)).ok(), 'Cannot remove the active test archive');
  const buffered404 = await page.request.get(original.path + '/progress');
  assert(buffered404.status()===404 && (await buffered404.json()).detail.code==='saved_session_missing',
    'Could not capture a confirmed deletion for the old registration');
  assert((await page.request.post(api + '/api/sessions/import',{data:{export:archive}})).ok(), 'Cannot reimport after capturing 404');
  const newest = (await (await page.request.get(original.path)).json()).archive_identity;
  const other = await page.context().newPage();
  try {
    other.on('pageerror', error => errors.push(error.message));
    await other.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
    if (fallback) await other.addInitScript(() => Object.defineProperty(window,'indexedDB',{
      get() { throw new Error('Isolated QA browser storage fallback'); },
    }));
    await other.goto(page.url(),{waitUntil:'domcontentloaded'});
    await other.getByTestId('archive-was-replaced').waitFor();
    await other.getByRole('tab',{name:/已保存战局/}).click();
    await other.locator('[data-session-id="' + original.id + '"]').getByRole('button',{name:/打开战局/}).click();
    await other.getByTestId('map-workbench').waitFor();
    assert((await marker()).archiveIdentity.instance===newest.instance, 'Other window did not record the fresh registration');
    missing = buffered404;
    await page.getByTestId('archive-no-longer-saved').waitFor();
    assert((await marker()).archiveIdentity.instance===newest.instance,
      'Delayed confirmed deletion erased a newer choice with the same ID');
    await other.reload({waitUntil:'domcontentloaded'});
    await other.getByTestId('map-workbench').waitFor();
  } finally { await other.close(); }
  assert(!writes.length && !errors.length, 'Delayed deletion caused an unexpected write or error');
  return {differentEditionBlocked:true, sameFileBlocked:true, explicitReopenPinned:true, fallback,
    unchangedRegistrationRestored:true, newerChoiceSurvivesOld404:true, writes:writes.length, uncaughtErrors:errors.length};
}
