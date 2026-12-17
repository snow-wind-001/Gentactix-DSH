// Run through archive_import_parallel against a private reader and actual portable file.
async (page,{api,ui,source,target,other,peer})=>{
  for(const url of [api,ui,...(peer?[peer]:[])]){
    if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw Error('Use isolated loopback services');
  }
  const browser=page.context().browser();
  if(!browser) throw Error('Independent browser windows are unavailable');
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  const hold=api+'/__qa/import-hold/'+target;
  const entry=(tab,n)=>tab.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const nav=tab=>tab.goto(ui+'/?backend='+api,{waitUntil:'domcontentloaded'});
  const contexts=[],errors=[],onlineTiles=[];
  const calls={preview:0,import:0,otherWrites:0};
  let armed=false;
  try {
    for(const hint of [null,other]){
      const context=await browser.newContext({viewport:{width:390,height:844}});
      contexts.push(context);
      // Use the application's offline map setting without enabling Chromium
      // request interception for the large file upload.
      await context.addInitScript(id=>{
        localStorage.setItem('gentactix-map-base-v1','{"offline":true}');
        if(id) localStorage.setItem('gentactix-session',id);
      },hint);
    }
    const [importer,reader]=await Promise.all(contexts.map(context=>context.newPage()));
    for(const tab of [importer,reader]) {
      tab.on('pageerror',e=>errors.push(e.message));
      tab.on('request',request=>{
        if(/^https?:\/\/(?:[^/]+[.])?(?:arcgisonline[.]com|tile[.]opentopomap[.]org)\//.test(request.url())) {
          onlineTiles.push(request.url());
        }
      });
    }
    importer.on('request',r=>{
      if(r.method()!=='POST') return;
      if(r.url()===api+'/api/sessions/import/preview') calls.preview++;
      if(r.url()===api+'/api/sessions/import') calls.import++;
    });
    reader.on('request',r=>{
      if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) calls.otherWrites++;
    });
    await nav(importer);
    const dialog=importer.getByRole('dialog',{name:'导入已保存战局'});
    await importer.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
    await dialog.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(source);
    await dialog.getByTestId('import-preview').waitFor({timeout:40000});
    assert((await page.request.post(hold)).ok(),'Failed to hold the import');
    armed=true;
    await dialog.getByRole('button',{name:'确认导入并打开',exact:true}).click();
    const deadline=Date.now()+24000;
    let reached=false;
    while(Date.now()<deadline){
      if((await(await page.request.get(hold)).json()).reached){ reached=true; break; }
      await importer.waitForTimeout(120);
    }
    assert(reached,'Import never reached checkpoint publication');
    const list=reader.waitForResponse(r=>r.request().method()==='GET' && r.url()===api+'/api/sessions',{timeout:6000});
    await nav(reader);
    await entry(reader,1).waitFor({timeout:8000});
    const listing=await(await list).json();
    assert(listing.sessions.some(row=>row.session_id===other) &&
      !listing.sessions.some(row=>row.session_id===target),'Library listed an uncommitted import or hid the existing archive');
    await dialog.getByTestId('import-stop-wait').click();
    const check=dialog.getByTestId('import-check-receipt');
    const pending=importer.waitForResponse(r=>r.request().method()==='GET' &&
      r.url().startsWith(api+'/api/sessions/import/receipts/'+target+'/'),{timeout:6000});
    await check.click();
    const receipt=await pending;
    assert((await receipt.json()).state==='pending','The held import was reported absent');
    await dialog.getByRole('status').getByText('本次导入仍在保存。稍后可再次核对，系统不会重传文件。',{exact:true}).waitFor();
    await importer.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='import-check-receipt');
    assert(calls.import===1,'Pending check resent the portable file');
    let peerReceipt=null;
    const routePeerReceipt=()=>importer.route(receipt.url(),async route=>{
      const response=await route.fetch({url:peer+receipt.url().slice(api.length)});
      await route.fulfill({response});
    },{times:1});
    if(peer){
      // Keep the same frontend origin and ticket, but serve one read-only
      // lookup from a second real process with no in-memory import claim.
      await importer.reload();
      await importer.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
      await check.waitFor();
      const input=dialog.getByLabel('战局 JSON 文件',{exact:true});
      assert(await input.evaluate(element=>!element.files.length),'Reload retained the portable file');
      const receiptUrl=receipt.url();
      await routePeerReceipt();
      const [peerResponse]=await Promise.all([importer.waitForResponse(r=>r.url()===receiptUrl),check.press('Enter')]);
      const state=await peerResponse.json();
      if(state.state==='missing'){
        await dialog.getByTestId('import-error').getByText(/请重新选择原文件/).waitFor();
        assert(!await check.isVisible() && await input.isEnabled(),'Old missing result did not clear the ticket');
        peerReceipt={status:peerResponse.status(),code:null,ticketRetained:false};
      }else{
        assert(peerResponse.status()===409 && state.detail?.code==='archive_writer_busy','Unexpected peer receipt status');
        await dialog.getByTestId('import-error').getByText(/另一进程正在保存该编号/).waitFor();
        assert(await check.isVisible() && await input.isDisabled(),'Pending peer write discarded the ticket or offered an upload');
        peerReceipt={status:peerResponse.status(),code:state.detail.code,ticketRetained:true};
      }
      assert(calls.preview===1 && calls.import===1,'A peer lookup triggered another upload');
    }
    assert((await page.request.delete(hold)).ok(),'Failed to release checkpoint publication');
    armed=false;
    const readyBy=Date.now()+10000;
    let ready=false;
    while(Date.now()<readyBy){
      if((await(await page.request.get(receipt.url())).json()).state==='ready'){ ready=true; break; }
      await importer.waitForTimeout(100);
    }
    assert(ready,'Committed receipt never became available');
    if(peerReceipt?.ticketRetained===false){
      const response=await page.request.get(peer+receipt.url().slice(api.length));
      assert(response.ok() && (await response.json()).state==='ready' && !await check.isVisible() && !errors.length && !onlineTiles.length,
        'The original import did not finish or the lost ticket unexpectedly recovered');
      return {width:390,pendingVisible:true,otherOpenedWhileHeld:true,entry:67,calls,peerReceipt,pageErrors:errors};
    }
    if(peer){
      await routePeerReceipt();
      const [reconciled]=await Promise.all([importer.waitForResponse(r=>r.url()===receipt.url()),check.click()]);
      const confirmed=await reconciled.json();
      assert(reconciled.ok() && confirmed.state==='ready' && confirmed.receipt?.turn_count===66,
        'Peer did not return the durable import receipt');
    }else await check.click();
    await entry(importer,67).waitFor({timeout:15000});
    await dialog.waitFor({state:'hidden'});
    assert(!onlineTiles.length,'Import browser attempted to contact an online tile provider');
    assert(calls.preview===1 && calls.import===1 && calls.otherWrites===0 && !errors.length,
      'Unexpected upload, write, or page error');
    return {width:390,pendingVisible:true,otherOpenedWhileHeld:true,entry:67,calls,
      ...(peerReceipt?{peerReceipt,peerReadyAfterCommit:true}:{}),pageErrors:errors};
  } finally {
    if(armed) await page.request.delete(hold);
    await Promise.all(contexts.map(context=>context.close()));
  }
}
