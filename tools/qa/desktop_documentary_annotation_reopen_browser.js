async (page,{phase,id,baseline,questionId,reviewId,modelLive=false,entry=1,evidenceNavigation=false,
  readerAlreadyOpen=false,stopQuestionRetry=false,loseQuestionProgress=false,peerRelay=null,denyBrowserStorage=false})=>{
  const api=await page.evaluate(()=>window.gentactix?.backendUrl);
  if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(api ?? '')) throw Error('The test needs an isolated desktop');
  const archive=api+'/api/sessions/'+id;
  const question='请核对这份课堂用公开文书的出处。';
  const errors=[],writes=[];
  let refuseCheck=false;
  page.on('pageerror',e=>errors.push(e.name));
  page.on('request',r=>{if(r.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(r.method())) writes.push(r.url());});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const snapshot=async()=>{
    const response=await page.request.get(archive);
    if(!response.ok()) throw Error('Could not read isolated public archive');
    return response.json();
  };
  const sendQuestion=async()=>{
    const tab=page.getByTestId('analysis-tab-chat');
    if(await tab.getAttribute('aria-expanded')!=='true') await tab.click();
    await page.getByRole('textbox',{name:'史料问题'}).fill(question);
    await page.getByRole('button',{name:'发送',exact:true}).click();
  };
  const sendReview=async()=>{
    const control=page.getByRole('button',{name:/呼叫总参谋长复盘/});
    if(!await control.isVisible()) await page.getByTestId('top-controls').click();
    await control.click();
  };
  const waitEntry=()=>page.locator('.workspace-clock').getByText('史料事件 '+entry,{exact:true}).waitFor();
  const openArchive=async()=>{
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.getByRole('button',{name:'刷新存档列表',exact:true}).click();
    await page.locator('[data-session-id="'+id+'"]').locator('.open-battle').click();
    await waitEntry();
  };
  const followRecoveredEvidence=async(kind,context)=>{
    if(context?.cursor!==entry-1) throw Error('The recovered output is not bound to this saved entry');
    const tab=page.getByTestId('analysis-tab-'+kind);
    if(await tab.getAttribute('aria-expanded')!=='true') await tab.click();
    const citation=page.getByTestId(kind+'-archive-context').getByRole('button');
    await citation.press('Enter');
    const preview=page.getByTestId('archival-preview-heading');
    await preview.getByText('只读预览 · 第 '+entry+' 条',{exact:true}).waitFor();
    await waitEntry();
    await page.getByRole('button',{name:kind==='chat'?'返回本次问答':'返回本次复盘',exact:true}).press('Enter');
    await citation.waitFor();
    await page.waitForFunction(kind=>{
      const active=document.activeElement;
      return !!active?.closest('[data-testid="'+kind+'-archive-context"]') && active.tagName==='BUTTON';
    },kind);
    await preview.waitFor({state:'hidden'});
  };
  if(phase==='interrupt-question') {
    if(stopQuestionRetry) await page.setViewportSize({width:390,height:844});
    await openArchive();
    const original=await snapshot();
    if(original.chat_messages.length) throw Error('Use the clean public archive for the interrupted question');
    if(peerRelay) {
      if(!/^http:\/\/127\.0\.0\.1:\d+\/v1$/.test(peerRelay)) throw Error('Use the isolated public-document relay');
      const peerId='ab'.repeat(16);
      let desktopSubmitted=false;
      const keepIdleUntilDesktopSubmits=async route=>{
        const response=await route.fetch();
        const data=await response.json();
        if(!desktopSubmitted) Object.assign(data,{active:false,operation_id:null,progress:{}});
        await route.fulfill({response,json:data});
      };
      const revealPeerDuringSubmission=route=>{desktopSubmitted=true; return route.continue();};
      await page.route(archive+'/progress',keepIdleUntilDesktopSubmits);
      await page.route(archive+'/chat',revealPeerDuringSubmission);
      const peerReply=page.request.post(archive+'/chat',{timeout:105000,data:{message:question,question_request_id:peerId}})
        .then(response=>({response}),error=>({error}));
      const waitForPeer=async(stage,seconds)=>{
        const expires=Date.now()+seconds*1000;
        while(Date.now()<expires) {
          const current=await (await page.request.get(archive+'/progress',{timeout:4000})).json();
          if(current.active && current.progress?.annotation_request_id===peerId &&
              (!stage||current.progress.runtime_state===stage)) return current.operation_id;
          await page.waitForTimeout(120);
        }
        throw Error('The independent question did not reach the expected stage');
      };
      const ownerId=await waitForPeer(null,8);
      const [rejected]=await Promise.all([
        page.waitForResponse(r=>r.url()===archive+'/chat'&&r.request().method()==='POST'),sendQuestion(),
      ]);
      if(rejected.status()!==409 || (await rejected.json()).detail?.code!=='documentary_annotation_busy')
        throw Error('The desktop request did not receive an explicit refusal');
      const draft=page.getByRole('textbox',{name:'史料问题'});
      const failure=page.locator('.workspace-status-message.error').filter({hasText:'本次问答未开始'});
      await failure.waitFor();
      await page.waitForResponse(async r=>r.url()===archive+'/progress' && (await r.json()).operation_id===ownerId);
      const cancelButton=page.locator('.workspace-quick-actions').getByRole('button',{name:'取消',exact:true});
      if(await cancelButton.count() || !await failure.isVisible() || await draft.inputValue()!==question || writes.length!==1)
        throw Error('The desktop borrowed another client’s status or did not retain its unsent draft');
      const proceed=await page.request.get(peerRelay.slice(0,-3)+'/qa/release-documentary-stream');
      if(!proceed.ok()) throw Error('Could not release the held public-document stream');
      if(await waitForPeer('retry_wait',55)!==ownerId) throw Error('The separate client no longer owns the interrupted question');
      const cancel=await page.request.post(archive+'/cancel',{data:{operation_id:ownerId}});
      if(!cancel.ok() || !(await cancel.json()).accepted) throw Error('The separate client could not cancel its own interrupted stream');
      const ended=await peerReply;
      if(ended.error) throw ended.error;
      if(ended.response.status()!==409 || (await ended.response.json()).detail?.code!=='documentary_annotation_cancelled')
        throw Error('The separate client did not receive a cancellation acknowledgement');
      const saved=await snapshot();
      const questionRequestId=rejected.request().postDataJSON().question_request_id;
      if(saved.chat_messages.length || !questionRequestId || questionRequestId===peerId ||
          await draft.inputValue()!==question || !await failure.isVisible() || writes.length!==1 || errors.length)
        throw Error('A refused desktop submission was written or automatically retried');
      await page.unroute(archive+'/progress',keepIdleUntilDesktopSubmits);
      await page.unroute(archive+'/chat',revealPeerDuringSubmission);
      return {failedHttp:409,foreignCancelExposed:false,readOnlyRejectionPreserved:true,questionDraftPreserved:true,
        browserSubmissionsBeforeRetry:1,desktopCancelPosts:0,peerCancelledWithExactId:true,storedMessagesAfterFailure:0,questionRequestId};
    }
    const pending=page.waitForResponse(r=>r.url()===archive+'/chat' && r.request().method()==='POST',{timeout:100000});
    await sendQuestion();
    let stoppedAt;
    const statusFault=route=>route.fulfill({status:503,json:{detail:'Isolated renderer status endpoint outage'}});
    if(stopQuestionRetry) {
      const actions=page.locator('.workspace-quick-actions');
      let stop=actions.getByRole('button',{name:'停止重试',exact:true});
      await page.getByTestId('operation-status').getByText('问答重试中',{exact:true}).waitFor({timeout:45000});
      await stop.waitFor();
      let knownId;
      if(loseQuestionProgress) {
        const current=await (await page.request.get(archive+'/progress')).json();
        knownId=current.operation_id;
        if(!current.active || !/^[a-f0-9]{32}$/.test(knownId??'')) throw Error('Runtime had no confirmed active question');
        await page.route(archive+'/progress',statusFault);
        await page.getByTestId('operation-status-offline').waitFor();
        stop=actions.getByRole('button',{name:'取消',exact:true});
        if(!await stop.isEnabled()) throw Error('The known question cannot be cancelled while its status endpoint is down');
      }
      stoppedAt=Date.now();
      const [cancel]=await Promise.all([page.waitForResponse(r=>r.url()===archive+'/cancel'&&r.request().method()==='POST'),
        stop.press('Enter')]);
      if(!cancel.ok() || !(await cancel.json()).accepted) throw Error('The actual runtime did not accept stopping its retry');
      if(knownId && cancel.request().postDataJSON()?.operation_id!==knownId) throw Error('Cancellation did not bind to the last confirmed ID');
    }
    const response=await pending;
    const stopConfirmationMs=stoppedAt===undefined?undefined:Date.now()-stoppedAt;
    const issue=(await response.json()).detail;
    const reported=typeof issue==='string'?issue:issue?.message;
    const terminal=stopQuestionRetry?'cancelled':'failed';
    if(stopQuestionRetry) {
      if(response.status()!==409 || issue?.code!=='documentary_annotation_cancelled') throw Error('Stopping retries was not a cancellation');
    } else if(response.status()!==502 || issue?.code!=='documentary_annotation_unavailable' ||
        !reported?.includes('本次问答未保存') || reported.includes('密钥')) {
      throw Error('The interrupted question was not distinguished from a configuration failure');
    }
    await page.getByTestId('operation-progress').and(page.locator('[data-state="'+terminal+'"]')).waitFor();
    await page.waitForFunction(expected=>document.querySelector('.chat-input input')?.value===expected,question);
    if(stopQuestionRetry) await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='史料问题');
    if(!await page.getByRole('button',{name:'发送',exact:true}).isEnabled()) throw Error('Retry stayed disabled after stream failure');
    await waitEntry();
    const state=await snapshot();
    const progress=await (await page.request.get(archive+'/progress')).json();
    if(writes.length!==(stopQuestionRetry?2:1) || progress.active || progress.last_operation?.outcome!==terminal ||
        !progress.last_operation.error?.includes(stopQuestionRetry?'问题和答复均未保存':'本次问答未保存') ||
        state.chat_messages.length || JSON.stringify(state.war_state)!==JSON.stringify(original.war_state) ||
        JSON.stringify(state.history_commentary)!==JSON.stringify(original.history_commentary) || errors.length)
      throw Error('A failed question changed the archive, retried without permission, or left an active task');
    if(loseQuestionProgress) await page.unroute(archive+'/progress',statusFault);
    const questionRequestId=response.request().postDataJSON().question_request_id;
    if(!/^[a-f0-9]{32}$/.test(questionRequestId??'')) throw Error('Missing question request identifier');
    return {failedHttp:response.status(),...(stopQuestionRetry ? {retryStopped:true,stopConfirmationMs,keyboardFocusRestored:true}
      : {visibleFailure:true,availabilityFailureExplained:true}),questionDraftPreserved:true,noPendingTask:true,
      ...(loseQuestionProgress ? {cancelConfirmedDuringStatusOutage:true,cancelUsedExactOperationId:true} : {}),
      browserSubmissionsBeforeRetry:writes.filter(url=>url===archive+'/chat').length,storedMessagesAfterFailure:0,questionRequestId};
  }
  if(phase==='restore') {
    await waitEntry();
    const original=await snapshot();
    if(writes.length || original.chat_messages[0]?.question_request_id!==questionId || original.review.request_id!==reviewId)
      throw Error('Cold opening already rewrote the saved archive or opened a different entry');
    if(baseline) {
      for(const [kind,trigger] of [['chat',sendQuestion],['review',sendReview]]) {
        const [response]=await Promise.all([page.waitForResponse(r=>r.url()===archive+'/'+kind&&r.request().method()==='POST'),trigger()]);
        if(!response.ok()) throw Error('Unable to reproduce the desktop post-restart submission');
        await page.waitForFunction(()=>!document.querySelector('[data-testid="operation-progress"][data-state="running"]'));
      }
      const after=await snapshot();
      if(after.chat_messages.length!==4 || after.review.request_id===reviewId || writes.length!==2 || errors.length)
        throw Error('Baseline did not reproduce duplicated annotations after cold reopening');
      return {baselineDuplicatedQuestion:true,baselineRegeneratedReview:true,writes:writes.length,pageErrors:errors};
    }
    await sendQuestion();
    await page.getByText('未收到问答回执，已从存档恢复本次回答。',{exact:true}).first().waitFor();
    await sendReview();
    await page.getByText('未收到复盘回执，已从存档恢复本次复盘。',{exact:true}).first().waitFor();
    let navigation={};
    if(evidenceNavigation) {
      const answer=original.chat_messages[1];
      const digest=original.war_state.history_replay.dataset_hash;
      if(answer?.role!=='assistant' || answer.archive_context?.dataset_hash!==digest ||
        original.review.archive_context?.dataset_hash!==digest) throw Error('The recovered outputs refer to a different archive');
      await followRecoveredEvidence('chat',answer.archive_context);
      await followRecoveredEvidence('review',original.review.archive_context);
      navigation={questionCitationRoundTrip:true,reviewCitationRoundTrip:true,restoredEvidenceEntry:entry};
    }
    const final=await snapshot();
    if(writes.length || JSON.stringify(final.chat_messages)!==JSON.stringify(original.chat_messages) ||
      final.review.request_id!==reviewId || final.engine_meta.operation_id!==original.engine_meta.operation_id || errors.length)
      throw Error('Cold recovery rewrote the original annotations');
    return {questionRecoveredReadOnly:true,reviewRecoveredReadOnly:true,writes:writes.length,pageErrors:errors,...navigation};
  }
  const ipcScoped=baseline?false:await page.evaluate(async()=>{
    const bridge=window.gentactix;
    if(!bridge?.readPendingDocumentaryAnnotation || !bridge.writePendingDocumentaryAnnotation ||
      !bridge.clearPendingDocumentaryAnnotation) return false;
    let invalidRejected=false;
    try { await bridge.writePendingDocumentaryAnnotation('bad-key','a'.repeat(32)); }
    catch { invalidRejected=true; }
    const key='f'.repeat(64), id='c'.repeat(32);
    if(!invalidRejected || !await bridge.writePendingDocumentaryAnnotation(key,id)) return false;
    const staleCleared=await bridge.clearPendingDocumentaryAnnotation(key,'d'.repeat(32));
    const value=await bridge.readPendingDocumentaryAnnotation(key);
    const cleared=await bridge.clearPendingDocumentaryAnnotation(key,id);
    return !staleCleared && value===id && cleared && await bridge.readPendingDocumentaryAnnotation(key)===null;
  });
  if(!baseline && !ipcScoped) throw Error('Desktop bridge did not keep the marker scoped to its expected ID');
  if(!readerAlreadyOpen) await openArchive();
  await waitEntry();
  if(denyBrowserStorage) {
    if(modelLive || baseline) throw Error('Native-only storage verification needs the current isolated fixture');
    await page.evaluate(()=>{
      const save=Storage.prototype.setItem;
      Storage.prototype.setItem=function(key,value){
        if(this===sessionStorage && /^gentactix-documentary-(question|review):/.test(key))
          throw new DOMException('QA annotation tab storage disabled','SecurityError');
        return save.call(this,key,value);
      };
      history.replaceState=()=>{throw new DOMException('QA annotation fallback disabled','SecurityError');};
    });
  }
  await page.route(archive+'?expected_archive_instance=*',route=>{
    if(!refuseCheck) return route.continue();
    refuseCheck=false;
    return route.fulfill({status:503,json:{detail:'isolated receipt lookup unavailable'}});
  });
  await page.route(archive+'/chat',async route=>{
    const committed=await route.fetch({timeout:modelLive?95000:30000});
    if(!committed.ok()) return route.fulfill({response:committed});
    refuseCheck=true;
    await route.abort('connectionreset');
  },{times:1});
  await sendQuestion();
  await page.getByText('未收到问答回执，保存结果尚未确认。重连后可重新打开档案查看，或用原问题重试。',{exact:true})
    .first().waitFor({timeout:modelLive?100000:30000});
  const afterQuestion=await snapshot();
  let notify;
  const submitted=new Promise(resolve=>{notify=resolve;});
  await page.route(archive+'/review',async route=>{
    try {
      const response=await route.fetch({timeout:modelLive?95000:30000});
      const record=await response.json();
      notify(response.ok()?record.review.request_id:null);
      // Keep the successful response in flight until the test kills the desktop.
      await new Promise(()=>{});
    } catch {notify(null);}
  },{times:1});
  await sendReview();
  const heldId=await submitted;
  const afterReview=await snapshot();
  if(!heldId || afterReview.review.request_id!==heldId || afterQuestion.chat_messages.length!==2 ||
    writes.length!==2 || errors.length) throw Error('Could not hold independently committed annotation receipts');
  const result={id,questionId:afterQuestion.chat_messages[0].question_request_id,reviewId:heldId,writes:writes.length,ipcScoped};
  if(denyBrowserStorage) result.nativeOnlyMarker=await page.evaluate(()=>
    !Object.keys(sessionStorage).some(k=>/^gentactix-documentary-(question|review):/.test(k)) &&
    !Object.keys(localStorage).some(k=>k.startsWith('gentactix-archive-annotation-fallback:')) &&
    !location.hash.includes('gentactix-annotation='));
  return result;
}
