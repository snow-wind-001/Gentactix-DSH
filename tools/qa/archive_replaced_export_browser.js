// Isolated fixed-source export fixture. No model, execution engine, or external tiles.
async page => {
  const api = 'http://127.0.0.1:18772', origin = 'http://127.0.0.1:15174';
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  assert(page.url() === origin + '/?backend=' + api, 'Open the isolated export QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.session_count === 0 && health.runtime?.enabled === false && !health.harness_started,
    'Use an empty archive store with native runtime disabled');
  const errors = [], downloads = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('download', file => downloads.push(file.suggestedFilename()));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const fixtures = [];
  for (const version of ['1.2.0', '1.2.4']) {
    const created = await page.request.post(api + '/api/sessions', {data:{
      scenario:'课堂档案 ' + version, battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:version,
    }});
    assert(created.ok(), 'Cannot create an archival fixture');
    const {session_id:id} = await created.json();
    const path = api + '/api/sessions/' + id;
    const opened = await page.request.post(path + '/init');
    assert(opened.ok(), 'Cannot initialize an archival fixture');
    fixtures.push({id,path,identity:(await opened.json()).archive_identity});
  }
  const [a,b] = fixtures;
  assert(a.identity.dataset_hash !== b.identity.dataset_hash, 'Expected different archive editions');
  const portable = await (await page.request.get(b.path + '/export')).json();
  portable.session.id = a.id;
  const current = async () => (await (await page.request.get(a.path)).json());
  const remove = async () => assert((await page.request.delete(a.path)).ok(), 'Could not remove the old fixture');
  const replace = async () => {
    await remove();
    assert((await page.request.post(api + '/api/sessions/import', {data:{export:portable}})).ok(),
      'Could not register the replacement');
    return (await current()).archive_identity;
  };
  const progress = a.path + '/progress';
  const deferPoll = () => page.route(progress, route => route.fulfill({status:200,
    json:{active:false,progress:{}}, headers:{'Access-Control-Allow-Origin':origin}}));
  const workbench = page.getByTestId('map-workbench');
  const replacementNotice = page.getByTestId('archive-was-replaced');
  const missingNotice = page.getByTestId('archive-no-longer-saved');
  const menu = page.getByRole('navigation',{name:'工作台菜单'});
  const compact = menu.getByRole('button',{name:'导出紧凑史料存档',exact:true});
  const expanded = menu.getByRole('button',{name:'展开 JSON（外部工具）',exact:true});
  const isExport = url => String(url).startsWith(a.path + '/export?');
  const hasIdentity = (url, identity) => url.includes('expected_archive_instance=' + identity.instance) &&
    url.includes('expected_dataset_hash=' + identity.dataset_hash);
  const openActions = async () => {
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="' + a.id + '"]').getByRole('button',{name:/打开战局/}).click();
    await workbench.waitFor();
    await page.getByTestId('top-controls').click();
    await compact.waitFor();
  };

  await page.reload();
  await openActions();
  await deferPoll();
  const second = await replace();
  const [conflict] = await Promise.all([page.waitForResponse(r => isExport(r.url())), compact.click()]);
  assert(conflict.status() === 409 && (await conflict.json()).detail.code === 'archive_identity_changed' &&
    hasIdentity(conflict.request().url(), a.identity) && !await conflict.headerValue('content-disposition'),
    'A stale request returned a file or omitted its original identity');
  await replacementNotice.waitFor();
  await page.waitForFunction(() => document.activeElement === document.querySelector('[data-testid=archive-was-replaced]'));
  assert(downloads.length === 0 && !await workbench.isVisible(), 'Stale export left a download or workbench');
  await page.unroute(progress);

  await openActions();
  let capture, release, finish;
  const buffered = new Promise(resolve => { capture = resolve; });
  const latch = new Promise(resolve => { release = resolve; });
  const done = new Promise(resolve => { finish = resolve; });
  await page.route(isExport, async route => {
    try {
      const response = await route.fetch();
      capture(response.status());
      await latch;
      try { await route.fulfill({response}); } catch { /* The retired reader may abort its fetch. */ }
    } catch { capture(0); } finally { finish(); }
  }, {times:1});
  await compact.click();
  let third;
  try {
    assert(await buffered === 200, 'Original export was not buffered after passing identity checks');
    third = await replace();
    assert(third.instance !== second.instance && third.dataset_hash === second.dataset_hash,
      'Same-file reimport did not register a distinct instance');
    await replacementNotice.waitFor();
    assert(!await workbench.isVisible(), 'Same-file replacement did not retire the workspace');
  } finally { release(); await done; }
  await openActions();
  assert(downloads.length === 0 && !await page.getByTestId('archive-export-feedback').isVisible(),
    'A delayed successful response downloaded into a stale reader or affected its replacement');
  const [response, file] = await Promise.all([page.waitForResponse(r => isExport(r.url())),
    page.waitForEvent('download'), expanded.click()]);
  const input = page.locator('input[data-qa-read-downloaded-file]');
  await page.evaluate(() => {
    const el = document.createElement('input');
    el.type = 'file';
    el.setAttribute('data-qa-read-downloaded-file', '');
    document.body.append(el);
  });
  await input.setInputFiles(await file.path());
  const downloaded = await input.evaluate(async input => JSON.parse(await input.files[0].text()).session);
  await input.evaluate(input => input.remove());
  assert(response.ok() && !await file.failure() && file.suggestedFilename().endsWith('_T0.json') &&
    hasIdentity(response.request().url(), third) && downloaded.scenario === portable.session.scenario &&
    downloaded.id === a.id && !('_local_archive_instance' in downloaded),
    'The explicitly reopened archive could not download the correct replacement');
  assert((await current()).turn_count === 0, 'Export changed the reading position');

  await deferPoll();
  await remove();
  const [missing] = await Promise.all([page.waitForResponse(r => isExport(r.url())), compact.click()]);
  assert(missing.status() === 404 && (await missing.json()).detail.code === 'saved_session_missing',
    'Expected a confirmed deletion on export');
  await missingNotice.waitFor();
  assert(downloads.length === 1 && !errors.length && !await workbench.isVisible(),
    'Unexpected download or uncaught error after the archive was deleted');
  return {staleRequest:conflict.status(), delayedSuccessDownloads:0, reopenedDownloads:1,
    deletedRequest:missing.status(), uncaughtErrors:errors.length};
}
