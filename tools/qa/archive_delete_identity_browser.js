// Isolated loopback archive QA. Append &case=cold to exercise startup recovery instead.
async page => {
  const api = 'http://127.0.0.1:18774', origin = 'http://127.0.0.1:15174';
  const ui = origin + '/?backend=' + api;
  const cold = page.url() === ui + '&case=cold';
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  assert(cold || page.url() === ui, 'Open the isolated archive QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Native runtime or DSH unexpectedly active');
  const errors = [], writes = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request);
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const seed = async version => {
    const created = await page.request.post(api + '/api/sessions', {data:{
      scenario:'课堂归档 ' + version, battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:version,
    }});
    assert(created.ok(), 'Cannot create archival fixture');
    const {session_id:id} = await created.json();
    const path = api + '/api/sessions/' + id;
    const response = await page.request.post(path + '/init');
    assert(response.ok(), 'Cannot initialize archival fixture');
    return {id,path,identity:(await response.json()).archive_identity};
  };
  const a = await seed('1.2.0');
  const row = page.locator('[data-session-id="' + a.id + '"]');
  const workbench = page.getByTestId('map-workbench');
  const tabs = page.getByRole('tab',{name:/已保存战局/});
  const pointer = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  await page.reload({waitUntil:'domcontentloaded'});
  await tabs.click();
  await row.waitFor();
  if (cold) {
    await row.getByRole('button',{name:/打开战局/}).click();
    await workbench.waitFor();
    assert(await pointer() === a.id, 'User choice was not recorded');
    await page.route(a.path, route => route.fulfill({status:404, json:{detail:'QA proxy did not route this request'},
      headers:{'Access-Control-Allow-Origin':origin}}), {times:1});
    await page.reload({waitUntil:'domcontentloaded'});
    const alert = page.getByRole('alert').filter({hasText:'已保留存档标识'});
    await alert.waitFor({timeout:5000}).catch(async cause => {
      throw Error('Untyped 404 preserve marker: ' + (await pointer()) + ' / ' + cause.message);
    });
    assert(await pointer() === a.id && !await workbench.isVisible(), 'A proxy 404 erased the active choice');
    await alert.getByRole('button',{name:'重新连接',exact:true}).click();
    await workbench.waitFor();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    assert(await pointer() === a.id, 'Retry did not recover the same fixed archive');
    assert((await page.request.delete(a.path)).ok(), 'Could not remove the cold restore fixture');
    const gone = page.waitForResponse(r => r.url() === a.path && r.status() === 404);
    await page.reload({waitUntil:'domcontentloaded'});
    assert((await (await gone).json()).detail.code === 'saved_session_missing', 'Missing response was not confirmed by API');
    await page.waitForFunction(() => localStorage.getItem('gentactix-session') === null);
    await page.evaluate(id => localStorage.setItem('gentactix-session',id), a.id);
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => localStorage.getItem('gentactix-session') === null);
    assert(!await workbench.isVisible() && !errors.length && !writes.length,
      'Confirmed disappearance reopened a reader or issued a background write');
    return {proxy404Preserved:true, manualRetryRestored:true, confirmedDeletionCleared:true, pageWrites:writes.length};
  }

  const b = await seed('1.2.4');
  const document = await (await page.request.get(b.path + '/export')).json();
  document.session.id = a.id;
  const deleteButton = row.getByRole('button',{name:'删除战局 ' + a.id,exact:true});
  const dialog = page.getByRole('dialog',{name:'删除已保存战局'});
  const confirm = dialog.getByRole('button',{name:'确认删除',exact:true});
  const isDeletion = response => response.request().method() === 'DELETE' &&
    (response.url() === a.path || response.url().startsWith(a.path + '?'));
  await row.getByRole('button',{name:/打开战局/}).click();
  await workbench.waitFor();
  await page.route(a.path + '/progress', route => route.fulfill({status:200,json:{active:false,progress:{}},
    headers:{'Access-Control-Allow-Origin':origin}}));
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理'}).click();
  await tabs.click();
  await deleteButton.click();
  await dialog.getByText(/档案 1\.2\.0/).waitFor();
  assert((await page.request.delete(a.path)).ok(), 'Could not remove the original fixture');
  assert((await page.request.post(api + '/api/sessions/import',{data:{export:document}})).ok(), 'Could not import replacement');
  const [rejected] = await Promise.all([page.waitForResponse(isDeletion), confirm.click()]);
  assert(rejected.status() === 409 && (await rejected.json()).detail.code === 'archive_identity_changed' &&
    rejected.url().includes('expected_archive_instance=' + a.identity.instance),
    'Stale confirmation reached replacement instead of returning a typed conflict, HTTP ' + rejected.status());
  const alert = dialog.getByRole('alert');
  await alert.filter({hasText:'本次未删除'}).waitFor();
  await page.waitForFunction(() => document.activeElement === document.querySelector('.delete-dialog [role=alert]'));
  assert(await confirm.isDisabled(), 'The stale confirmation remained actionable');
  const read = await page.request.get(a.path);
  assert(read.ok(), 'Replacement was removed');
  const newIdentity = (await read.json()).archive_identity;
  await dialog.getByRole('button',{name:'取消',exact:true}).click();
  await page.getByTestId('archive-was-replaced').waitFor();
  assert(!await page.getByRole('button',{name:'返回当前战局',exact:true}).count() && await pointer() === a.id,
    'Retiring the old reader still exposed that workspace or cleared the replacement ID');
  await page.unroute(a.path + '/progress');
  await row.getByText(/档案 1\.2\.4/).waitFor();
  await deleteButton.click();
  await dialog.getByText(/档案 1\.2\.4/).waitFor();
  const [accepted] = await Promise.all([page.waitForResponse(isDeletion), confirm.click()]);
  assert(accepted.ok() && accepted.url().includes('expected_archive_instance=' + newIdentity.instance),
    'Explicit deletion of the refreshed row did not remove the intended archive');
  await row.waitFor({state:'detached'});
  assert((await page.request.get(a.path)).status() === 404 && (await page.request.get(b.path)).ok() &&
    !errors.length && writes.length === 2, 'Unexpected error, write, or change to the independent archive');
  return {staleStatus:409, replacementRequiredNewConfirmation:true, confirmedStatus:accepted.status(),
    independentArchivePreserved:true, pageWrites:writes.length};
}
