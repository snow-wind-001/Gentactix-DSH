// Isolated source-only checkpoint writes in two Chromium windows.
async (page, fixture) => {
  const {api,ui,a,b,peer}=fixture;
  for(const url of [api,ui,...(peer?[peer]:[])]){
    if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw Error('Use isolated loopback services');
  }
  const browser=page.context().browser();
  if(!browser) throw Error('Independent browser windows are unavailable');
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  const contexts=[], writings=[], errors=[];
  const path=id=>api+'/api/sessions/'+id;
  const hold=api+'/__qa/archive-hold/'+a;
  const entry=(p,n)=>p.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const advance=p=>p.getByRole('button',{name:'推进下一史料事件',exact:true});
  const saved=async id=>await(await page.request.get(path(id))).json();
  const open=async id=>{
    const context=await browser.newContext({viewport:{width:390,height:844}});
    contexts.push(context);
    await context.addInitScript(id=>localStorage.setItem('gentactix-session',id),id);
    await context.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
    const tab=await context.newPage();
    tab.on('pageerror',e=>errors.push(e.message));
    tab.on('request',r=>{
      if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writings.push(r.url());
    });
    await tab.goto(ui+'/?backend='+api,{waitUntil:'domcontentloaded'});
    await entry(tab,1).waitFor();
    return tab;
  };
  let held=false;
  try {
    const [first,second]=await Promise.all([open(a),open(b)]);
    assert((await page.request.post(hold+'?phase=replace')).ok(),'Failed to stage the first archive');
    held=true;
    const receipt=peer ? null : first.waitForResponse(r=>r.url()===path(a)+'/next' && r.request().method()==='POST',{timeout:25000});
    await advance(first).click();
    let reached=false;
    const deadline=Date.now()+10000;
    while(Date.now()<deadline){
      if((await(await page.request.get(hold)).json()).reached){ reached=true; break; }
      await first.waitForTimeout(60);
    }
    assert(reached,'First window never reached the staged checkpoint');
    const peerRead=route=>route.fetch({url:peer+route.request().url().slice(api.length)}).then(response=>route.fulfill({response}));
    const isSnapshot=url=>url.origin===api && url.pathname==='/api/sessions/'+a && url.searchParams.has('expected_archive_instance');
    let checked=null;
    if(peer){
      await first.route(path(a)+'/progress',peerRead);
      await first.route(isSnapshot,peerRead);
      checked=first.waitForResponse(r=>r.request().method()==='GET' && r.url().startsWith(path(a)+'?') &&
        r.url().includes('expected_archive_instance='),{timeout:19000});
    }
    const reply=second.waitForResponse(r=>r.url()===path(b)+'/next' && r.request().method()==='POST',{timeout:8000});
    const start=Date.now();
    await advance(second).click();
    assert((await reply).ok(),'Unrelated archive did not commit');
    await entry(second,2).waitFor({timeout:8000});
    const secondMs=Date.now()-start;
    assert((await saved(a)).turn_count===0 && await entry(first,1).isVisible(),
      'First archive changed without release');
    assert((await saved(b)).turn_count===1,'Second archive only advanced in the UI');
    let peerWhileHeld=null;
    const review=first.getByTestId('archive-receipt-check');
    if(peer){
      const snapshot=await checked;
      const state=await snapshot.json();
      if(snapshot.ok()){
        await first.getByText(/目前仍保存于第 1 条。没有自动重试/).first().waitFor();
        assert(!await advance(first).isDisabled() && !await review.isVisible() && state.turn_count===0,
          'Expected the baseline peer to report a stale position as final');
        peerWhileHeld={status:200,code:null,advanceBlocked:false};
      } else {
        assert(snapshot.status()===409 && state.detail?.code==='archive_writer_busy','Unexpected peer confirmation status');
        await review.waitFor();
        assert(await advance(first).isDisabled() && await entry(first,1).isVisible(),'An in-flight receipt allowed another advance');
        peerWhileHeld={status:409,code:state.detail.code,advanceBlocked:true};
      }
    }
    assert((await page.request.delete(hold)).ok(),'Failed to release the first archive');
    held=false;
    if(!peer){
      assert((await receipt).ok(),'First archive did not commit after release');
    } else {
      await first.waitForFunction(async url=>(await (await fetch(url)).json()).turn_count===1,path(a),{timeout:9000});
      if(peerWhileHeld.advanceBlocked) await review.press('Enter');
      else await first.reload();
    }
    await entry(first,2).waitFor();
    assert((await saved(a)).turn_count===1 && !errors.length &&
      writings.length===2 && writings.includes(path(a)+'/next') && writings.includes(path(b)+'/next'),
      'Missing commit, duplicate writes or page exception');
    return {width:390,secondMs,secondCommittedWhileFirstHeld:true,entries:[2,2],writes:writings.length,pageErrors:errors,
      ...(peerWhileHeld?{peerWhileHeld,peerRecoveredAfterCommit:peerWhileHeld.advanceBlocked}: {})};
  } finally {
    if(held) await page.request.delete(hold);
    await Promise.all(contexts.map(context=>context.close()));
  }
}
