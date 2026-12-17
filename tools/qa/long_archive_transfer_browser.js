// Runs on the isolated API on 18732. Pass a matching V2 fixture path with ?fixture=...
async page => {
  const params = await page.evaluate(() => Object.fromEntries(new URLSearchParams(location.search)));
  const server = 'http://127.0.0.1:18732';
  if (params.backend !== server || !params.fixture) throw Error('Missing isolated API or fixture path');
  const errors = [];
  const importPosts = [];
  page.on('pageerror', error => errors.push(error.name));
  page.on('request', r=>{if (r.url()===server+'/api/sessions/import' && r.method()==='POST') importPosts.push(r);});
  const read = async path => {
    const response = await page.request.get(server + path);
    if (!response.ok()) throw Error('Unexpected HTTP ' + response.status() + ' for ' + path);
    return response.json();
  };
  const receive = path => page.waitForResponse(response =>
    response.url() === server + path && response.request().method() === 'POST', {timeout: 45000});
  const health = await read('/api/health');
  if (health.harness_started || health.runtime?.enabled !== false || health.session_count !== 0)
    throw Error('Use an empty, isolated archive API');
  const dialog = page.getByRole('dialog', {name:'导入已保存战局'});
  const button = dialog.getByRole('button', {name:'确认导入并打开'});
  const upload = () => dialog.getByLabel('战局 JSON 文件', {exact:true}).setInputFiles(params.fixture);
  await page.getByRole('button', {name:'导入战局',exact:true}).click();
  const started = Date.now();
  const [previewResponse] = await Promise.all([receive('/api/sessions/import/preview'),upload()]);
  if (!previewResponse.ok()) throw Error('Preview returned HTTP '+previewResponse.status());
  const preview = dialog.getByTestId('import-preview');
  await preview.getByText(/仅浏览固定史料/).waitFor();
  const details = dialog.getByTestId('import-replay-details');
  const match = (await details.innerText()).match(/第 (\d+) 条 \/ 共 (\d+) 条/);
  if (!match || match[1] !== match[2] || Number(match[1]) < 40)
    throw Error('Use a checkpoint paused at the end of a long archive');
  const position = Number(match[1]);
  const previewMs = Date.now()-started;
  if ((await read('/api/sessions')).sessions.length !== 0) throw Error('Preview unexpectedly committed a session');
  const committing = Date.now();
  if (params.recover === '1') {
    let upstream, release, finished;
    const committed = new Promise(resolve=>{upstream=resolve;});
    const wait = new Promise(resolve=>{release=resolve;});
    const stopped = new Promise(resolve=>{finished=resolve;});
    await page.route(server+'/api/sessions/import',async route=>{
      try {
        const reply = await route.fetch();
        upstream(reply.status());
        await wait;
        await route.fulfill({response:reply});
      } catch {upstream(0);} finally {finished();}
    },{times:1});
    try {
      await button.click();
      if (await committed!==200) throw Error('Large import did not write its receipt');
      await dialog.getByTestId('import-stop-wait').click();
      await dialog.getByTestId('import-check-receipt').click();
      await page.locator('.workspace-clock').filter({hasText:'史料事件 '+position}).waitFor();
    } finally {release(); await stopped;}
  } else {
    const [commitResponse] = await Promise.all([receive('/api/sessions/import'),button.click()]);
    if (!commitResponse.ok()) throw Error('Import returned HTTP '+commitResponse.status());
  }
  const clock = page.locator('.workspace-clock');
  await clock.filter({hasText:'史料事件 '+position}).waitFor();
  const commitMs = Date.now()-committing;
  const id = await page.evaluate(() => localStorage.getItem('gentactix-session'));
  const saved = await read('/api/sessions/'+id);
  const data = saved.war_state.history_replay;
  if (!saved.settings.history_source_only || saved.turn_count !== position-1 || data.cursor !== position-1)
    throw Error('Import did not preserve the inspected archive');
  const advance = page.getByRole('button', {name:'推进下一史料事件'});
  if (!await advance.isDisabled()) throw Error('Completed archive was restored as active');
  await page.reload();
  await clock.filter({hasText:'史料事件 '+position}).waitFor();
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation', {name:'工作台菜单'}).getByRole('button', {name:'导入战局',exact:true}).click();
  const [duplicate] = await Promise.all([receive('/api/sessions/import/preview'),upload()]);
  if (!duplicate.ok()) throw Error('Duplicate preview did not report a conflict');
  await dialog.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
  if (!await button.isDisabled()) throw Error('Duplicate can overwrite the imported archive');
  const after = await read('/api/sessions/'+id);
  if (after.turn_count !== data.cursor || after.war_state.history_replay.dataset_hash !== data.dataset_hash ||
      (await read('/api/health')).harness_started || errors.length || importPosts.length!==1)
    throw Error('Imported archive identity changed or a file was retransmitted');
  return {previewMs,commitMs,position,version:saved.war_state.historical_initial.version,duplicateBlocked:true,
    sameSourceHash:true,noWritesAtPreview:true,readOnlyRecovery:params.recover==='1',
    importPosts:importPosts.length,modelStarted:false,pageErrors:errors};
}
