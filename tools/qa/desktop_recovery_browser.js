// Attach to the isolated Electron window using backend port 18746.
// Run with the owned process alive, then stopped with the port fixture
// running, then again after that fixture has stopped. Keep the page open.
async page => {
  const endpoint = 'http://127.0.0.1:18746';
  const entry = n => page.locator('.workspace-clock').getByText('史料事件 ' + n, {exact:true});
  const status = page.getByTestId('desktop-backend-recovery');
  const retry = status.getByRole('button', {name:'重启本机后端',exact:true});
  const advance = page.getByRole('button', {name:'推进下一史料事件',exact:true});
  const stored = await page.evaluate(() => window.__desktopRecoveryProbe ?? null);
  const read = async path => {
    const response = await page.request.get(endpoint + path);
    if (!response.ok()) throw Error('Unexpected local HTTP ' + response.status());
    return response.json();
  };
  if (!stored) {
    await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
    const health = await read('/api/health');
    if (health.harness_started || health.runtime?.enabled !== false ||
        (await page.evaluate(() => window.gentactix?.backendStatus?.()))?.phase !== 'ready')
      throw Error('Use the isolated offline Electron backend');
    let id = await page.evaluate(() => localStorage.getItem('gentactix-session'));
    if (!id) {
      const created = await page.request.post(endpoint + '/api/sessions', {data:{
        scenario:'桌面故障恢复测试',battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
        product_mode:'analysis',simulation_mode:'replay',historical_source_version:'1.2.4',history_source_only:true,
      }});
      if (!created.ok()) throw Error('Could not create an archive fixture');
      id = (await created.json()).session_id;
      if (!(await page.request.post(endpoint + '/api/sessions/' + id + '/init')).ok() ||
          !(await page.request.post(endpoint + '/api/sessions/' + id + '/next',{data:{expected_turn:0}})).ok())
        throw Error('Could not prepare the restart fixture');
      await page.evaluate(value => localStorage.setItem('gentactix-session', value),id);
      await page.reload();
    }
    await entry(2).waitFor();
    const saved = await read('/api/sessions/' + id);
    if (!saved.settings.history_source_only || saved.turn_count !== 1) throw Error('Expected a source reader at entry 2');
    const next = {id,pid:health.build.pid,digest:saved.war_state.history_replay.dataset_hash,phase:'crash'};
    await page.evaluate(value => { window.__desktopRecoveryProbe = value; }, next);
    return {readyForCrash:true,id,pid:next.pid,entry:2};
  }
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  if (stored.phase === 'crash') {
    await status.getByText('本机后端已退出。', {exact:true}).waitFor();
    await entry(2).waitFor();
    if (!(await advance.isDisabled())) throw Error('The dead backend still accepts a turn from the UI');
    const fixture = await read('/api/health');
    if (fixture.test_fixture !== 'unowned-desktop-listener') throw Error('Expected a separate health listener occupying the port');
    const blocked = await page.evaluate(async endpoint => {
      try { await fetch(endpoint + '/api/sessions'); return false; }
      catch { return true; }
    }, endpoint);
    if (!blocked) throw Error('Renderer reached an unowned process after crash');
    await retry.click();
    await status.getByText('本机端口被另一服务占用，未连接该服务。', {exact:true}).waitFor();
    if (!(await advance.isDisabled()) || pageErrors.length)
      throw Error('Port contention enabled an action or caused an uncaught error');
    await page.evaluate(() => { window.__desktopRecoveryProbe.phase = 'restart'; });
    return {crashDetected:true,archiveViewPreserved:true,foreignPortRejected:true,rendererRequestBlocked:true,pageErrors};
  }
  const posted = [];
  const nextPath = endpoint + '/api/sessions/' + stored.id + '/next';
  page.on('request', request => {
    if (request.url() === nextPath && request.method() === 'POST') posted.push(request.postDataJSON());
  });
  await retry.click();
  await status.waitFor({state:'detached'});
  await entry(2).waitFor();
  const health = await read('/api/health');
  const restored = await read('/api/sessions/' + stored.id);
  if (health.build.pid === stored.pid || health.harness_started || restored.turn_count !== 1 ||
      restored.war_state.history_replay.dataset_hash !== stored.digest || posted.length)
    throw Error('Recovery was not a new backend serving the original saved state without replay');
  const [advanced] = await Promise.all([
    page.waitForResponse(response => response.url() === nextPath && response.request().method() === 'POST'),
    advance.click(),
  ]);
  await entry(3).waitFor();
  if (!advanced.ok() || posted.length !== 1 || posted[0].expected_turn !== 1 || pageErrors.length)
    throw Error('The user could not read precisely the next source entry after recovery');
  await page.evaluate(() => { delete window.__desktopRecoveryProbe; });
  return {newBackendPid:health.build.pid,noAutomaticAdvance:true,savedEntryRestored:2,
    explicitReadReachedEntry:3,archiveIdentityKept:true,pageErrors};
}
