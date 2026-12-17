// Use an isolated API at 18744 with an unreadable test vault, no native
// runtime, and no local optional simulator files. No model is executed.
async page => {
  const api = 'http://127.0.0.1:18744';
  const origin = 'http://127.0.0.1:15174';
  const url = origin + '/?backend=' + api;
  const width = Number(await page.evaluate(() => new URLSearchParams(location.search).get('width'))) || 1440;
  await page.setViewportSize({width,height:900});
  await page.unroute(api + '/api/health');
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const real = await (await page.request.get(api + '/api/health')).json();
  if (real.status !== 'ok' || real.model_config?.ready !== false || real.harness_started ||
      real.afsim?.available !== false || real.runtime?.enabled !== false)
    throw Error('Expected an isolated offline backend with a broken test vault and absent optional components');
  const pageErrors = [];
  const createRequests = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  page.on('request', request => {
    if ([api+'/api/sessions',api+'/api/sessions/fixed-launch'].includes(request.url()) && request.method()==='POST')
      createRequests.push(request.postDataJSON());
  });
  await page.goto(url);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload();
  const runtimeLabel = page.getByTestId('launch-runtime-status');
  await runtimeLabel.filter({hasText:'模型配置不可用'}).waitFor();
  await page.getByRole('textbox', {name:'搜索战役'}).fill('第二次长沙');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button', {name:'阅读固定史料',exact:true}).click();
  const version = page.locator('#replay-source-version');
  await version.locator('option[value="1.2.4"]').waitFor({state:'attached'});
  await version.selectOption('1.2.4');
  const start = page.getByTestId('launch-start');
  const executor = page.getByTestId('execution-backend');
  const afsimOption = executor.locator('option[value="afsim"]');
  const reason = page.getByTestId('afsim-verification-gap');
  if (!await start.isEnabled()) throw Error('Broken model blocked the fixed archive');
  await executor.selectOption('narrative');
  await reason.filter({hasText:'本机缺少 AFSIM 运行组件'}).waitFor();
  const blocked = page.getByTestId('launch-error').filter({hasText:'加密配置无法读取'});
  await blocked.waitFor();
  if (!(await start.isDisabled()) || !(await afsimOption.isDisabled()) || createRequests.length)
    throw Error('Broken configuration enabled an execution path');
  await blocked.getByRole('button', {name:'打开模型配置'}).click();
  const dialog = page.getByRole('dialog', {name:'DSH · LLM配置'});
  await dialog.getByRole('alert').filter({hasText:'加密配置无法读取'}).waitFor();
  if (await dialog.locator('#llm-key').inputValue()) throw Error('Credential field should remain blank');
  await dialog.getByRole('button', {name:'关闭模型配置'}).click();
  const ready = {...real, model_config:{ready:true,error:''}};
  const available = {available:true,verified:false,mode:'fixture-status-only',missing:[]};
  const native = {enabled:true,connected:false,ptc:false};
  let responseBody = ready;
  await page.route(api + '/api/health', route => responseBody === null ? route.abort() : route.fulfill({json:responseBody}));
  const refreshButton = page.getByRole('button', {name:'重新检查运行状态',exact:true});
  const check = async(body, text) => {
    responseBody = body;
    await refreshButton.click();
    await reason.filter({hasText:text}).waitFor();
    if (!(await afsimOption.isDisabled())) throw Error('Incomplete runtime status enabled AFSIM');
  };
  const partial = {...ready, afsim:{...available,verified:true}};
  delete partial.runtime;
  await check(partial, '未报告 DSH 原生运行时状态');
  await check({...ready, afsim:available, runtime:native},'本机执行尚未验证');
  await check({...ready, afsim:{...available,available:false,probe_error:true},runtime:native},'暂时无法确认 AFSIM 组件状态');
  await check({...ready, afsim:{...available,available:false,mode:'unsupported'},runtime:native},'当前系统不支持');
  await check({...ready, afsim:{...available,verified:true}},'DSH 原生运行时已关闭');
  responseBody = {...ready,afsim:{...available,verified:true},runtime:native};
  await refreshButton.click();
  await runtimeLabel.filter({hasText:'原生插件待启动'}).waitFor();
  await reason.waitFor({state:'hidden'});
  if (!(await afsimOption.isEnabled()) || await executor.inputValue() !== 'narrative')
    throw Error('A status-only refresh silently changed the selected executor');
  // Select a simulated previously verified option, but never submit it.
  await executor.selectOption('afsim');
  responseBody = null;
  await refreshButton.click();
  await runtimeLabel.filter({hasText:'运行状态未知'}).waitFor();
  if (!(await start.isDisabled()) || await executor.inputValue() !== 'afsim' || createRequests.length)
    throw Error('A stale choice started a request or silently fell back to another executor');
  await executor.selectOption('source');
  const [created] = await Promise.all([
    page.waitForResponse(r => r.url() === api + '/api/sessions/fixed-launch' && r.request().method() === 'POST'), start.click(),
  ]);
  if (!created.ok() || createRequests.length !== 1 || (await created.json()).settings.history_source_only !== true ||
      createRequests[0].source_version !== '1.2.4')
    throw Error('An unsupported mode was submitted or the fixed archive failed to open');
  await page.locator('.workspace-clock').getByText('史料事件 1', {exact:true}).waitFor();
  const final = await (await page.request.get(api + '/api/health')).json();
  if (final.harness_started || pageErrors.length) throw Error('Fault test unexpectedly started a model or caused an uncaught page error');
  return {width,brokenModelBlocked:true,credentialMasked:true,missingComponentExplained:true,
    partialRuntimeBlocked:true,unverifiedBlocked:true,probeErrorExplained:true,unsupportedExplained:true,
    nativeDisabledExplained:true,noImplicitExecutorSwitch:true,disconnectBlockedStaleChoice:true,
    fixedArchiveWorksWithoutHealth:true,onlySourceCreateRequest:true,pageErrors};
}
