// Isolated API on 18701 with a seeded, encrypted Qwen configuration.
async page => {
  const api = 'http://127.0.0.1:18701';
  const origin = 'http://127.0.0.1:15174';
  const ui = origin + '/?backend=' + api;
  const restore = await page.evaluate(() => new URLSearchParams(location.search).get('phase') === 'restore');
  const model = 'qwen3.8-flash-next-iq3_s';
  const errors = [];
  page.on('pageerror', error => errors.push(error.name));
  await page.goto(ui);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload();
  await page.getByRole('button', {name:'模型配置',exact:true}).click();
  const settings = page.getByRole('dialog', {name:'DSH · LLM配置'});
  const field = settings.locator('#llm-model');
  const password = settings.locator('#llm-key');
  const clearKey = settings.getByRole('checkbox', {name:'清除已有密钥（无鉴权vLLM）'});
  const timeout = settings.locator('#llm-timeout');
  const test = settings.getByRole('button', {name:'测试当前连接'});
  const save = settings.getByRole('button', {name:'保存配置'});
  await settings.getByText('当前生效：' + model, {exact:false}).waitFor();
  const read = async url => {
    const response = await page.request.get(api + url);
    if (!response.ok()) throw Error('Could not read isolated API: HTTP ' + response.status());
    return response.json();
  };
  const health = await read('/api/health');
  if (health.harness_started || health.session_count !== 0)
    throw Error('Use a fresh isolated API with no running harness or sessions');
  const before = await read('/api/llm/config');
  const checkMasked = value => {
    if ('api_key' in value || !value.api_key_configured || value.model !== model)
      throw Error('Model credentials exposed, lost, or linked to a different service');
  };
  checkMasked(before);
  if (await password.inputValue() || await field.inputValue() !== model)
    throw Error('The saved password or model was rendered incorrectly');
  const receive = (path, method) => page.waitForResponse(response =>
    response.url() === api + path && response.request().method() === method, {timeout:55000});
  let probes = 0;
  page.on('request', request => {
    if (request.url() === api + '/api/llm/test' && request.method() === 'POST') probes++;
  });
  const expectDraft = async () => {
    await settings.getByText('有未保存的更改。保存或撤销更改后可测试连接。').waitFor();
    if (!await test.isDisabled() || probes) throw Error('An unapplied draft could launch a connection test');
  };
  const reset = async () => {
    await settings.getByRole('button', {name:'撤销未保存更改'}).click();
    if (!await test.isEnabled() || await password.inputValue() || await field.inputValue() !== model)
      throw Error('Discarding a draft did not restore the saved configuration');
  };
  if (!restore) {
    if (before.timeout_seconds !== 45) throw Error('Seed the isolated configuration with a 45-second timeout');
    await field.fill('unapplied-model');
    await expectDraft();
    await reset();
    await settings.getByText('角色预算与运行控制', {exact:true}).click();
    const roleBudget = settings.locator('#budget-connection-test');
    await roleBudget.fill(await roleBudget.inputValue() === '1024' ? '1536' : '1024');
    await expectDraft();
    await reset();
    await clearKey.check();
    await expectDraft();
    await password.fill('unsaved-qa-placeholder');
    if (await clearKey.isChecked() || !await clearKey.isDisabled())
      throw Error('Replacing a key left the clear-key action active');
    await expectDraft();
    await reset();
    if (await clearKey.isChecked() || !await clearKey.isEnabled())
      throw Error('Discarding a replacement did not restore the neutral key state');
    const conflicts = await page.request.put(api + '/api/llm/config', {data:{
      base_url:before.base_url, model:before.model, timeout_seconds:45,
      api_key:'never-save-this-qa-placeholder', clear_api_key:true,
    }});
    if (conflicts.status() !== 422 || (await conflicts.text()).includes('never-save-this-qa-placeholder') ||
        !(await read('/api/llm/config')).api_key_configured)
      throw Error('Contradictory credentials payload changed the active configuration');
    await timeout.fill('70');
    await expectDraft();
    const path = api + '/api/llm/config';
    await page.route(path, route => route.fulfill({
      status:503, json:{detail:{code:'llm_config_write_rejected',message:'验收：加密配置暂时无法写入，原配置未改动'}},
      headers:{'access-control-allow-origin':origin},
    }), {times:1});
    const [blocked] = await Promise.all([receive('/api/llm/config','PUT'), save.click()]);
    if (blocked.status() !== 503) throw Error('Expected injected storage failure');
    await settings.getByRole('alert').filter({hasText:'原配置未改动'}).waitFor();
    if (await timeout.inputValue() !== '70' || (await read('/api/llm/config')).timeout_seconds !== 45)
      throw Error('Save failure lost the draft or switched the active configuration');
    await expectDraft();
    const [updated] = await Promise.all([receive('/api/llm/config','PUT'), save.click()]);
    if (!updated.ok()) throw Error('Retry did not save configuration: HTTP ' + updated.status());
    checkMasked(await updated.json());
    await settings.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
  }
  const current = await read('/api/llm/config');
  checkMasked(current);
  if (current.timeout_seconds !== 70 || await timeout.inputValue() !== '70' || await password.inputValue())
    throw Error('Saved timeout or masked key did not survive readback');
  const started = Date.now();
  const [connection] = await Promise.all([receive('/api/llm/test','POST'), test.click()]);
  const result = await connection.json();
  if (!connection.ok() || result.model_catalog_status !== 'listed' || result.transport !== 'DSH' ||
      result.model !== model || result.finish_reason !== 'completed')
    throw Error('Saved Qwen connection test failed: HTTP ' + connection.status());
  await settings.getByRole('status').filter({hasText:'DSH真实连接通过'}).waitFor();
  const after = await read('/api/health');
  if (!after.runtime?.connected || after.session_count !== health.session_count || probes !== 1 || errors.length)
    throw Error('Unexpected runtime, session, or browser state');
  return {restoredProcess:restore, draftFieldsChecked:restore ? [] : ['model','roleBudget','password','timeout'],
    keyConflictRejected:!restore,
    saveFailureRetry:!restore, timeout:current.timeout_seconds, keyMasked:true, model,
    actualDshProbe:true,catalog:result.model_catalog_status,milliseconds:Date.now()-started,
    sessionsUnchanged:true,pageErrors:errors};
}
