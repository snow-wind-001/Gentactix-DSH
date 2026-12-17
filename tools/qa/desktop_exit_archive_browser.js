// The process lifecycle harness opens a fresh isolated profile and passes the action.
async (page, action = 'restore') => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const connection = await page.evaluate(() => ({desktop:window.gentactix?.backendUrl || '',
    web:new URLSearchParams(location.search).get('backend')}));
  const backend = connection.desktop || connection.web;
  assert((page.url().startsWith('file://') || page.url().startsWith('http://127.0.0.1:')) &&
    /^http:\/\/127\.0\.0\.1:\d+$/.test(backend), 'Use an isolated loopback reader window');
  const health = await (await page.request.get(backend + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started && (!connection.desktop || health.build?.launch_id),
    'Use an isolated backend with native runtime disabled');
  const errors = [];
  const writes = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', req => {
    if (req.method() === 'POST' && req.url().startsWith(backend + '/api/sessions'))
      writes.push(req.url().slice(backend.length));
  });
  const entry = n => page.locator('.workspace-clock').getByText('史料事件 ' + n, {exact:true});
  const next = page.getByRole('button', {name:'推进下一史料事件',exact:true});
  async function desktopProductIcon() {
    if (!page.url().startsWith('file://')) return;
    await page.waitForFunction(() => [...document.querySelectorAll('.product-mark img')].some(icon =>
      icon.naturalWidth > 0 && icon.currentSrc === new URL('./icons/gentactix.png',location.href).href));
  }
  if (action !== 'prepare') await entry(2).waitFor();
  let id = await page.evaluate(() => localStorage.getItem('gentactix-session'));
  if (action === 'prepare') {
    assert(!id, 'Profile must start without an active archive');
    await desktopProductIcon();
    await page.getByRole('textbox',{name:'搜索战役'}).fill('第二次长沙');
    await page.locator('.battle-option').first().click();
    await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
    await page.locator('#replay-source-version').selectOption('1.2.4');
    await page.getByTestId('launch-start').click();
    await entry(1).waitFor();
    id = await page.evaluate(() => localStorage.getItem('gentactix-session'));
  }
  assert(id, 'Archive must have a saved id');
  const path = '/api/sessions/' + id;
  if (action === 'prepare' || action === 'advance') {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url() === backend + path + '/next' && r.request().method() === 'POST'),
      next.click()
    ]);
    assert(response.ok() && response.request().postDataJSON().expected_turn === (action === 'prepare' ? 0 : 1),
      'Explicit archival advance did not commit from the saved position');
  }
  const target = action === 'advance' ? 3 : 2;
  await entry(target).waitFor();
  await desktopProductIcon();
  const response = await page.request.get(backend + path);
  assert(response.ok(), 'Could not read saved archive');
  const archive = await response.json();
  const digest = archive.war_state?.history_replay?.dataset_hash;
  assert(archive.settings.history_source_only && archive.turn_count === target - 1 && digest, 'Wrong committed archive');
  assert(archive.war_state.historical_initial?.version === '1.2.4', 'Archived edition changed');
  const expectedWrites = action === 'prepare' ? ['/api/sessions/fixed-launch', path + '/next'] :
    action === 'advance' ? [path + '/next'] : [];
  assert(JSON.stringify(writes) === JSON.stringify(expectedWrites), 'Unexpected archival write');
  assert(!errors.length, errors.join(', '));
  return {action,id,entry:target,digest,writes,pageErrors:errors};
}
