// Uses three real connection tests. Configure the isolated API at port 18701 first.
async page => {
  const ui = 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18701';
  const api = 'http://127.0.0.1:18701';
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  await page.goto(ui);
  const click = page.getByRole('button', {name:'模型配置',exact:true});
  await click.click();
  const settings = page.getByRole('dialog', {name:'DSH · LLM配置'});
  const field = settings.locator('#llm-model');
  const model = 'qwen3.8-flash-next-iq3_s';
  await settings.getByText('当前生效：'+model,{exact:false}).waitFor();
  if (await field.inputValue() !== model || await settings.locator('#llm-key').inputValue()) throw Error('Model or key display mismatch');
  const initial = await (await page.request.get(api+'/api/health')).json();
  const results = [];
  for (let retry=0; retry<3; retry++) {
    const started = Date.now();
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url() === api+'/api/llm/test' && r.request().method() === 'POST', {timeout:55000}),
      settings.getByRole('button', {name:'测试当前连接'}).click(),
    ]);
    const answer = await response.json();
    if (!response.ok() || !answer.ok || answer.model !== model || answer.transport !== 'DSH' ||
        answer.finish_reason !== 'completed' || answer.model_catalog_status !== 'listed')
      throw Error('Live DSH connection did not pass for the listed model; HTTP ' + response.status());
    await settings.getByRole('status').filter({hasText:'DSH真实连接通过'}).waitFor();
    results.push({cold:retry===0 && !initial.harness_started,seconds:(Date.now()-started)/1000,
      status:response.status(), finish:answer.finish_reason, catalog:answer.model_catalog_status});
  }
  const health = await (await page.request.get(api+'/api/health')).json();
  if (!health.runtime?.connected || !health.harness_started) throw Error('Native runtime never became ready');
  if (health.session_count !== initial.session_count) throw Error('Connection testing changed session count');
  if (pageErrors.length) throw Error('Uncaught page errors while testing model connection');
  return {model, attempts:results, coldStartConfirmed:!initial.harness_started, runtimeConnected:health.runtime.connected,
    sessionCountUnchanged:true, keyFieldBlank:true, pageErrors};
}
