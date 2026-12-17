async (initial,{front,api,sid,baseline,afterConflict})=>{
  const sources=new Set([front,api]);
  const path=api+'/api/sessions/'+sid;
  const original='请核对文书日期，取消测试。';
  const newQuestion='请说明这份文书的出处。';
  const assert=(ok,message)=>{if(!ok) throw Error(message);};
  const contexts=[], errors=[];
  assert([...sources].every(value=>/^http:\/\/127\.0\.0\.1:\d+$/.test(value)),'Use the isolated archive backend');
  async function open(){
    const ctx=await initial.context().browser().newContext({viewport:{width:390,height:844}});
    contexts.push(ctx);
    await ctx.route(url=>!sources.has(url.origin),r=>r.abort());
    const page=await ctx.newPage();
    page.on('pageerror',e=>errors.push(e.name));
    await page.goto(front+'/?backend='+api);
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
    await page.getByTestId('analysis-tab-chat').click();
    return page;
  }
  let release=()=>{};
  try {
    const [a,b]=await Promise.all([open(),open()]);
    const requestId=page=>page.waitForRequest(r=>r.url()===path+'/chat'&&r.method()==='POST');
    const waitResult=page=>page.waitForResponse(r=>r.url()===path+'/chat'&&r.request().method()==='POST');
    const stop=page=>page.locator('.workspace-quick-actions').getByRole('button',{name:'取消',exact:true});
    const draft=page=>page.getByRole('textbox',{name:'史料问题'});
    let submitted=false, peerStatuses=0, cancelRequestsFromB=0, questionRequestsFromB=0, rejectedStatus;
    let requestArrived;
    const intercepted=new Promise(r=>{requestArrived=r;});
    const delay=new Promise(r=>{release=r;});
    b.on('request',r=>{
      if(r.method()!=='POST') return;
      if(r.url()===path+'/cancel') cancelRequestsFromB++;
      if(r.url()===path+'/chat') questionRequestsFromB++;
    });
    await b.route(path+'/progress',async route=>{
      const actual=await route.fetch();
      const data=await actual.json();
      if(!submitted) Object.assign(data,{active:false,operation_id:null,progress:{}});
      else if(data.active) peerStatuses++;
      await route.fulfill({response:actual,json:data});
    });
    await b.route(path+'/chat',async route=>{
      if(route.request().method()!=='POST' || submitted) return route.continue();
      const result=await route.fetch();
      rejectedStatus=result.status();
      submitted=true;
      requestArrived();
      await delay;
      await route.fulfill({response:result});
    });
    const aResult=waitResult(a);
    const aRequest=requestId(a);
    await draft(a).fill(original);
    await draft(a).press('Enter');
    const idA=(await aRequest).postDataJSON().question_request_id;
    await a.waitForFunction(()=>!!document.querySelector('.workspace-quick-actions button:not(.advance-button):enabled'));
    const statusA=await (await a.request.get(path+'/progress')).json();
    assert(statusA.active && /^[a-f0-9]{32}$/.test(statusA.operation_id??''),'The first question is not active');
    const bResult=waitResult(b);
    const bRequest=requestId(b);
    await draft(b).fill(newQuestion);
    await draft(b).press('Enter');
    const idB=(await bRequest).postDataJSON().question_request_id;
    assert(idA && idB && idA!==idB,'Both tabs must submit distinct question identifiers');
    await intercepted;
    assert(rejectedStatus===409,'The second request did not encounter the occupied model lane');
    // One initial and two later server samples have reached the second tab
    // while its own 409 has not yet arrived.
    await b.waitForResponse(async r=>r.url()===path+'/progress' && peerStatuses>=2 && (await r.json()).active);
    if(baseline&&!afterConflict) await b.waitForFunction(()=>!!document.querySelector('.workspace-quick-actions button:not(.advance-button):enabled'));
    const borrowed=await stop(b).isEnabled();
    assert(baseline&&!afterConflict ? borrowed : !borrowed,'The second window borrowed the first window’s cancel target');
    assert(baseline || statusA.progress?.annotation_request_id===idA,'The status was not bound to the originating question');
    if(afterConflict) {
      release();
      const rejected=await bResult;
      assert((await rejected.json()).detail?.code==='documentary_annotation_busy','Expected the concrete busy response');
      await b.waitForFunction(message=>document.querySelector('.chat-input input')?.value===message,newQuestion);
      const failure=b.locator('.workspace-status-message.error').filter({hasText:'本次问答未开始'});
      if(baseline) {
        await b.waitForFunction(()=>!!document.querySelector('.workspace-quick-actions button:not(.advance-button):enabled'));
        assert(!await failure.count(),'Baseline did not hide the original refusal behind the other operation');
        const [cancelled]=await Promise.all([b.waitForResponse(r=>r.url()===path+'/cancel'&&r.request().method()==='POST'),
          stop(b).press('Enter')]);
        assert((await cancelled.json()).accepted && cancelled.request().postDataJSON().operation_id===statusA.operation_id,
          'Baseline did not cancel the first question after its own rejection');
        assert((await aResult).status()===409 && cancelRequestsFromB===1,'The foreign cancellation did not take effect');
        return {foreignCancelBeforeRefusal:borrowed,foreignCancelAfterRefusal:true,refusalOverwritten:true,
          cancelPostsFromSecondTab:cancelRequestsFromB,pageErrors:errors};
      }
      const observed=peerStatuses;
      await b.waitForResponse(async r=>r.url()===path+'/progress' && peerStatuses>observed && (await r.json()).active);
      assert(await failure.isVisible() && await stop(b).count()===0 && await stop(a).isEnabled(),
        'The refusal or cancellation controls became associated with the other question');
      assert((await b.request.post(api+'/fixture/release-documentary-question')).ok(),'Could not release the fixture');
      const completion=await aResult;
      const firstSaved=await completion.json();
      assert(completion.ok() && firstSaved.chat_messages.length===2,'The original question did not finish');
      await b.locator('.chat-log .msg.user').getByText(original,{exact:true}).waitFor();
      assert(await failure.isVisible() && await draft(b).inputValue()===newQuestion && cancelRequestsFromB===0 && questionRequestsFromB===1,
        'A passive refresh replaced the refusal, cleared the draft, or sent a write request');
      const again=waitResult(b);
      await draft(b).press('Enter');
      const saved=await again;
      const after=await saved.json();
      assert(saved.ok() && saved.request().postDataJSON().question_request_id===idB && after.chat_messages.length===4 &&
        after.chat_messages[0].content===original && after.chat_messages[2].content===newQuestion &&
        after.turn_count===firstSaved.turn_count && questionRequestsFromB===2 && !errors.length,
        'Manual retry did not save one new question after the independent completion');
      return {foreignCancelBeforeRefusal:borrowed,foreignCancelAfterRefusal:false,refusalPreserved:true,
        cancelPostsFromSecondTab:cancelRequestsFromB,originalFinished:true,passiveRefresh:true,automaticRetries:0,
        manualRetrySavedOnce:true,pageErrors:errors};
    }
    const owner=baseline?b:a;
    const [stopped]=await Promise.all([owner.waitForResponse(r=>r.url()===path+'/cancel'&&r.request().method()==='POST'),
      stop(owner).press('Enter')]);
    assert((await stopped.json()).accepted && stopped.request().postDataJSON().operation_id===statusA.operation_id,
      'Cancellation did not reach the first question as expected');
    const ended=await aResult;
    assert(ended.status()===409 && (await ended.json()).detail?.code==='documentary_annotation_cancelled',
      'The first query did not end with the explicit cancellation receipt');
    assert(cancelRequestsFromB===(baseline?1:0),'Unexpected cancellation from the second tab');
    await b.waitForResponse(async r=>r.url()===path+'/progress' && !(await r.json()).active);
    release();
    const rejected=await bResult;
    const detail=(await rejected.json()).detail;
    if(baseline) assert(typeof detail==='string' && detail.includes('取消当前操作'),'Baseline did not tell the second tab to cancel');
    else {
      assert(detail?.code==='documentary_annotation_busy','Concurrency rejection needs a specific receipt');
      await b.locator('.workspace-status-message.error').filter({hasText:'本次问答未开始'}).waitFor();
    }
    await b.waitForFunction(message=>document.querySelector('.chat-input input')?.value===message,newQuestion);
    const before=await (await a.request.get(path)).json();
    assert(before.chat_messages.length===0,'An unaccepted question was stored');
    const again=waitResult(b);
    await draft(b).press('Enter');
    const saved=await again;
    const after=await saved.json();
    assert(saved.ok() && saved.request().postDataJSON().question_request_id===idB && after.chat_messages.length===2 &&
      after.chat_messages[0].content===newQuestion && before.turn_count===after.turn_count && !errors.length,
      'The second question was not retained and committed exactly once after manual retry');
    return {foreignCancelExposed:borrowed,delayedConflictHttp:rejectedStatus,cancelPostsFromSecondTab:cancelRequestsFromB,
      retainedDraft:true,manualRetrySavedOnce:true,pageErrors:errors};
  } finally {
    release();
    for(const ctx of contexts.reverse()) {
      for(const page of ctx.pages()) await page.unrouteAll({behavior:'ignoreErrors'});
      await ctx.close();
    }
  }
}
