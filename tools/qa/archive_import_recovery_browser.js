// Run once against an empty reader API on 18740, restart that API with the
// same directory, and run again in the same browser page without reloading it.
async page => {
  const origin = 'http://127.0.0.1:15174';
  const api = 'http://127.0.0.1:18740';
  const previewUrl = api + '/api/sessions/import/preview';
  const importUrl = api + '/api/sessions/import';
  const rows = () => page.request.get(api + '/api/sessions').then(response => response.json());
  const pending = await page.evaluate(() => window.__qaImportRecovery ?? null);
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  const dialog = page.getByRole('dialog', {name:'导入已保存战局'});
  const file = dialog.getByLabel('战局 JSON 文件', {exact:true});
  const confirm = dialog.getByRole('button', {name:'确认导入并打开'});
  const check = dialog.getByTestId('import-check-receipt');
  const upload = async (name, raw) => file.evaluate((el, value) => {
    const selection = new DataTransfer();
    selection.items.add(new File([value.raw], value.name + '.json', {type:'application/json'}));
    el.files = selection.files;
    el.dispatchEvent(new Event('change', {bubbles:true}));
  }, {name,raw});
  if (pending) {
    const cold = (await rows()).sessions;
    if (cold.length !== 1 || cold[0].session_id !== pending.id || cold[0].turn_count !== 1)
      throw Error('Restart did not restore the committed file before the retry');
    const newPosts = [];
    page.on('request', r=>{if (r.url()===importUrl && r.method()==='POST') newPosts.push(r);});
    const [response] = await Promise.all([
      page.waitForResponse(r=>r.url()===importUrl+'/receipts/'+pending.id+'/'+pending.token && r.request().method()==='GET'),
      check.click(),
    ]);
    if (!response.ok() || (await response.json()).receipt?.session_id !== pending.id)
      throw Error('The read-only lookup did not recover the committed import after restart');
    await page.locator('.workspace-clock').getByText('史料事件 2', {exact:true}).waitFor();
    await dialog.waitFor({state:'hidden'});
    const saved = await page.evaluate(() => localStorage.getItem('gentactix-session'));
    const persisted = await (await page.request.get(api + '/api/sessions/' + pending.id)).json();
    const health = await (await page.request.get(api + '/api/health')).json();
    if (saved !== pending.id || persisted.war_state.history_replay.dataset_hash !== pending.digest ||
        health.session_count !== 1 || health.harness_started || pageErrors.length || newPosts.length)
      throw Error('Retry changed the archive, created a duplicate, or started a model');
    await page.evaluate(() => { delete window.__qaImportRecovery; });
    return {restarted:true,originalReceiptReadOnly:true,createdOnce:true,entry:2,archiveUnchanged:true,importPosts:newPosts.length,pageErrors};
  }
  await page.goto(origin + '/?backend=' + api);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload();
  const health = await (await page.request.get(api + '/api/health')).json();
  if (health.session_count !== 0 || health.harness_started || health.runtime?.enabled !== false)
    throw Error('Use a new isolated reader API');
  const fixtures = [];
  for (const [index, name] of ['待替换的史料', '应恢复的史料'].entries()) {
    const made = await page.request.post(api + '/api/sessions', {data:{
      scenario:name,battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis',simulation_mode:'replay',history_source_only:true,historical_source_version:'1.2.4',
    }});
    if (!made.ok()) throw Error('Could not create archive fixture');
    const {session_id:id} = await made.json();
    const path = api + '/api/sessions/' + id;
    if (!(await page.request.post(path + '/init')).ok() ||
        (index > 0 && !(await page.request.post(path + '/next', {data:{expected_turn:0}})).ok()))
      throw Error('Could not initialize archive fixture');
    const source = await (await page.request.get(path)).json();
    const download = await page.request.get(path + '/export?compact=true');
    if (!download.ok() || !(await page.request.delete(path)).ok()) throw Error('Could not prepare portable archive fixture');
    fixtures.push({id,name,raw:await download.text(),digest:source.war_state.history_replay.dataset_hash});
  }
  const [first, second] = fixtures;
  const open = () => page.getByRole('button', {name:'导入战局',exact:true}).click();
  await open();
  const cancel = dialog.getByRole('button', {name:'取消',exact:true});
  let nextPreviewHold;
  await page.route(previewUrl, async route => {
    if (!nextPreviewHold || route.request().method()!=='POST') return route.continue();
    const {ready,gate,delivered}=nextPreviewHold;
    nextPreviewHold=undefined;
    try {
      const response = await route.fetch();
      ready(response.status());
      await gate;
      await route.fulfill({response});
    } catch { ready(0); }
    finally { delivered(); }
  });
  function holdPreview() {
    let release, ready, delivered;
    const gate = new Promise(resolve => { release = resolve; });
    const arrived = new Promise(resolve => { ready = resolve; });
    const finished = new Promise(resolve => { delivered = resolve; });
    nextPreviewHold={ready,gate,delivered};
    return {arrived,release,finished};
  }
  const preview = dialog.getByTestId('import-preview');
  const firstHold = holdPreview();
  try {
    await upload(first.name, first.raw);
    if (await firstHold.arrived !== 200 || !await file.isEnabled() || !await cancel.isEnabled() || !await confirm.isDisabled())
      throw Error('The pending file validation blocks changing the choice or allows confirmation too early');
    await upload(second.name, second.raw);
    await preview.getByText(second.id, {exact:false}).waitFor();
  } finally {
    firstHold.release();
  }
  await firstHold.finished;
  if (await preview.getByText(first.id, {exact:false}).count()) throw Error('An old response replaced the latest file');
  const closeHold = holdPreview();
  try {
    await upload(first.name, first.raw);
    if (await closeHold.arrived !== 200) throw Error('Could not hold the validation being cancelled');
    await cancel.click();
    await dialog.waitFor({state:'hidden'});
  } finally {
    closeHold.release();
  }
  await closeHold.finished;
  await open();
  if (await preview.count() || !await confirm.isDisabled() || (await rows()).sessions.length)
    throw Error('Closing during preview resurrected an old selection or wrote a checkpoint');
  await upload(second.name, second.raw);
  await preview.getByText(second.id, {exact:false}).waitFor();
  let committed;
  const acknowledgedUpstream = new Promise(resolve => { committed = resolve; });
  let drop = true;
  await page.route(importUrl, async route => {
    if (!drop || route.request().method() !== 'POST') return route.continue();
    drop = false;
    const response = await route.fetch();
    const {import_request_id:token} = route.request().postDataJSON();
    committed({code:response.status(), token});
    await route.abort();
  });
  await confirm.click();
  const receipt = await acknowledgedUpstream;
  if (receipt.code !== 200 || !receipt.token) throw Error('The first import did not create a durable receipt');
  await dialog.getByRole('alert').filter({hasText:'未收到本次导入的确认'}).waitFor();
  const after = (await rows()).sessions;
  if (after.length !== 1 || after[0].session_id !== second.id || pageErrors.length)
    throw Error('Lost response created the wrong archive or generated an unhandled error');
  await page.evaluate(value => { window.__qaImportRecovery = value; },
    {id:second.id,digest:second.digest,token:receipt.token});
  return {swappedDuringValidation:true,oldPreviewIgnored:true,closedWhileValidating:true,previewDidNotWrite:true,
    firstResponseCommittedButLost:true,readyForProcessRestart:true,pageErrors};
}
