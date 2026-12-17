// Isolated fixed-reader import through the real API, with one held reply.
async (page, desktopStage) => {
  const connection = await page.evaluate(()=>({desktop:window.gentactix?.backendUrl,
    params:Object.fromEntries(new URLSearchParams(location.search))}));
  const api = connection.desktop || connection.params.backend;
  const assert = (ok,reason) => { if (!ok) throw Error(reason); };
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api || ''),'Use the isolated reader');
  const health=await (await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Use the isolated reader API');
  if (!connection.desktop) await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const importPath=api+'/api/sessions/import';
  let previews=0;
  const writes=[],errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.method()==='POST' && r.url()===importPath+'/preview') previews++;
    else if(r.url().startsWith(api+'/api/sessions') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
  const input=dialog.getByLabel('战局 JSON 文件',{exact:true});
  const check=dialog.getByTestId('import-check-receipt');
  const confirmation=dialog.getByTestId('import-confirm');
  const entry=page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
  const workspace=page.getByTestId('map-workbench');
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  async function openDialog() {
    if(connection.desktop || await workspace.isVisible()){
      const button=page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导入战局',exact:true});
      if(!await button.isVisible()) await page.getByTestId('top-controls').click();
      await button.click();
    }else await page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
    await dialog.waitFor();
  }
  async function recover(ticket, expected) {
    await check.waitFor();
    assert(await input.evaluate(e=>!e.files.length) && await confirmation.isDisabled(),
      'Recovered import depended on reloading or retaining the source file');
    const response=page.waitForResponse(r=>r.url()===importPath+'/receipts/'+expected.id+'/'+ticket &&
      r.request().method()==='GET');
    await check.click();
    const status=await(await response).json();
    assert(status.state==='ready' && status.receipt.archive_identity.instance===expected.instance,'Wrong registration');
    await dialog.waitFor({state:'hidden'});
    await entry.waitFor();
    await page.waitForFunction(id=>localStorage.getItem('gentactix-session')===id,expected.id);
    assert(!errors.length,'Uncaught browser exception');
  }
  if(desktopStage?.phase==='restore'){
    await workspace.waitFor();
    assert(await pointer()===desktopStage.old,'The original selection was replaced before receipt verification');
    await openDialog();
    await recover(desktopStage.ticket,desktopStage);
    assert(!previews && !writes.length,'Desktop reopen uploaded the file again');
    return {id:desktopStage.id,entry:2,lookupOnly:true,previewPosts:0,importPosts:0,pageErrors:errors};
  }
  if(connection.desktop) await workspace.waitFor();
  const old=await pointer();
  const encoding=desktopStage?.encoding;
  let id=encoding?.id,raw,encodingProof;
  if(!encoding) {
    const launch=await page.evaluate(()=>crypto.randomUUID().replaceAll('-',''));
    const created=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:launch,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
    assert(created.ok(),'Could not create test archive');
    id=(await created.json()).session_id;
    const createdPath=api+'/api/sessions/'+id;
    assert((await page.request.post(createdPath+'/next',{data:{expected_turn:0}})).ok(),'Could not reach test entry 2');
    const exported=await page.request.get(createdPath+'/export?compact=true');
    assert(exported.ok() && (await page.request.delete(createdPath)).ok(),'Could not prepare portable archive');
    raw=await exported.text();
  }
  const path=api+'/api/sessions/'+id;
  await openDialog();
  // The modal is visible while the native receipt lookup is still pending.
  await input.and(page.locator('input:enabled')).waitFor();
  if(encoding) {
    const error=dialog.getByTestId('import-error').filter({hasText:'文件不是有效的 UTF-8'});
    const preview=dialog.getByTestId('import-preview');
    const reject=async file=>{
      await file.setInputFiles(encoding.invalidPath);
      await error.waitFor();
      assert(await file.evaluate(e=>e.files.length===0) && await confirmation.isDisabled() && !await preview.count() &&
        previews===0 && !writes.length && !errors.length,'Invalid UTF-8 started an upload or left a usable preview');
    };
    await reject(input);
    const legacy=dialog.getByText('旧版导出兼容',{exact:true});
    await legacy.click();
    await reject(dialog.getByLabel('原会话快照 JSON',{exact:true}));
    assert((await page.request.get(path)).status()===404,'A rejected local file was registered');
    await legacy.click();
    await input.setInputFiles(encoding.validPath);
    await preview.getByRole('heading',{name:encoding.scenario,exact:true}).waitFor();
    encodingProof={invalidFilesRejectedLocally:2,validBomTitlePreserved:true};
  } else {
    await input.evaluate((e,body)=>{
      const selected=new DataTransfer();
      selected.items.add(new File([body],'isolated-fixed-archive.json',{type:'application/json'}));
      e.files=selected.files; e.dispatchEvent(new Event('change',{bubbles:true}));
    },raw);
  }
  await dialog.getByTestId('import-preview').waitFor();
  let notify,release;
  const committed=new Promise(resolve=>{notify=resolve;});
  const held=new Promise(resolve=>{release=resolve;});
  await page.route(importPath,async route=>{
    const ticket=route.request().postDataJSON().import_request_id;
    try{
      if(connection.params.missing==='1'){
        await route.abort();
        notify({ticket,id,missing:true});
        return;
      }
      const res=await route.fetch();
      const receipt=res.ok()?await res.json():null;
      notify(receipt?.session_id===id && receipt.turn_count===1 ?
        {ticket,id,instance:receipt.archive_identity.instance,old} : null);
      await held;
      await route.abort();
    }catch{notify(null);}
  },{times:1});
  try{
    await confirmation.click();
    const pending=await committed;
    assert(pending?.ticket && previews===1 && writes.length===1,'No controlled import receipt');
    assert(await pointer()===old,'Unconfirmed import changed the active selection');
    if(desktopStage?.phase==='prepare') return {...pending,previewPosts:1,importPosts:1,...(encodingProof?{encodingProof}:{})};
    await page.reload();
    await openDialog();
    if(connection.params.baseline==='1'){
      assert(!await check.isVisible(),'Expected the old frontend to lose the receipt');
      return {...pending,archiveCommitted:true,recoveryPrompt:false,previewPosts:previews,importPosts:writes.length};
    }
    if(pending.missing){
      await check.click();
      await dialog.getByTestId('import-error').getByText(/请重新选择原文件/).waitFor();
      assert(await input.isEnabled() && await confirmation.isDisabled() && previews===1 && writes.length===1,
        'An undelivered import resent a file or blocked file selection');
      return {missingConfirmed:true,manualFileSelection:true,writes:1,pageErrors:errors};
    }
    if(connection.params.replacement==='1'){
      assert((await page.request.delete(path)).ok(),'Could not remove the original registration in the fixture');
      const restore=await page.request.post(importPath,{data:{document_json:raw}});
      const replacement=await restore.json();
      assert(restore.ok() && replacement.archive_identity.instance!==pending.instance,'Fixture did not replace the registration');
      const lookup=page.waitForResponse(r=>r.url()===importPath+'/receipts/'+id+'/'+pending.ticket &&
        r.request().method()==='GET');
      await check.click();
      assert((await lookup).status()===409,'The original receipt resolved to a replacement');
      await dialog.getByTestId('import-error').getByText(/不属于本次导入/).waitFor();
      assert(await pointer()===old && !await workspace.isVisible() && previews===1 && writes.length===1 &&
        !errors.length,'The browser opened or wrote a replacement');
      return {replacementBlocked:true,entryNotOpened:true,previewPosts:1,importPosts:1,pageErrors:errors};
    }
    const other=await page.context().newPage();
    try{
      await other.goto(page.url());
      await other.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
      await other.getByRole('dialog',{name:'导入已保存战局'}).waitFor();
      assert(!await other.getByTestId('import-check-receipt').isVisible(),'Another tab inherited the pending import');
    }finally{await other.close();}
    await recover(pending.ticket,pending);
    assert(previews===1 && writes.length===1,'Recovery did not stay read only');
    await page.reload();
    await workspace.waitFor();
    await openDialog();
    assert(!await check.isVisible() && await input.isEnabled(),'Successful recovery left the pending receipt active');
    return {...pending,entry:2,lookupOnly:true,otherTabIsolated:true,previewPosts:previews,importPosts:writes.length,pageErrors:errors};
  }finally{
    if(desktopStage?.phase!=='prepare') release();
  }
}
