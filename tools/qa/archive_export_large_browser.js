// Open the 18756 QA API with ?fixture=<absolute path to a long fixed-source portable export>.
async page => {
  const options = await page.evaluate(() => ({...Object.fromEntries(new URLSearchParams(location.search)), origin:location.origin}));
  const api = 'http://127.0.0.1:18756';
  if (options.origin !== 'http://127.0.0.1:15174' || options.backend !== api || !options.fixture)
    throw Error('Use the dedicated archive-export QA page and a disposable fixed-source fixture');
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route => route.abort());
  await page.setViewportSize({width:1440,height:900});
  const dialog = page.getByRole('dialog',{name:'导入已保存战局'});
  const picker = dialog.getByLabel('战局 JSON 文件',{exact:true});
  const details = dialog.getByTestId('import-replay-details');
  const confirm = dialog.getByRole('button',{name:'确认导入并打开'});
  const launcher = page.getByRole('navigation',{name:'应用菜单'});
  const menu = page.getByRole('navigation',{name:'工作台菜单'});
  const downloads = menu.getByRole('button',{name:'导出紧凑史料存档',exact:true});
  const read = async path => {
    const response = await page.request.get(path);
    assert(response.ok(),'Archive fixture read failed');
    return response.json();
  };
  const pointer = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const waitForPost = suffix => page.waitForResponse(r => r.url() === api + '/api/sessions/' + suffix &&
    r.request().method() === 'POST',{timeout:45000});
  const preview = async path => {
    const [response] = await Promise.all([waitForPost('import/preview'),picker.setInputFiles(path)]);
    assert(response.ok(),'Long archive did not pass real preview');
    await details.waitFor();
  };
  const commit = async () => {
    const [response] = await Promise.all([waitForPost('import'),confirm.click()]);
    assert(response.ok(),'Long archive did not commit');
  };
  await launcher.getByRole('button',{name:'导入战局',exact:true}).click();
  await preview(options.fixture);
  const position = (await details.innerText()).match(/第 (\d+) 条 \/ 共 (\d+) 条/);
  assert(position && position[1] === position[2] && Number(position[1]) >= 40,'Expected a completed long fixed archive');
  const visible = page.locator('.workspace-clock b').getByText('史料事件 ' + position[1],{exact:true});
  await commit();
  await visible.waitFor();
  const id = await pointer();
  const path = api + '/api/sessions/' + id;
  const control = api + '/__qa/export-hold/' + id;
  const before = await read(path);
  assert(before.settings.history_source_only,'Unexpected non-fixed archive');
  await page.getByTestId('top-controls').click();
  assert((await page.request.post(control)).ok(),'Could not pause the long export');
  const started = Date.now();
  let hasProgress = false, size;
  try {
    const [header] = await Promise.all([
      page.waitForResponse(r => r.url().startsWith(path + '/export?compact=true&')), downloads.click(),
    ]);
    size = Number(await header.headerValue('content-length'));
    assert(header.ok() && size > 20 * 1024 * 1024,'Expected a real archive larger than 20 MiB');
    await page.getByTestId('archive-export-bytes').getByText(/已接收 [12] MiB/).waitFor();
    hasProgress = true;
  } finally {
    if (!hasProgress) await page.request.delete(control);
  }
  const [download] = await Promise.all([page.waitForEvent('download',{timeout:25000}),page.request.delete(control)]);
  assert(!await download.failure() && download.suggestedFilename().endsWith('_compact.json'),'Large archive download failed');
  const elapsed = Date.now()-started;
  const saved = await download.path();
  if (options.capture) await download.saveAs(options.capture);
  await menu.getByRole('button',{name:'导入战局',exact:true}).click();
  await preview(saved);
  await dialog.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
  assert(await confirm.isDisabled(),'Downloaded archive overwrote an existing checkpoint');
  await dialog.getByRole('button',{name:'取消',exact:true}).click();
  await menu.getByRole('button',{name:'想定管理',exact:true}).click();
  assert((await page.request.delete(path)).ok(),'Could not remove the isolated fixture before round-trip');
  await launcher.getByRole('button',{name:'导入战局',exact:true}).click();
  await preview(saved);
  await commit();
  await visible.waitFor();
  await page.reload({waitUntil:'domcontentloaded'});
  await visible.waitFor();
  const after = await read(path);
  assert(await pointer() === id && after.turn_count === before.turn_count && after.war_state.history_replay.dataset_hash === before.war_state.history_replay.dataset_hash &&
    after.war_state.historical_initial.version === before.war_state.historical_initial.version, 'Round-trip changed archive identity');
  assert(errors.length === 0,errors.join('\n'));
  return {position:Number(position[1]),byteCount:size,downloadMs:elapsed,showedByteProgress:hasProgress,
    duplicateBlocked:true,matchedAfterReimportAndReload:true,uncaughtErrors:errors.length};
}
