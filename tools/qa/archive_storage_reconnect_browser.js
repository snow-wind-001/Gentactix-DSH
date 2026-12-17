// Isolated cold-storage reconnect on port 18801. Keep the browser open between runs.
async page => {
  const api = 'http://127.0.0.1:18801', ui = 'http://127.0.0.1:15174/?backend='+api;
  const assert = (ok,message) => { if (!ok) throw Error(message); };
  assert(page.url().startsWith(ui),'Use the dedicated storage QA URL');
  const stage = await page.evaluate(()=>new URLSearchParams(location.search).get('stage'));
  const completedBlock = await page.evaluate(()=>window.__qaStorageReconnect||null);
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.status==='ok' && health.runtime?.enabled===false && !health.harness_started,'Use an isolated fixed reader');
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
  const recent = page.getByRole('tab',{name:/已保存战局/});
  const storageAlert=page.getByTestId('archive-storage-unavailable');
  const row = id => page.locator('[data-session-id="'+id+'"]');
  const entry = page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
  const selection = () => page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const open = id => row(id).getByRole('button',{name:/打开战局/}).click();
  const writes = [], errors = [];
  page.on('pageerror', e=>errors.push(e.message));
  page.on('request', r=>{
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  if (stage==='seed') {
    const launch = await page.evaluate(()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join(''));
    const ready=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:launch,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
    assert(ready.ok(),'Could not create archived reader fixture');
    const snapshot=await ready.json(), {session_id:id,archive_identity:identity}=snapshot;
    assert((await page.request.post(api+'/api/sessions/'+id+'/next',{data:{expected_turn:0}})).ok(),'Could not archive entry two');
    await page.reload();
    await recent.click();
    await open(id);
    await entry.waitFor();
    assert(await selection()===id && !writes.length && !errors.length,'Saved selection was not established');
    return {readyForBlocking:true,id,instance:identity.instance,source:identity.dataset_hash,entry:2,backendPid:health.build.pid};
  }
  assert(stage==='blocked','Open stage=seed then stage=blocked');
  const id=await selection();
  assert(id,'Saved pointer was not retained');
  if (completedBlock) {
    assert(completedBlock.id===id && completedBlock.pid===health.build.pid,
      'Recovery must reuse the browser and backend without restarting');
    const response=page.waitForResponse(r=>r.url()===api+'/api/sessions' && r.ok());
    await page.getByRole('button',{name:'重试读取存档',exact:true}).click();
    const json=await (await response).json();
    const archived=json.sessions.find(row=>row.session_id===id);
    assert(archived?.turn_count===1 && archived.archive_identity?.instance,
      'Retry did not load the original entry');
    await storageAlert.waitFor({state:'hidden'});
    await open(id);
    await entry.waitFor();
    assert(await selection()===id && !writes.length && !errors.length,'Read-only retry changed the archive or its selection');
    return {sameBackend:true,recoveredWithoutReload:true,id,instance:archived.archive_identity.instance,
      entry:2,pageWrites:writes.length,pageErrors:errors};
  }
  await recent.click();
  await storageAlert.waitFor();
  const failedList = await page.request.get(api+'/api/sessions');
  const failedRead = await page.request.get(api+'/api/sessions/'+id);
  for (const failure of [failedList,failedRead]) {
    assert(failure.status()===503 && (await failure.json()).detail.code==='saved_session_storage_unavailable',
      'Storage failure was treated as an empty list or a missing file');
  }
  assert(!await page.getByText(/暂无已保存战局/).isVisible() && !(await recent.innerText()).includes('0') &&
    await selection()===id && !writes.length && !errors.length,
    'An outage looked like an empty store, changed the saved selection or caused an exception');
  await page.evaluate(state=>{window.__qaStorageReconnect=state;},{id,pid:health.build.pid});
  return {readyForDirectoryRecovery:true,id,backendPid:health.build.pid,storageUnavailableNotEmpty:true,pageWrites:0,pageErrors:errors};
}
