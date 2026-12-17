async (page,{api,phase,archive,oldId,baseline,id,instance,requestId,hold=false})=>{
  const ensure=(value,message)=>{if(!value) throw Error(message);};
  ensure(/^http:\/\/127\.0\.0\.1:\d+$/.test(api),'Use the isolated archive API');
  const health=async()=> (await page.request.get(api+'/api/health')).json();
  ensure(!(await health()).harness_started,'This check never needs to run a model');
  const posts=[],errors=[];
  const importUrl=api+'/api/sessions/import';
  page.on('pageerror',e=>errors.push(e.name));
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(r.method())) posts.push(r.url());
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
  const file=dialog.getByLabel('战局 JSON 文件',{exact:true});
  const confirm=dialog.getByTestId('import-confirm');
  const receipt=dialog.getByTestId('import-check-receipt');
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const ready=number=>page.locator('.workspace-clock').getByText('史料事件 '+number,{exact:true}).waitFor();
  const open=async()=>{
    const nav=page.getByRole('navigation',{name:'工作台菜单'});
    if(!await nav.isVisible()) await page.getByTestId('top-controls').click();
    await nav.getByRole('button',{name:'导入战局',exact:true}).click();
    await dialog.waitFor();
  };
  if(phase==='restore') {
    await ready(1);
    ensure(await pointer()===oldId && !posts.length,'Reopening must not replace the selected archive or post a new import');
    await open();
    if(baseline) {
      ensure(!await receipt.count() && await file.isEnabled(),'The old implementation unexpectedly retained a receipt');
      await file.setInputFiles(archive);
      await dialog.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
      ensure(await confirm.isDisabled() && posts.length===1 && posts[0]===importUrl+'/preview',
        'The old implementation did not confuse the committed import with a conflict');
      return {receiptWasLost:true,originalSelectionKept:true,sameFileNowConflicts:true,uploadsAfterReopen:0,pageErrors:errors};
    }
    await receipt.waitFor();
    ensure(await file.isDisabled(),'Checking a retained receipt should not require a file');
    const [lookup]=await Promise.all([page.waitForResponse(r=>r.url()===`${importUrl}/receipts/${id}/${requestId}` &&
      r.request().method()==='GET'),receipt.click()]);
    const recovered=await lookup.json();
    ensure(lookup.ok() && recovered.state==='ready' && recovered.receipt.archive_identity.instance===instance,
      'Could not find the original local registration');
    await dialog.waitFor({state:'hidden'});
    await ready(3);
    await page.waitForFunction(value=>localStorage.getItem('gentactix-session')===value,id);
    const history=page.getByTestId('analysis-tab-history');
    if(await history.getAttribute('aria-expanded')!=='true') await history.click();
    await page.getByTestId('archive-commentary').getByRole('heading',{name:'DSH 讲解 · 模型生成'}).waitFor();
    ensure(!posts.length && !(await health()).harness_started && !errors.length,'Recovery unexpectedly wrote or started the model');
    return {originalSelectionKept:true,readOnlyReceipt:true,openedEntry:3,sameRegistration:true,postsAfterReopen:posts.length,pageErrors:errors};
  }

  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.getByRole('button',{name:'刷新存档列表',exact:true}).click();
  await page.locator('[data-session-id="'+oldId+'"]').locator('.open-battle').click();
  await ready(1);
  await open();
  await file.setInputFiles(archive);
  await dialog.getByTestId('import-replay-details').getByText(/第 3 条/).waitFor();
  let notify;
  const committed=new Promise(resolve=>{notify=resolve;});
  await page.route(importUrl,async route=>{
    try {
      const submission=route.request().postDataJSON();
      const response=await route.fetch();
      const saved=await response.json();
      notify(response.ok()?{id:saved.session_id,instance:saved.archive_identity?.instance,requestId:submission.import_request_id}:null);
      if(hold) await new Promise(()=>{});
      else await route.abort('connectionreset');
    } catch {notify(null);}
  },{times:1});
  await confirm.click();
  const pending=await committed;
  ensure(pending?.instance && pending.requestId && await pointer()===oldId && posts.length===2 && !errors.length,
    'Expected one committed backup and an undelivered acknowledgement');
  if(!hold) await dialog.getByTestId('import-error').filter({hasText:'未收到本次导入的确认'}).waitFor();
  return pending;
}
