async (page,{ui, api, total, phase, sid, receipts})=>{
  const errors=[];
  page.on('pageerror',e=>errors.push(e.name));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
  const event=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const label=page.getByTestId('execution-kind');
  function capture(path) {return page.waitForResponse(r=>r.url()===api+path && r.request().method()==='POST');}
  const apiGet=async path=>{
    const response=await page.request.get(api+path);
    if(!response.ok()) throw Error('Documentary read failed: '+response.status());
    return response.json();
  };
  const next=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  let delivered=0;
  let served=0;
  if(phase==='cold') page.on('request',request=>{
    if(request.url().startsWith(api+'/api/sessions/') && request.method()!=='GET') delivered++;
  });
  await page.goto(ui+'/?backend='+api);
  let interiorKeyboardFocus=null;
  let terminalKeyboardFocus=null;
  let manuallyMovedFocus=null;
  const focusKind=()=>page.evaluate(()=>document.activeElement?.classList.contains('advance-button') ? 'advance' : document.activeElement?.dataset.testid || document.activeElement?.tagName);
  if(phase==='walk'){
    await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
    await page.locator('.battle-option').first().click();
    await page.getByRole('button',{name:/继续配置/}).click();
    await page.locator('#draft-mode').selectOption('analysis');
    await page.getByTestId('execution-backend').selectOption('narrative');
    const version=page.locator('#replay-source-version');
    await version.locator('option[value="1.4.0"]').waitFor({state:'attached'});
    await version.selectOption('1.4.0');
    const [created]=await Promise.all([capture('/api/sessions/documentary-launch'),page.getByTestId('launch-start').click()]);
    if(!created.ok()) throw Error('Could not create the public documentary session');
    sid=(await created.json()).session_id;
    await event(1).waitFor();
    if (await next.isDisabled()) throw Error('A committed first entry should not start another recovery wait');
    const path='/api/sessions/'+sid;
    const before=await apiGet(path);
    const digest=before.war_state.history_replay.dataset_hash;
    const route=api+path+'/next';
    let releaseHold, responseHeld;
    const hold = new Promise(resolve=>{releaseHold=resolve;});
    const held = new Promise(resolve=>{responseHeld=resolve;});
    // Lose the response only after the final entry committed.
    await page.route(route,async request=>{
      if(request.request().method()!=='POST') return request.continue();
      const cursor=request.request().postDataJSON().expected_turn;
      if(cursor===1){
        const actual=await request.fetch();
        responseHeld();
        await hold;
        return request.fulfill({response:actual});
      }
      if(cursor!==total-2) return request.continue();
      const completed=await request.fetch();
      served=completed.status();
      await request.abort('connectionreset');
    });
    page.on('request',request=>{
      if(request.url()===route && request.method()==='POST') delivered++;
    });
    for(let i=1;i<total;i++){
      const pinned=await apiGet(path+'/history-events/'+i+'?dataset_hash='+digest);
      if(i===2){
        await next.focus();
        const response=capture(path+'/next');
        await next.press('Enter');
        try{
          await held;
          await page.getByTestId('top-controls').click();
        } finally { releaseHold(); }
        if(!(await response).ok()) throw Error('Intermediate documentary advance failed');
      } else if(i<total-1){
        if(i===1) await next.focus();
        const [response]=await Promise.all([capture(path+'/next'),i===1?next.press('Enter'):next.click()]);
        if(!response.ok()) throw Error('Could not read entry '+(i+1));
      } else {
        await next.focus();
        await next.press('Enter');
      }
      await event(i+1).waitFor();
      if(i===1){
        await page.waitForFunction(()=>document.activeElement?.classList.contains('advance-button'));
        interiorKeyboardFocus=await focusKind();
      }
      if(i===2){
        manuallyMovedFocus=await focusKind();
        if(manuallyMovedFocus!=='top-controls') throw Error('Completion stole focus from a deliberate click');
      }
      if(i===total-1){
        await page.waitForFunction(()=>document.activeElement?.dataset.testid==='top-controls');
        terminalKeyboardFocus=await focusKind();
      }
      const frame=await apiGet(path);
      if(frame.turn_count!==i || frame.history_commentary?.cursor!==i ||
         frame.war_state.history_replay.event.event!==pinned.replay.event.event)
        throw Error('Displayed source or saved commentary disagreed with frozen entry '+(i+1));
    }
    await page.getByText('未收到讲解回执，已从存档恢复此条讲解。',{exact:true}).first().waitFor();
    if(delivered!==total-1 || served!==200) throw Error('Final entry was duplicated or failed');
    // A lingering client sending the last saved cursor still cannot create another entry.
    const beyond=await page.request.post(api+path+'/next',
      {data:{expected_turn:total-1}});
    if(beyond.status()!==409) throw Error('The API did not reject the extra advance cleanly');
  }
  await event(total).waitFor();
  await label.getByText(/史料帧已读完/).waitFor();
  if(!await page.getByRole('button',{name:'史料讲解已读完',exact:true}).isDisabled()) throw Error('The completed reader did not disable advance');
  await page.getByTestId('analysis-tab-history').click();
  const generated=page.getByTestId('archive-commentary');
  await generated.getByRole('heading',{name:'DSH 讲解 · 模型生成'}).waitFor();
  const saved=await apiGet('/api/sessions/'+sid);
  const health=await apiGet('/api/health');
  if(saved.turn_count+1!==total || saved.history.length!==total ||
     saved.war_state.history_replay.event.archive_entry_id!=='shantou-ceremony' ||
     saved.history_commentary.explanation!==('夹具只读文书释义第 '+total+' 条。') ||
     health.harness_started || health.runtime?.enabled!==false || errors.length ||
     (phase==='cold' && delivered!==0))
    throw Error('The saved terminal commentary required a model or changed on reopen');
  return {sid,entries:total,completed:true,postedAdvances:delivered,finalCommitHttp:served,
    archivePinned:true,stillReadable:true,noRunningModel:true,interiorKeyboardFocus,terminalKeyboardFocus,manuallyMovedFocus,pageErrors:errors};
}
