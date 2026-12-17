// Isolated fixed-reader import QA on port 18799. Baseline mode serves the prior UI.
async page => {
  const api = 'http://127.0.0.1:18799', origin = 'http://127.0.0.1:15174', ui = origin+'/?backend='+api;
  const baseline = page.url()===ui+'&baseline=1', narrow = page.url()===ui+'&width=390';
  const replacementCase = page.url()===ui+'&replacement=1';
  const assert = (ok,message) => { if (!ok) throw Error(message); };
  assert(baseline || narrow || replacementCase || page.url()===ui,'Open the isolated QA URL');
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Use the isolated reader backend');
  if (narrow) await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
  const dialog = page.getByRole('dialog',{name:'导入已保存战局'});
  const file = dialog.getByLabel('战局 JSON 文件',{exact:true});
  const confirm = dialog.getByRole('button',{name:'确认导入并打开',exact:true});
  const stop = dialog.getByTestId('import-stop-wait'), check = dialog.getByTestId('import-check-receipt');
  const saved = page.getByRole('tab',{name:/已保存战局/});
  const workbench = page.getByTestId('map-workbench');
  const alerts = dialog.getByTestId('import-error');
  const createPath = api+'/api/sessions/import';
  const writes = [], errors = [];
  page.on('request',r=>{
    if (r.url()===createPath && r.method()==='POST') writes.push(r.postDataJSON());
  });
  page.on('pageerror',e=>errors.push(e.message));
  const makePortable = async () => {
    const id = await page.evaluate(()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join(''));
    const opened = await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:id,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
    assert(opened.ok(),'Could not open archival fixture');
    const path = api+'/api/sessions/'+id.slice(0,12);
    assert((await page.request.post(path+'/next',{data:{expected_turn:0}})).ok(),'Could not advance fixture');
    const exported = await page.request.get(path+'/export?compact=true');
    assert(exported.ok() && (await page.request.delete(path)).ok(),'Could not prepare portable fixture');
    return {id:id.slice(0,12),path,raw:await exported.text()};
  };
  const openImport = () => page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
  const upload = async item => {
    await openImport();
    await file.evaluate((input,raw)=>{
      const dt=new DataTransfer();
      dt.items.add(new File([raw],'classroom.json',{type:'application/json'}));
      input.files=dt.files; input.dispatchEvent(new Event('change',{bubbles:true}));
    },item.raw);
    await dialog.getByTestId('import-preview').waitFor();
  };
  const first = await makePortable();
  await upload(first);
  let replied, released, done;
  const forwarded = new Promise(resolve=>{replied=resolve;});
  const latch = new Promise(resolve=>{released=resolve;});
  const finished = new Promise(resolve=>{done=resolve;});
  await page.route(createPath,async route=>{
    try {
      const response=await route.fetch();
      replied(response.status());
      await latch;
      await route.fulfill({response});
    } catch {replied(0);} finally {done();}
  },{times:1});
  try {
    const start = Date.now();
    await confirm.click();
    assert(await forwarded===200 && (await page.request.get(first.path)).ok(),'Original request did not commit');
    if (baseline) {
      await page.evaluate(()=>new Promise(resolve=>setTimeout(resolve,13100)));
      return {elapsedMs:Date.now()-start,dialogStillLocked:await dialog.getByRole('button',{name:'取消',exact:true}).isDisabled(),
        stopAvailable:await stop.isVisible(),readOnlyCheckAvailable:await check.isVisible()};
    }
    await stop.focus();
    await page.keyboard.press('Enter');
    await alerts.filter({hasText:'未收到本次导入的确认'}).waitFor();
    await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='import-check-receipt');
    await dialog.getByRole('button',{name:'关闭',exact:true}).click();
    await saved.click();
    await page.locator('[data-session-id="'+first.id+'"]').waitFor();
    await openImport();
    assert(await confirm.isDisabled() && await check.isEnabled(),'Reopening the dialog skipped reconciliation');
    const lookup=createPath+'/receipts/'+first.id+'/'+writes[0].import_request_id;
    if (replacementCase) {
      const original = await (await page.request.get(first.path)).json();
      assert((await page.request.delete(first.path)).ok(),'Could not replace original fixture');
      const newImport = await page.request.post(createPath,{data:{document_json:first.raw}});
      assert(newImport.ok() && (await newImport.json()).archive_identity.instance!==original.archive_identity.instance,
        'Same-file replacement reused original registration');
      const status = page.waitForResponse(r=>r.url()===lookup && r.status()===409);
      await check.click();
      assert((await (await status).json()).detail.code==='import_receipt_conflict','Replacement was not an authoritative conflict');
      await alerts.filter({hasText:'不属于本次导入'}).waitFor();
      assert(await confirm.isDisabled() && !await check.isVisible() && !await workbench.isVisible() &&
        writes.length===1 && (await page.request.get(first.path)).ok() && !errors.length,'Stale receipt affected the replacement');
      return {sameFileReplacementBlocked:true,browserImports:writes.length,uncaughtErrors:errors.length};
    }
    await page.route(lookup,route=>route.fulfill({status:404,json:{detail:'QA proxy route unavailable'},
      headers:{'access-control-allow-origin':origin}}),{times:1});
    await check.click();
    await alerts.filter({hasText:'暂时无法核对'}).waitFor();
    assert(await confirm.isDisabled() && writes.length===1,'Untyped 404 allowed a second upload');
    const status = page.waitForResponse(r=>r.url()===lookup && r.request().method()==='GET' && r.ok());
    await check.click();
    assert((await (await status).json()).state==='ready','Original receipt was not confirmed');
    await workbench.waitFor();
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    assert(writes.length===1,'Receipt verification retransmitted the file');
  } finally {released(); await finished;}

  const second = await makePortable();
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  await upload(second);
  await page.route(createPath,route=>route.abort(),{times:1});
  await confirm.click();
  await check.click();
  const retry = dialog.getByRole('button',{name:'用原请求重试导入',exact:true});
  await retry.waitFor();
  assert(writes.length===2 && (await page.request.get(second.path)).status()===404,'An unsent upload created a row');
  await retry.click();
  await workbench.waitFor();
  assert(writes.length===3 && writes[1].import_request_id===writes[2].import_request_id &&
    (await page.request.get(second.path)).ok() && !errors.length,'Explicit retry changed the ticket or sent extra writes');
  return {stoppedAndReopened:true,committedReconciledWithoutUpload:true,untyped404Preserved:true,
    missingRetriedWithSameTicket:true,narrow,browserImports:writes.length,uncaughtErrors:errors.length};
}
