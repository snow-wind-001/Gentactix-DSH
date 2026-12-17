// Run against the isolated fixed-reader API on 18736 and Vue preview on 15174.
async page => {
  const origin = 'http://127.0.0.1:15174';
  const server = 'http://127.0.0.1:18736';
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  const width = Number(await page.evaluate(() => new URLSearchParams(location.search).get('width'))) || 1440;
  await page.setViewportSize({width,height:900});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route => route.abort());
  await page.goto(origin + '/?backend=' + server);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload();
  const health = await (await page.request.get(server + '/api/health')).json();
  if (health.harness_started || health.runtime?.enabled !== false) throw Error('Use the isolated reader API');
  await page.getByRole('textbox', {name:'搜索战役'}).fill('第二次长沙');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button', {name:'阅读固定史料',exact:true}).click();
  const edition = page.locator('#replay-source-version');
  await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
  await edition.selectOption('1.2.4');
  const [created] = await Promise.all([
    page.waitForResponse(r => r.url() === server + '/api/sessions/fixed-launch' && r.request().method() === 'POST'),
    page.getByTestId('launch-start').click(),
  ]);
  if (!created.ok()) throw Error('Archive fixture setup failed');
  const {session_id:id} = await created.json();
  const address = server + '/api/sessions/' + id;
  const snapshot = async () => (await (await page.request.get(address)).json());
  const entry = number => page.locator('.workspace-clock').getByText('史料事件 ' + number, {exact:true});
  const next = page.getByRole('button', {name:'推进下一史料事件'});
  await entry(1).waitFor();
  const snapshot0 = await snapshot();
  const digest = snapshot0.war_state.history_replay.dataset_hash;
  const idle = await (await page.request.get(address + '/progress')).json();
  if (idle.active) throw Error('The archive initialization is still in progress');
  // Simulates the other tab's quick commit falling entirely between progress polls.
  await page.route(address + '/progress', route => route.fulfill({json:idle,
    headers:{'access-control-allow-origin':origin}}));
  const externallyAdvance = async expected => {
    const response = await page.request.post(address + '/next', {data:{expected_turn:expected}});
    if (!response.ok() || (await response.json()).turn_count !== expected + 1)
      throw Error('Independent reader did not commit just one entry');
  };
  await externallyAdvance(0);
  await entry(1).waitFor();
  await page.getByTestId('analysis-tab-history').click();
  const history = page.getByTestId('history-replay');
  await history.getByText('查找史料条目', {exact:true}).click();
  const pick = n => history.getByRole('button', {name:'查看第 ' + n + ' 条史料',exact:true});
  const heading = history.getByTestId('archival-preview-heading').filter({hasText:'第 4 条'});
  const previewUrl = cursor => address + '/history-events/' + cursor + '?dataset_hash=' + digest + '&*';
  const [result] = await Promise.all([page.waitForResponse(previewUrl(3)), pick(4).click()]);
  const reply = await result.json();
  if (!result.ok() || reply.committed_cursor !== 1 || reply.replay.dataset_hash !== digest)
    throw Error('Preview returned mismatched identity or saved position');
  await heading.waitFor();
  await history.getByText('打开预览时，阅读进度已保存于第 2 条。').waitFor();
  if ((await snapshot()).turn_count !== 1) throw Error('Opening preview changed the saved cursor');
  await page.route(previewUrl(4), async route => {
    const source = await route.fetch();
    await route.fulfill({response:source, json:{...await source.json(), readonly:false}});
  }, {times:1});
  await pick(5).click();
  await history.getByRole('alert').filter({hasText:'返回的史料条目与当前档案不符'}).waitFor();
  if (!await heading.isVisible()) throw Error('An invalid preview displaced the last valid entry');
  await page.route(address, route => route.fulfill({status:503,json:{detail:'验收：存档读取暂不可用'},
    headers:{'access-control-allow-origin':origin}}), {times:1});
  const close = history.getByRole('button', {name:'返回已保存位置'});
  await close.click();
  await history.getByRole('alert').filter({hasText:'暂时无法核对已保存位置'}).waitFor();
  if (!await heading.isVisible()) throw Error('Failed synchronization discarded the preview');
  await close.click();
  await entry(2).waitFor();
  await heading.waitFor({state:'detached'});
  await page.waitForFunction(() => document.activeElement?.getAttribute('aria-label') === '查看第 4 条史料');
  await externallyAdvance(1);
  let pageWrites = 0;
  page.on('request', request => {
    if (request.url() === address + '/next' && request.method() === 'POST') pageWrites++;
  });
  const listenForNext = () => page.waitForResponse(r => r.url() === address + '/next' && r.request().method() === 'POST');
  const [conflict] = await Promise.all([listenForNext(), next.click()]);
  if (conflict.status() !== 409 || conflict.request().postDataJSON().expected_turn !== 1 ||
      (await conflict.json()).detail.code !== 'archive_cursor_changed')
    throw Error('The stale write did not produce the expected version conflict');
  await entry(3).waitFor();
  await page.getByRole('alert').filter({hasText:'本次没有推进'}).waitFor();
  if (pageWrites !== 1 || (await snapshot()).turn_count !== 2)
    throw Error('Conflict recovery advanced automatically or wrote twice');
  const [advance] = await Promise.all([listenForNext(), next.click()]);
  if (!advance.ok() || advance.request().postDataJSON().expected_turn !== 2) throw Error('Explicit retry did not use the refreshed cursor');
  await entry(4).waitFor();
  const final = await snapshot();
  if (pageWrites !== 2 || final.turn_count !== 3 || final.war_state.history_replay.dataset_hash !== digest ||
      final.war_state.historical_initial.version !== '1.2.4' || pageErrors.length)
    throw Error('Final cursor, archive identity, or browser state is incorrect');
  return {width,readOnlyPreviewAfterExternalAdvance:true,unsafePreviewRejected:true,previewRetainedAfterSyncFailure:true,
    savedPositionSyncedAndFocusRestored:true,staleWriteStatus:409,noImplicitWrite:true,explicitRetryReachedEntry:4,
    archiveVersionUnchanged:true,pageErrors};
}
