// Real isolated configuration writes in two browser windows; no model calls.
async page => {
  const origin = 'http://127.0.0.1:15174', api = 'http://127.0.0.1:18794';
  const url = origin + '/?backend=' + api, baseline = page.url()===url+'&baseline=1';
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  assert(baseline || page.url()===url, 'Open the isolated settings QA URL');
  const configPath = api + '/api/llm/config', testPath = api + '/api/llm/test';
  const health = async () => (await (await page.request.get(api + '/api/health')).json());
  const before = await health();
  assert(before.session_count===0 && before.runtime?.enabled===false && !before.harness_started, 'Use an isolated API');
  const seed = await page.request.put(configPath,{data:{
    base_url:'http://127.0.0.1:18998/v1',model:'isolated-before',timeout_seconds:45,max_tokens:8192,
  }});
  assert(seed.ok() && !(await seed.json()).api_key_configured, 'Could not seed a keyless configuration');
  const read = async () => (await (await page.request.get(configPath)).json());
  const context = page.context();
  const second = await context.newPage();
  await context.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const errors = [];
  for (const tab of [page,second]) tab.on('pageerror', error => errors.push(error.message));
  const dialog = tab => tab.getByRole('dialog',{name:'DSH · LLM配置'});
  const model = tab => dialog(tab).getByLabel('模型ID',{exact:true});
  const timeout = tab => dialog(tab).getByLabel('超时（秒）',{exact:true});
  const endpoint = tab => dialog(tab).getByLabel('API Base URL',{exact:true});
  const key = tab => dialog(tab).locator('#llm-key');
  const save = tab => dialog(tab).getByRole('button',{name:'保存配置',exact:true});
  const test = tab => dialog(tab).getByRole('button',{name:'测试当前连接',exact:true});
  const merge = tab => dialog(tab).getByRole('button',{name:'读取最新配置并核对草稿',exact:true});
  const open = async tab => {
    await tab.goto(url + (baseline ? '&baseline=1' : ''),{waitUntil:'domcontentloaded'});
    await tab.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'模型配置'}).click();
    await model(tab).waitFor();
  };
  const submit = async tab => {
    const [response] = await Promise.all([tab.waitForResponse(r => r.url()===configPath&&r.request().method()==='PUT'), save(tab).click()]);
    return response;
  };
  const rejected = async (response, tab) => {
    assert(response.status()===409 && (await response.json()).detail.code==='llm_config_revision_changed',
      'Expected a typed stale settings response');
    await dialog(tab).getByRole('alert').filter({hasText:'其他窗口或后端已更新模型配置'}).waitFor();
    assert(await save(tab).isDisabled() && await test(tab).isDisabled(), 'Stale config is still actionable');
  };
  try {
    await open(page);
    await open(second);
    await timeout(second).fill('70');
    await model(page).fill('isolated-new-model');
    assert((await submit(page)).ok(), 'First window could not save its model');
    const stale = await submit(second);
    if (baseline) return {staleSaveStatus:stale.status(), newerModelOverwritten:(await read()).model==='isolated-before'};

    await rejected(stale,second);
    const old = (await read()).configuration_revision;
    assert((await read()).model==='isolated-new-model' && await timeout(second).inputValue()==='70',
      'Conflict changed the saved settings or erased the draft');
    await merge(second).click();
    await dialog(second).getByRole('status').filter({hasText:'已读取最新配置'}).waitFor();
    assert(await model(second).inputValue()==='isolated-new-model' && await timeout(second).inputValue()==='70',
      'Reload did not merge only the field edited in this window');
    assert((await submit(second)).ok() && (await read()).timeout_seconds===70 &&
      (await read()).configuration_revision!==old, 'Explicit retry did not save the merged config');

    // First window is still reading an earlier revision. A connection test
    // from it must be rejected before calling the configured loopback stub.
    const [probe] = await Promise.all([page.waitForResponse(r => r.url()===testPath && r.request().method()==='POST'),test(page).click()]);
    await rejected(probe,page);
    await merge(page).click();
    await dialog(page).getByRole('status').filter({hasText:'已读取最新配置'}).waitFor();
    assert(await timeout(page).inputValue()==='70', 'Test conflict did not reload the current timeout');

    await key(second).fill('synthetic-local-draft-placeholder');
    await timeout(second).fill('88');
    await endpoint(page).fill('http://127.0.0.1:18999/v1');
    await timeout(page).fill('82');
    assert((await submit(page)).ok(), 'Could not change the isolated destination');
    await rejected(await submit(second),second);
    await merge(second).click();
    await dialog(second).getByRole('status').filter({hasText:'地址已变更，请重新填写密钥'}).waitFor();
    await dialog(second).getByRole('status').filter({hasText:'另一窗口也修改了超时'}).waitFor();
    assert(await key(second).inputValue()==='' && await endpoint(second).inputValue()==='http://127.0.0.1:18999/v1',
      'An unsaved credential was attached to a different destination');
    const config = await read(), after = await health();
    assert(config.timeout_seconds===82 && await timeout(second).inputValue()==='88', 'Overlapping draft was silently saved or erased');
    assert(!config.api_key_configured && !('api_key' in config) && !after.harness_started &&
      after.session_count===0 && !errors.length, 'Credential exposure, model call, or unhandled browser error');
    return {staleSaveBlocked:true,draftRetained:true,disjointEditsMerged:true,overlapFlagged:true,staleTestBlocked:true,
      keyDraftNotTransferred:true,providerNotCalled:true,uncaughtErrors:errors.length};
  } finally { await second.close(); }
}
