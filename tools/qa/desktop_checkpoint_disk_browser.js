async (page, {api, sid, phase}) => {
  const assert = (condition, message) => { if (!condition) throw Error(message); };
  const actual = await page.evaluate(() => window.gentactix?.backendUrl);
  assert(actual === api && /^http:\/\/127\.0\.0\.1:\d+$/.test(api) && page.url().startsWith('file://'),
    'This probe must use the private packaged Electron window');
  const path = api + '/api/sessions/' + sid;
  const posts = [], errors = [];
  page.on('pageerror', error => errors.push(error.name));
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method())) posts.push(request.url());
  });
  const entry = n => page.locator('.workspace-clock').getByText('史料事件 ' + n, {exact:true});
  const next = page.getByRole('button', {name:'推进下一史料事件', exact:true});
  const ready = () => page.waitForFunction(() => document.querySelector('.advance-button')?.disabled === false);
  const snapshot = async () => {
    const response = await page.request.get(path);
    assert(response.ok(), 'The saved archive is unavailable');
    return response.json();
  };
  const submit = () => Promise.all([
    page.waitForResponse(response => response.url() === path + '/next' && response.request().method() === 'POST'),
    next.press('Enter'),
  ]);

  if (phase === 'prepare') {
    await page.getByRole('tab', {name:/已保存战局/}).click();
    await page.getByRole('button', {name:'刷新存档列表', exact:true}).click();
    await page.locator('[data-session-id="' + sid + '"]').locator('.open-battle').click();
  }
  let target = phase === 'saved' ? 2 : 1;
  await entry(target).waitFor();
  await ready();
  const initial = await snapshot();
  assert(initial.turn_count === target - 1 && !posts.length, 'A read changed the progress');
  let saveStatus = null;
  if (phase === 'fault') {
    const [failed] = await submit();
    saveStatus = failed.status();
    const {detail} = await failed.json();
    assert(saveStatus === 507 && detail.code === 'archive_storage_full' && /释放空间后重试/.test(detail.message) &&
      !/Errno|\.fixed\.tmp/.test(detail.message), 'The installed app must explain why the save failed');
    await page.getByText(detail.message, {exact:true}).first().waitFor();
    await ready();
    assert(await next.evaluate(button => document.activeElement === button), 'The retry lost keyboard focus');
  } else if (phase === 'retry') {
    const [saved] = await submit();
    saveStatus = saved.status();
    assert(saveStatus === 200, 'The explicit retry did not save');
    target = 2;
  }
  await entry(target).waitFor();
  const state = await snapshot();
  assert(state.turn_count === target - 1 && state.archive_identity.instance === initial.archive_identity.instance &&
    posts.length === (saveStatus === null ? 0 : 1) && !errors.length, 'Unexpected write, page error, or archive position');
  return {entry:target, writes:posts.length, pageErrors:errors, saveStatus, archiveInstance:state.archive_identity.instance};
}
