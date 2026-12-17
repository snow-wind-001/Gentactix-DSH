// Uses an isolated local configuration with no provider or models called.
async page => {
  const origin = 'http://127.0.0.1:15174', api = 'http://127.0.0.1:18792';
  const url = origin + '/?backend=' + api;
  const baseline = page.url() === url + '&baseline=1';
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  assert(baseline || page.url()===url, 'Use the isolated model settings QA page');
  const configPath = api + '/api/llm/config', testPath = api + '/api/llm/test';
  const before = await (await page.request.get(api + '/api/health')).json();
  assert(!before.harness_started && before.runtime?.enabled === false && before.session_count === 0,
    'Use an isolated configuration with no model calls or running sessions');
  const model = 'isolated-config-fixture', replacement = 'isolated-edited-fixture';
  const configured = await page.request.put(configPath,{data:{
    base_url:'http://127.0.0.1:18998/v1',model,timeout_seconds:10,max_tokens:8192,
  }});
  assert(configured.ok() && !(await configured.json()).api_key_configured, 'Could not seed the isolated empty-key config');
  const asConfig = async () => (await (await page.request.get(configPath)).json());
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const launcher = page.getByRole('navigation',{name:'应用菜单'});
  const configure = launcher.getByRole('button',{name:'模型配置',exact:true});
  const dialog = page.getByRole('dialog',{name:'DSH · LLM配置'});
  const load = dialog.getByRole('button',{name:'重新读取配置',exact:true});
  const save = dialog.getByRole('button',{name:'保存配置',exact:true});
  const test = dialog.getByRole('button',{name:'测试当前连接',exact:true});
  const stop = dialog.getByRole('button',{name:'停止等待',exact:true});
  const doneButton = dialog.getByRole('button',{name:'完成',exact:true});
  const modelField = dialog.getByLabel('模型ID',{exact:true});
  const alert = dialog.getByRole('alert');
  async function gate(path, method, synthetic) {
    let seen, release, finished;
    const started = new Promise(resolve => { seen = resolve; });
    const latch = new Promise(resolve => { release = resolve; });
    const done = new Promise(resolve => { finished = resolve; });
    await page.route(path, async route => {
      if (route.request().method() !== method) return route.continue();
      try {
        const response = synthetic ? null : await route.fetch();
        seen(response?.status() ?? 200);
        await latch;
        if (response) await route.fulfill({response});
        else await route.fulfill({status:200,json:synthetic,headers:{'access-control-allow-origin':origin}});
      } catch { seen(0); } finally { finished(); }
    },{times:1});
    return {started,release,done};
  }
  const synthetic = {ok:true,model:'late-or-cancelled-result',model_catalog_status:'listed'};
  if (baseline) {
    await configure.click();
    await modelField.waitFor();
    const slow = await gate(testPath,'POST',synthetic);
    await test.click();
    try {
      assert(await slow.started===200, 'Cannot withhold the isolated response');
      const hasStopButton = await stop.isVisible();
      await doneButton.click();
      await dialog.waitFor({state:'hidden'});
      return {hasStopButton, closedButStillBusy:await launcher.getByRole('button',{name:'导入战局',exact:true}).isDisabled()};
    } finally { slow.release(); await slow.done; }
  }

  const slowLoad = await gate(configPath,'GET');
  await page.reload({waitUntil:'domcontentloaded'});
  await configure.click();
  try {
    assert(await slowLoad.started===200, 'Could not capture a real read');
    await alert.filter({hasText:'读取模型配置超时'}).waitFor({timeout:12000});
    assert(await load.isEnabled(), 'Timed-out read left reload disabled');
  } finally { slowLoad.release(); await slowLoad.done; }
  await load.click();
  await modelField.waitFor();
  assert(await modelField.inputValue()===model, 'Retry did not restore the saved config');

  const slowSave = await gate(configPath,'PUT');
  await modelField.fill(replacement);
  await save.click();
  try {
    assert(await slowSave.started===200 && (await asConfig()).model===replacement,
      'Fixture did not commit a real save before withholding the response');
    await alert.filter({hasText:'未确认保存结果'}).waitFor({timeout:16000});
    assert(await modelField.inputValue()===replacement && await test.isDisabled() && await save.isDisabled(),
      'Unconfirmed save discarded the draft, reported success, or allowed stale testing');
  } finally { slowSave.release(); await slowSave.done; }
  await doneButton.click();
  await configure.click();
  assert(await modelField.inputValue()===replacement && await test.isDisabled(), 'Reopening silently discarded the unconfirmed draft');
  await dialog.getByRole('button',{name:'读取当前配置并核对保存结果',exact:true}).click();
  await dialog.getByRole('status').filter({hasText:'已读取当前生效配置'}).waitFor();
  assert(await modelField.inputValue()===replacement && await test.isEnabled(), 'Could not confirm the already committed save');

  const cancelled = await gate(testPath,'POST',synthetic);
  await test.click();
  try {
    assert(await cancelled.started===200, 'Could not simulate an ongoing connection test');
    await stop.click();
    await dialog.getByText(/已停止等待，本次不显示结果/).waitFor();
    assert(await test.isEnabled(), 'Stopping the wait did not re-enable testing');
  } finally { cancelled.release(); await cancelled.done; }
  assert(!await dialog.getByText(/late-or-cancelled-result/).isVisible(), 'A cancelled response displayed a connection success');

  const closed = await gate(testPath,'POST',synthetic);
  await test.click();
  try {
    assert(await closed.started===200, 'Could not simulate a second ongoing test');
    await doneButton.click();
    await dialog.waitFor({state:'hidden'});
    await launcher.getByRole('button',{name:'导入战局',exact:true}).waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('nav button')].some(el =>
      el.textContent === '导入战局' && !el.disabled && !!el.offsetParent));
  } finally { closed.release(); await closed.done; }
  await configure.click();
  await modelField.waitFor();
  const complete = (body) => page.route(testPath, route => route.fulfill({status:200,json:body,
    headers:{'access-control-allow-origin':origin}}),{times:1});
  await complete({ok:false,model:replacement});
  await test.click();
  await alert.filter({hasText:'未收到可确认的连接测试结果'}).waitFor();
  const timed = await gate(testPath,'POST',synthetic);
  const begun = Date.now();
  await test.click();
  try {
    assert(await timed.started===200, 'Could not withhold the test response through its deadline');
    await alert.filter({hasText:'连接测试等待超时'}).waitFor({timeout:28000});
    assert(await test.isEnabled(), 'Test deadline left the UI locked');
  } finally { timed.release(); await timed.done; }
  const testTimeoutMs = Date.now()-begun;
  assert(!await dialog.getByText(/late-or-cancelled-result/).isVisible(), 'A timed-out response became a success');
  await complete({ok:true,model:replacement,model_catalog_status:'listed',
    configuration_revision:(await asConfig()).configuration_revision});
  await test.click();
  await dialog.getByText('DSH真实连接通过，服务清单已列出 ' + replacement + '。',{exact:true}).waitFor();
  const latest = await asConfig(), after = await (await page.request.get(api + '/api/health')).json();
  assert(!latest.api_key_configured && !('api_key' in latest) && !after.harness_started && after.session_count===0 &&
    !errors.length, 'Test contacted a provider, created a session, exposed credentials, or threw');
  return {readTimeoutAndRetry:true,unconfirmedSaveRetained:true,explicitSaveReconciled:true,cancelledResultIgnored:true,
    closingReleasedApp:true,unconfirmed200Rejected:true,testTimeoutMs,providerCalled:false,uncaughtErrors:errors.length};
}
