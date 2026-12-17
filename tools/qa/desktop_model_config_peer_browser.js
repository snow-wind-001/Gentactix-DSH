// Runs against the two private frozen APIs owned by the desktop fixture.
async (page,{api,peer,phase}) => {
  const assert=(ok,message)=>{if (!ok) throw Error(message);};
  for (const endpoint of [api,peer].filter(Boolean))
    assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(endpoint),'Use isolated loopback endpoints');
  assert(await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the owned desktop backend');
  const route='/api/llm/config', errors=[], writes=[], statuses=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.url().slice(api.length));
  });
  const read=async endpoint=>{
    const response=await page.request.get(endpoint+route);
    assert(response.ok(),'Could not read private model settings');
    return response.json();
  };
  const nav=page.getByRole('navigation',{name:'应用菜单'});
  await nav.getByRole('button',{name:'模型配置',exact:true}).press('Enter');
  const dialog=page.getByRole('dialog',{name:'DSH · LLM配置'});
  const model=dialog.getByLabel('模型ID',{exact:true});
  const url=dialog.getByLabel('API Base URL',{exact:true});
  const timeout=dialog.getByLabel('超时（秒）',{exact:true});
  const key=dialog.locator('#llm-key');
  const apply=dialog.getByRole('button',{name:'保存配置',exact:true});
  const test=dialog.getByRole('button',{name:'测试当前连接',exact:true});
  await dialog.getByText('API Key · 已配置',{exact:true}).waitFor();
  assert(!await key.inputValue(),'The saved placeholder appeared in the key field');
  const before=await read(api);
  assert(!('api_key' in before),'The API must not return a key');
  const submit=async expected=>{
    const [response]=await Promise.all([
      page.waitForResponse(r=>r.url()===api+route && r.request().method()==='PUT'), apply.press('Enter'),
    ]);
    statuses.push(response.status());
    assert(response.status()===expected,`Expected HTTP ${expected} from Save, received ${response.status()}`);
  };
  if (phase==='warm') {
    assert(peer && peer!==api && before.model==='fixture-native-first' && before.timeout_seconds===69,
      'Use the prepared empty profile');
    await url.fill('http://127.0.0.1:0/v1');
    await timeout.fill('71');
    await submit(422);
    await dialog.getByRole('alert').filter({hasText:'端口须为1–65535'}).waitFor();
    assert(await test.isDisabled() && await timeout.inputValue()==='71','Invalid save lost a draft or enabled testing');
    assert(JSON.stringify(await read(api))===JSON.stringify(before),'Invalid save changed active settings');
    await url.fill(before.base_url);
    const peerState=await read(peer);
    const {base_url,context_window,max_tokens,max_steps,max_tool_calls,role_policies}=peerState;
    const published=await page.request.put(peer+route,{data:{base_url,context_window,max_tokens,max_steps,max_tool_calls,
      role_policies,model:'fixture-native-peer',timeout_seconds:69,api_key:'native-peer-fixture',
      expected_configuration_revision:peerState.configuration_revision}});
    assert(published.ok(),'The isolated peer could not save its update');
    await submit(409);
    const latest=dialog.getByRole('button',{name:'读取最新配置并核对草稿',exact:true});
    await latest.waitFor();
    assert(await apply.isDisabled() && await timeout.inputValue()==='71','Conflict did not retain the local timeout draft');
    await latest.press('Enter');
    await dialog.getByRole('status').filter({hasText:'已保留本窗口的修改'}).waitFor();
    assert(await model.inputValue()==='fixture-native-peer' && await timeout.inputValue()==='71','The correct draft did not survive reconciliation');
    await submit(200);
    await dialog.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
  }
  assert(await model.inputValue()==='fixture-native-peer' && await timeout.inputValue()==='71','Incorrect saved settings');
  assert(!await key.inputValue() && !errors.length,'The renderer exposed a key or raised a scripting error');
  assert(writes.every(target=>target===route) && writes.length===(phase==='warm'?3:0),'Unexpected mutation or provider test');
  return {phase,statuses,noPageErrors:true,maskedKey:true,providerRequests:0,writeCount:writes.length};
}
