// Exercise only the pinned public-document archive in the isolated desktop.
async (page,{phase,api,id,relay,dropCancelAck})=>{
  const check=(value,message)=>{if(!value)throw Error(message);};
  const loopback=/^http:\/\/127\.0\.0\.1:\d+$/;
  check(loopback.test(api) && loopback.test(relay) && /^[a-f0-9]{12}$/.test(id) &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the owned desktop API and isolated relay');
  const archive=api+'/api/sessions/'+id;
  const progress=archive+'/progress';
  const writes=[],pageErrors=[];
  page.on('pageerror',error=>pageErrors.push(error.message));
  page.on('request',req=>{
    if(req.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(req.method()))writes.push(req.url());
  });
  const get=async url=>{
    const res=await page.request.get(url,{timeout:61000});
    check(res.ok(),'Could not read isolated fixture: HTTP '+res.status());
    return res.json();
  };
  const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const enabled=page.locator(':enabled');
  const next=page.getByRole('button',{name:'推进下一史料事件',exact:true}).and(enabled);
  const cancel=page.locator('.workspace-command-bar').getByRole('button',{name:'取消',exact:true}).and(enabled);
  const post=(url,timeout=20000)=>page.waitForResponse(r=>r.url()===url && r.request().method()==='POST',{timeout});
  const selection=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const saved=await get(archive);
  const original=saved.war_state.history_replay;
  const preset=await get(archive+'/history-events/2?dataset_hash='+original.dataset_hash);
  check(saved.session_id===id && saved.archive_progress.version==='1.4.0' &&
    original.battle.includes('受降总览') && preset.replay.event.event.includes('终战诏书') &&
    saved.settings.product_mode==='analysis' && saved.settings.execution_backend==='narrative','Wrong documentary fixture');

  if(phase==='cancel'){
    check(saved.turn_count===1,'The fault probe must begin at entry 2');
    await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
    await page.locator('[data-session-id="'+id+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
    await entry(2).waitFor();
    check(await selection()===id,'Wrong archive opened');
    const advanced=post(archive+'/next',85000);
    await next.press('Enter');
    check((await get(relay+'/qa/advance-body-ready')).ready,'The relay did not forward real body text');
    await cancel.waitFor();
    const active=await get(progress);
    check(active.active && /^[a-f0-9]{32}$/.test(active.operation_id),'Missing active advance identity');
    let statusRejects=0;
    const unavailable=route=>{
      if(route.request().method()!=='GET')return route.continue();
      statusRejects++;
      return route.fulfill({status:503,json:{detail:'桌面进度读取故障注入'},headers:{'access-control-allow-origin':'*'}});
    };
    await page.route(progress,unavailable);
    await page.getByTestId('operation-status-offline').waitFor();
    const pending=page.getByTestId('documentary-cancel-receipt-pending');
    if(dropCancelAck){
      let accepted=false;
      await page.route(archive+'/cancel',async route=>{
        const response=await route.fetch({maxRetries:0});
        accepted=response.ok() && (await response.json()).accepted===true &&
          route.request().postDataJSON().operation_id===active.operation_id;
        await route.abort();
      },{times:1});
      await cancel.press('Enter');
      await pending.waitFor();
      check(accepted,'The probe must lose a real accepted cancellation');
    }else{
      const [reply]=await Promise.all([post(archive+'/cancel'),cancel.press('Enter')]);
      check(reply.ok() && (await reply.json()).accepted &&
        reply.request().postDataJSON().operation_id===active.operation_id,'Cancellation did not target the confirmed advance');
    }
    check((await get(relay+'/qa/release-cancelled-advance')).ok,'Could not close the held provider stream');
    const result=await advanced;
    check(result.status()===409 && result.request().postDataJSON().archive_advance_request_id===
      active.progress.archive_advance_request_id,'The cancelled advance did not return its own failure');
    const cancellation=(await result.json()).detail;
    check(cancellation?.code==='documentary_advance_cancelled' && cancellation.message.includes('讲解已取消'),
      'Native provider abort was misreported as a generic model failure');
    await entry(2).waitFor();
    await page.waitForFunction(()=>document.activeElement?.matches('.workspace-command-bar .advance-button:enabled'));
    await pending.waitFor({state:'hidden'});
    check(!await page.locator('.workspace-status-message.error').count(),'A terminal cancel must not leave a transport error');
    await page.unroute(progress,unavailable);
    await page.reload({waitUntil:'domcontentloaded'});
    await entry(2).waitFor();
    const audit=(await get(progress)).last_operation;
    check(audit?.outcome==='cancelled' && audit.operation_id===active.operation_id &&
      statusRejects>0 && writes.join(',')===[archive+'/next',archive+'/cancel'].join(',') && !pageErrors.length,
      'The reload lost the audit or triggered an unexpected write');
    return {http:409,entry:2,operationId:active.operation_id,statusRejects,focusReturned:true,auditRestored:true,
      acceptedCancelReplyDropped:!!dropCancelAck,noStaleError:true,writes:2,pageErrors};
  }

  if(phase==='retry'){
    await entry(2).waitFor();
    check(saved.turn_count===1,'The interruption must leave the previous entry');
    const [reply]=await Promise.all([post(archive+'/next',85000),next.press('Enter')]);
    check(reply.ok(),'Explicit advance failed: HTTP '+reply.status());
  }else{
    check(phase==='cold' && saved.turn_count===2,'Cold startup did not restore the saved entry');
  }
  await entry(3).waitFor();
  const commentary=page.getByTestId('archive-commentary').getByRole('heading',{name:'DSH 讲解 · 模型生成'});
  if(!await commentary.isVisible())await page.getByTestId('analysis-tab-history').press('Enter');
  await commentary.waitFor();
  const current=await get(archive);
  check(await selection()===id && current.turn_count===2 && current.history_commentary?.cursor===2 &&
    current.history_commentary.explanation?.trim() && current.war_state.history_replay.event.event===preset.replay.event.event &&
    writes.join(',')===(phase==='retry'?archive+'/next':'') && !pageErrors.length,'Wrong saved entry or additional write');
  return {entry:3,commentaryVisible:true,sourcePinned:true,writes:writes.length,pageErrors};
}
