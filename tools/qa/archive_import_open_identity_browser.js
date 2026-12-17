// Isolated reader API. Appending &baseline=1 records the old same-ID opening behavior.
async page => {
  const api = 'http://127.0.0.1:18786', origin = 'http://127.0.0.1:15174';
  const url = origin + '/?backend=' + api;
  const baseline = page.url() === url + '&baseline=1';
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  assert(baseline || page.url() === url, 'Open the isolated import QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Use an isolated fixed-reader API');
  const errors = [], commits = [];
  const importUrl = api + '/api/sessions/import';
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => { if (request.method()==='POST' && request.url()===importUrl) commits.push(request); });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const fixture = async version => {
    const created = await page.request.post(api + '/api/sessions',{data:{
      scenario:'课堂固定档案 '+version,battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis',simulation_mode:'replay',history_source_only:true,historical_source_version:version,
    }});
    assert(created.ok(), 'Cannot create archival fixture');
    const {session_id:id} = await created.json();
    const path = api + '/api/sessions/' + id;
    assert((await page.request.post(path + '/init')).ok(), 'Cannot initialize archival fixture');
    const response = await page.request.get(path + '/export');
    assert(response.ok(), 'Cannot export archival fixture');
    return {id,path,archive:await response.json()};
  };
  const newer = await fixture('1.2.4');
  const a = await fixture('1.2.0'), b = await fixture('1.2.0'), c = await fixture('1.2.0'), d = await fixture('1.2.0');
  const erase = async item => assert((await page.request.delete(item.path)).ok(), 'Cannot remove browser fixture');
  for (const item of [a,b,c,d]) await erase(item);
  const dialog = page.getByRole('dialog',{name:'导入已保存战局'});
  const file = dialog.getByLabel('战局 JSON 文件',{exact:true});
  const confirm = dialog.getByRole('button',{name:'确认导入并打开',exact:true});
  const retry = dialog.getByRole('button',{name:'重试打开已导入战局',exact:true});
  const workbench = page.getByTestId('map-workbench');
  const notice = dialog.getByRole('alert');
  const openImport = async item => {
    await page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
    await file.evaluate((input, raw) => {
      const dt = new DataTransfer();
      dt.items.add(new File([raw],'classroom.json',{type:'application/json'}));
      input.files = dt.files;
      input.dispatchEvent(new Event('change',{bubbles:true}));
    }, JSON.stringify(item.archive));
    await dialog.getByTestId('import-replay-details').waitFor();
  };
  const holdReceipt = async item => {
    let ready, release, finished;
    const started = new Promise(resolve => { ready = resolve; });
    const latch = new Promise(resolve => { release = resolve; });
    const done = new Promise(resolve => { finished = resolve; });
    await page.route(importUrl, async route => {
      try {
        const response = await route.fetch();
        ready(response.ok() ? await response.json() : null);
        await latch;
        await route.fulfill({response});
      } catch { ready(null); } finally { finished(); }
    }, {times:1});
    await confirm.click();
    const receipt = await started;
    assert(receipt?.session_id === item.id, 'Initial import did not commit');
    return {receipt, release, done};
  };
  const readUrl = item => response => response.request().method()==='GET' &&
    (response.url()===item.path || response.url().startsWith(item.path+'?'));
  const replacement = async (item, portable) => {
    await erase(item);
    const copy = {...portable,session:{...portable.session,id:item.id}};
    assert((await page.request.post(importUrl,{data:{export:copy}})).ok(), 'Could not register replacement');
    return (await (await page.request.get(item.path)).json()).archive_identity;
  };
  await page.reload({waitUntil:'domcontentloaded'});
  await openImport(a);
  let gate = await holdReceipt(a);
  const firstRead = page.waitForResponse(readUrl(a));
  try { await replacement(a,newer.archive); }
  finally { gate.release(); await gate.done; }
  const firstResponse = await firstRead;
  if (baseline) {
    await workbench.waitFor();
    const version = page.getByTestId('archive-reader-edition').filter({hasText:'1.2.4'});
    await version.waitFor({state:'attached'});
    return {openedReplacementWithoutReview:true, firstRead:firstResponse.status(), visibleEdition:'1.2.4'};
  }
  assert(firstResponse.status() === 409 && firstResponse.url().includes(gate.receipt.archive_identity.instance),
    'The first receipt failed to pin the public ID');
  await notice.filter({hasText:'此存档已替换'}).waitFor();
  await page.waitForFunction(() => document.activeElement === document.querySelector('[data-testid=import-error]'));
  assert(await retry.isDisabled() && !await workbench.isVisible(), 'An invalidated receipt remained actionable');
  await dialog.getByRole('button',{name:'关闭',exact:true}).click();

  await openImport(b);
  gate = await holdReceipt(b);
  const sameRead = page.waitForResponse(readUrl(b));
  try {
    const same = await replacement(b,b.archive);
    assert(same.dataset_hash===gate.receipt.archive_identity.dataset_hash &&
      same.instance!==gate.receipt.archive_identity.instance, 'Fixture must be a new registration of the same file');
    const parameters = '?expected_archive_instance=' + gate.receipt.archive_identity.instance;
    assert((await page.request.get(b.path + parameters)).status()===409,'Server did not distinguish same-file reimport');
    // Emulate an older proxy that strips identity parameters. The renderer
    // still has to reject the successful but wrong response.
    await page.route(address => String(address).startsWith(b.path+'?'), async route => {
      const response = await route.fetch({url:b.path});
      await route.fulfill({response});
    },{times:1});
  } finally { gate.release(); await gate.done; }
  assert((await sameRead).ok(), 'The proxy did not deliver the replacement snapshot');
  await notice.filter({hasText:'此存档已替换'}).waitFor();
  assert(await retry.isDisabled(), 'Same-file reimport kept the obsolete receipt actionable');
  await dialog.getByRole('button',{name:'关闭',exact:true}).click();

  await openImport(c);
  gate = await holdReceipt(c);
  try { await erase(c); } finally { gate.release(); await gate.done; }
  await notice.filter({hasText:'此存档已不存在'}).waitFor();
  assert(await retry.isDisabled(), 'Confirmed deletion allowed a stale retry to reopen another file');
  await dialog.getByRole('button',{name:'关闭',exact:true}).click();

  await openImport(d);
  await page.route(address => String(address).startsWith(d.path+'?'), route => route.fulfill({
    status:503,json:{detail:'QA temporary read failure'},headers:{'access-control-allow-origin':origin},
  }), {times:1});
  await confirm.click();
  await notice.filter({hasText:'战局已导入，暂时无法打开'}).waitFor();
  assert(await retry.isEnabled(), 'Temporary outage incorrectly discarded a usable receipt');
  const [accepted] = await Promise.all([page.waitForResponse(readUrl(d)), retry.click()]);
  assert(accepted.ok(), 'The pinned receipt could not be read on explicit retry');
  await workbench.waitFor();
  assert(await page.evaluate(() => localStorage.getItem('gentactix-session'))===d.id && !errors.length && commits.length===4,
    'Retry changed the wrong selection or submitted an extra POST');
  return {changedEditionBlocked:true,sameFileBlocked:true,confirmedMissingRetired:true,
    temporaryRetrySucceeded:true,importPosts:commits.length,uncaughtErrors:errors.length};
}
