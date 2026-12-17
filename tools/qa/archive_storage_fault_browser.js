// Requires an isolated API on 18738 and Vue preview on 15174.
async page => {
  const api = 'http://127.0.0.1:18738';
  const ui = 'http://127.0.0.1:15174/?backend=' + api;
  const control = api + '/__qa/block-checkpoints';
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const restore = await page.evaluate(() => {
    const values = new URLSearchParams(location.search);
    return [values.get('removed'), values.get('survivor')];
  });
  await page.goto(ui);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload();
  const read = async path => {
    const response = await page.request.get(api + path);
    if (!response.ok()) throw Error('Cannot read isolated API: HTTP ' + response.status());
    return response.json();
  };
  const health = await read('/api/health');
  if (health.harness_started || health.runtime?.enabled !== false) throw Error('Use the isolated reader API');
  const savedTab = page.getByRole('tab', {name:/已保存战局/});
  const row = id => page.locator('.saved-battle').filter({has:page.getByRole('button', {name:'删除战局 ' + id})});
  if (restore[0] && restore[1]) {
    const [removed, survivor] = restore;
    const rows = (await read('/api/sessions')).sessions;
    if (rows.length !== 1 || rows[0].session_id !== survivor || rows[0].turn_count !== 1 ||
        (await page.request.get(api + '/api/sessions/' + removed)).status() !== 404)
      throw Error('Restart API failed to retain only the survivor');
    await savedTab.click();
    await row(survivor).getByRole('button', {name:/打开战局/}).click();
    await page.locator('.workspace-clock').getByText('史料事件 2', {exact:true}).waitFor();
    if (pageErrors.length) throw Error('Uncaught errors during restart');
    return {coldProcess:true,removedNotRestored:true,survivor,survivorEntry:2,pageErrors};
  }
  if (health.session_count !== 0) throw Error('Use an empty checkpoint store for the fault probe');
  const receive = (path, method) => page.waitForResponse(r => r.url().split('?')[0] === api + path && r.request().method() === method);
  const block = async () => {
    if (!(await page.request.post(control)).ok()) throw Error('Could not block the test store');
  };
  const release = async () => {
    if (!(await page.request.delete(control)).ok()) throw Error('Could not restore the test store');
  };
  await page.getByRole('textbox', {name:'搜索战役'}).fill('第二次长沙');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button', {name:'阅读固定史料',exact:true}).click();
  const edition = page.locator('#replay-source-version');
  await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
  await edition.selectOption('1.2.4');
  const start = page.getByTestId('launch-start');
  try {
    await block();
    const [failedCreate] = await Promise.all([receive('/api/sessions/fixed-launch','POST'),start.click()]);
    if (failedCreate.status() !== 500 || (await failedCreate.json()).detail.code !== 'fixed_launch_not_saved')
      throw Error('Creation did not fail against the blocked store');
    await page.getByText(/无法创建本机存档，未登记新会话/).first().waitFor();
    if ((await read('/api/sessions')).sessions.length || await edition.inputValue() !== '1.2.4')
      throw Error('Failed create published a ghost or lost the chosen edition');
    await release();
    const [create] = await Promise.all([receive('/api/sessions/fixed-launch','POST'),start.click()]);
    if (!create.ok()) throw Error('Creation failed after restoring the directory');
    const {session_id:removed} = await create.json();
    await page.locator('.workspace-clock').getByText('史料事件 1', {exact:true}).waitFor();
    const savedId = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
    if (await savedId() !== removed) throw Error('Foreground archive was not selected');
    const params = create.request().postDataJSON();
    const secondId = await page.evaluate(()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join(''));
    const another = await page.request.post(api + '/api/sessions/fixed-launch',{data:{...params,launch_id:secondId}});
    if (!another.ok()) throw Error('Could not create a second independent archive');
    const {session_id:survivor} = await another.json();
    const other = '/api/sessions/' + survivor;
    if (!(await page.request.post(api + other + '/next',{data:{expected_turn:0}})).ok())
      throw Error('Could not advance the independent archive');
    const digest = (await read(other)).war_state.history_replay.dataset_hash;
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation', {name:'工作台菜单'}).getByRole('button', {name:'想定管理'}).click();
    await savedTab.click();
    await page.getByRole('button', {name:'删除战局 ' + removed}).click();
    const deletion = page.getByRole('dialog', {name:'删除已保存战局'});
    const confirm = deletion.getByRole('button', {name:'确认删除',exact:true});
    const target = '/api/sessions/' + removed;
    await block();
    const [failedDelete] = await Promise.all([receive(target,'DELETE'),confirm.click()]);
    if (failedDelete.status() !== 500 || (await failedDelete.json()).detail.code !== 'saved_session_delete_failed')
      throw Error('Delete did not report a definitive storage failure');
    await deletion.getByRole('alert').filter({hasText:'战局已保留'}).waitFor();
    if (await savedId() !== removed || (await read(target)).turn_count !== 0 ||
        !(await read('/api/sessions')).sessions.some(s => s.session_id === removed))
      throw Error('Failed deletion cleared the still-existing archive');
    await release();
    let drop = true;
    let deletedUpstream;
    const committed = new Promise(resolve => { deletedUpstream = resolve; });
    // Keep the independent progress read from confirming the missing file
    // before this probe can exercise reconciliation via the delete dialog.
    await page.route(api + target + '/progress', route => route.fulfill({status:200, json:{active:false,progress:{}},
      headers:{'access-control-allow-origin':'http://127.0.0.1:15174'}}));
    await page.route(url => url.origin + url.pathname === api + target, async route => {
      if (route.request().method() !== 'DELETE' || !drop) return route.continue();
      drop = false;
      const response = await route.fetch();
      deletedUpstream(response.status());
      await route.abort();
    });
    await confirm.click();
    if (await committed !== 200) throw Error('The real deletion was not committed');
    await deletion.getByRole('alert').filter({hasText:'未收到删除结果'}).waitFor();
    if (await savedId() !== removed) throw Error('Browser assumed success without a response');
    if (!await confirm.isDisabled()) throw Error('Browser allowed a second deletion before checking the result');
    const checked = page.waitForResponse(r => r.url() === api + target + '/progress?check=deletion' && r.request().method() === 'GET');
    const [status] = await Promise.all([checked,deletion.getByRole('button',{name:'核对删除结果',exact:true}).click()]);
    if (status.status() !== 404 || (await status.json()).detail.code !== 'saved_session_missing')
      throw Error('Read-only check after the lost response did not report a definitive missing archive');
    await deletion.waitFor({state:'hidden'});
    await row(removed).waitFor({state:'detached'});
    const remaining = await read(other);
    if (await savedId() !== null || remaining.turn_count !== 1 || remaining.war_state.history_replay.dataset_hash !== digest ||
        (await read('/api/sessions')).sessions.length !== 1 || pageErrors.length)
      throw Error('Deletion changed the surviving archive, pointer, or browser state');
    return {createFailureRetainsDraft:true,ghostRows:0,deleteStorageFailureRetainsArchive:true,
      lostResponseReconciled:true,removed,survivor,survivorEntry:2,pageErrors};
  } finally {
    await release();
  }
}
