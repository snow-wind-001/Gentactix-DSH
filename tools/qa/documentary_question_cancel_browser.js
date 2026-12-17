async (page,{front,api,sid,shot,retryStop=false,baseline=false,progressLossCancel=false})=>{
  const errors=[];
  const path=api+'/api/sessions/'+sid;
  const question='请核对文书日期，取消测试。';
  const next='请说明文书出处。';
  const notice='已取消史料问答，问题和答复均未保存。';
  const get=async (suffix='')=>{
    const response=await page.request.get(path+suffix);
    if(!response.ok()) throw Error('Cannot read the isolated archive');
    return response.json();
  };
  page.on('pageerror',e=>errors.push({name:e.name,message:e.message,stack:e.stack}));
  await page.setViewportSize({width:390,height:844});
  await page.route(url=>url.origin!==front && url.origin!==api,r=>r.abort());
  const original=await get();
  await page.addInitScript(({origin,id})=>{
    if(location.origin===origin) localStorage.setItem('gentactix-session',id);
  },{origin:front,id:sid});
  await page.goto(front+'/?backend='+api);
  await page.getByTestId('analysis-tab-chat').click();
  const draft=page.getByRole('textbox',{name:'史料问题'});
  const send=page.getByRole('button',{name:'发送',exact:true});
  let activeStage='retry_wait';
  let progressFails=progressLossCancel, confirmedId, cancelRequests=0;
  if(progressLossCancel) {
    page.on('request',r=>{if(r.url()===path+'/cancel' && r.method()==='POST') cancelRequests++;});
    await page.route(path+'/progress',async route=>{
      if(progressFails) return route.fulfill({status:503,json:{detail:'Isolated status endpoint outage'},
        headers:{'access-control-allow-origin':front}});
      const actual=await route.fetch();
      const value=await actual.json();
      if(value.active) confirmedId=value.operation_id;
      await route.fulfill({response:actual,json:value});
    });
  }
  if(retryStop) {
    await page.route(path+'/progress',async route=>{
      const actual=await route.fetch();
      const progress=await actual.json();
      if(progress.active) Object.assign(progress.progress,{runtime_state:activeStage,retry_attempt:2,retry_delay_ms:2000});
      await route.fulfill({response:actual,json:progress});
    });
  }
  await draft.fill(question);
  const pending=page.waitForResponse(r=>r.url()===path+'/chat'&&r.request().method()==='POST');
  await send.click();
  const header=page.locator('.workspace-quick-actions');
  const stop=header.getByRole('button',{name:retryStop&&!baseline?'停止重试':'取消',exact:true});
  if(progressLossCancel) {
    const offline=page.getByTestId('operation-status-offline');
    await offline.waitFor();
    if(await stop.isEnabled() || confirmedId || cancelRequests) throw Error('An unknown operation must not be cancellable');
    progressFails=false;
    await offline.waitFor({state:'hidden'});
    await page.waitForFunction(()=>!!document.querySelector('.workspace-quick-actions button:not(.advance-button):enabled'));
    if(!/^[a-f0-9]{32}$/.test(confirmedId??'')) throw Error('The last good status did not confirm the real operation');
    progressFails=true;
    await offline.waitFor();
    if(baseline ? await stop.isEnabled() : !await stop.isEnabled()) throw Error('Unexpected cancellation control during status outage');
    if(!baseline) {
      const badge=page.getByTestId('operation-status');
      const reading=page.locator('.workspace-clock b');
      for(const width of [320,390]) {
        await page.setViewportSize({width,height:844});
        const [position,status,action]=await Promise.all([reading.boundingBox(),badge.boundingBox(),stop.boundingBox()]);
        if(!position || !status || !action || position.y+position.height>status.y || status.x+status.width>action.x ||
            action.x+action.width>width) throw Error(`The outage status overlaps the reading position or cancel action at ${width}px`);
      }
    }
    if(shot) await page.screenshot({path:shot.replace('.png','-status-unavailable.png')});
    if(baseline) {
      progressFails=false;
      await offline.waitFor({state:'hidden'});
      await page.waitForFunction(()=>!!document.querySelector('.workspace-quick-actions button:not(.advance-button):enabled'));
    }
  }
  if(retryStop) {
    const badge=page.getByTestId('operation-status');
    if(baseline) {
      await page.waitForFunction(()=>document.querySelector('[data-testid="operation-status"]')?.title.includes('模型请求等待重试'));
      if(await badge.getByText('模型请求等待重试 · 第2次',{exact:true}).isVisible() || await header.getByRole('button',{name:'停止重试'}).count())
        throw Error('Baseline unexpectedly made narrow-screen retries visible');
    } else {
      await badge.getByText('问答重试中',{exact:true}).waitFor();
      const reason=page.locator('.workspace-clock b');
      for(const width of [320,390]) {
        await page.setViewportSize({width,height:844});
        const [retry,position,button]=await Promise.all([badge.boundingBox(),reason.boundingBox(),stop.boundingBox()]);
        if(!retry || !position || !button || button.x<0 || button.x+button.width>width ||
          position.y+position.height>retry.y || retry.x+retry.width>button.x)
          throw Error(`Read position and retry controls overlap at ${width} pixels`);
      }
      if(shot) await page.screenshot({path:shot.replace('.png','-retry.png')});
      await page.setViewportSize({width:1440,height:950});
      activeStage='retrying';
      await badge.getByText('DSH正在重试模型请求',{exact:true}).waitFor();
      await page.setViewportSize({width:390,height:844});
    }
  }
  const [ack]=await Promise.all([
    page.waitForResponse(r=>r.url()===path+'/cancel'&&r.request().method()==='POST'),
    retryStop||progressLossCancel?stop.press('Enter'):stop.click(),
  ]);
  if(!ack.ok() || !(await ack.json()).accepted) throw Error('Cancel did not target the active question');
  if(progressLossCancel && (ack.request().postDataJSON()?.operation_id!==confirmedId || cancelRequests!==1 ||
      (!baseline && !progressFails))) throw Error('Cancellation did not use the exact known operation during outage');
  const final=await pending;
  if(final.status()!==409 || (await final.json()).detail?.code!=='documentary_annotation_cancelled')
    throw Error('The response did not distinguish cancellation from model failure');
  await page.getByText(notice,{exact:true}).first().waitFor();
  await page.waitForFunction(text=>document.querySelector('.chat-input input')?.value===text,question);
  if((retryStop||progressLossCancel)&&!baseline) await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='史料问题');
  const display=await page.getByTestId('operation-progress').getAttribute('data-state');
  if(display!=='cancelled' || await page.locator('.workspace-status-message.error').count())
    throw Error('Expected cancellation, not a failure banner');
  if(shot) await page.screenshot({path:shot});
  const last=(await get('/progress')).last_operation;
  const after=await get();
  if(last.outcome!=='cancelled' || last.error!==notice || after.chat_messages.length ||
      after.turn_count!==original.turn_count || after.history_commentary.explanation!==original.history_commentary.explanation)
    throw Error('Cancellation mutated the document or persisted the wrong outcome');
  progressFails=false;
  await draft.fill(next);
  await send.click();
  await page.locator('.chat-log .msg.assistant').waitFor();
  const saved=await get();
  if(saved.chat_messages.length!==2 || saved.chat_messages[0].content!==next || errors.length)
    throw Error('Question retry verification failed: '+JSON.stringify({
      savedMessages:saved.chat_messages.length,expectedQuestion:saved.chat_messages[0]?.content===next,pageErrors:errors,
    }));
  return {cancelTerminalDisplay:display, draftRestored:true, noModelFailureBanner:true,
    ...(retryStop?(baseline?{retryHiddenAt390:true}:{retryVisibleAt320:true,retryVisibleAt390:true,retryVisibleAt1440:true,keyboardFocusRestored:true}):{}),
    ...(progressLossCancel?(baseline?{cancelBlockedDuringStatusOutage:true}:{cancelWorkedDuringStatusOutage:true,keyboardFocusRestored:true,
      operationIdBound:true,unknownOperationNotCancellable:true,cancelSubmissions:cancelRequests,outageControlVerifiedAt:[320,390]}):{}),
    persistedCancelStatus:last.outcome,noQuestionSavedByCancel:true,nextQuestionSaved:true,pageErrors:errors};
}
