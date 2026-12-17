// Start in about:blank so no archive is decoded before the browser navigates.
async (page, fixture) => {
  const api=fixture.api ?? 'http://127.0.0.1:18809', origin=fixture.origin ?? 'http://127.0.0.1:15174';
  assertLocal(api);
  assertLocal(origin);
  const ui=origin+'/?backend='+api;
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  function assertLocal(url) {
    if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw Error('Use an isolated loopback service');
  }
  assert(page.url()==='about:blank' && /^[a-f0-9]{12}$/.test(fixture.id),'Use the isolated browser fixture');
  const health=await(await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Expected isolated reader');
  const writes=[],errors=[];
  page.on('request',r=>{if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method()))writes.push(r);});
  page.on('pageerror',e=>errors.push(e.message));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  await page.setViewportSize({width:390,height:844});
  await page.addInitScript(id=>{if(!localStorage.getItem('gentactix-session'))localStorage.setItem('gentactix-session',id);},fixture.id);
  let notify,release;
  const initial=new Promise(resolve=>{notify=resolve;});
  const hold=new Promise(resolve=>{release=resolve;});
  let polls=0;
  await page.route(api+'/api/sessions',async route=>{
    const n=++polls;
    if(n===2) await hold;
    try{
      const response=await route.fetch();
      if(n===1)notify(await response.json());
      await route.fulfill({response});
    }catch{if(n===1)notify(null);}
  });
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const entry=page.locator('.workspace-clock').getByText('史料事件 67',{exact:true});
  const recent=page.getByRole('tab',{name:/已保存战局/});
  const row=id=>page.locator('[data-session-id="'+id+'"]');
  const openManager=async()=>{
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    await recent.click();
  };
  const started=Date.now();
  await page.goto(ui);
  try{
    await entry.waitFor({timeout:14000});
    const recentMs=Date.now()-started;
    assert(await pointer()===fixture.id,'Opening the reader changed its registration');
    const first=await initial;
    assert(first?.remaining_restore_count>0,'Expected a partially validated list while the reader is already open');
    const other=first.sessions.find(item=>item.session_id!==fixture.id);
    assert(other?.archive_progress.entry===67,'No independently validated archive to open while the list is loading');
    await openManager();
    await page.getByRole('status').getByText(/正在核验其余/).waitFor();
    assert(!await page.getByText(/暂无已保存战局/).isVisible(),'The partial list appeared empty');
    await row(other.session_id).getByRole('button',{name:/打开战局/}).click();
    await entry.waitFor({timeout:14000});
    assert(await pointer()===other.session_id,'An available archive could not open while later files were pending');
    await openManager();
    release();
    await page.waitForFunction(expected=>document.querySelectorAll('.saved-battle[data-session-id]').length===expected,fixture.count,{timeout:30000});
    assert(await pointer()===other.session_id && !writes.length && !errors.length,
      'List completion took over selection, wrote to storage, or caused a page exception');
    const visits=[];
    if(fixture.visitAll){
      const ids=await page.locator('.saved-battle[data-session-id]').evaluateAll(rows=>rows.map(row=>row.dataset.sessionId));
      const sequence=[...ids.filter(id=>id!==fixture.id && id!==other.session_id),fixture.id];
      for(const id of sequence){
        const response=page.waitForResponse(r=>r.request().method()==='GET' && r.url().split('?')[0]===api+'/api/sessions/'+id);
        await row(id).getByRole('button',{name:/打开战局/}).click();
        const snapshot=await(await response).json();
        assert(snapshot.session_id===id && snapshot.archive_progress?.entry===67 &&
          snapshot.war_state?.history_replay?.status==='completed','Wrong completed archive snapshot');
        await entry.waitFor({timeout:14000});
        await page.waitForFunction(id=>localStorage.getItem('gentactix-session')===id,id);
        visits.push({id,entry:67});
        if(id!==fixture.id) await openManager();
      }
      assert(visits.length===fixture.count-1 && await pointer()===fixture.id && !writes.length && !errors.length,
        'Visiting all archives did not return to the original reading position');
    }
    return {recentMs,entry:67,firstRows:first.sessions.length,firstRemaining:first.remaining_restore_count,
      total:fixture.count,polls,openedAnotherWhilePending:true,selectionUnchangedOnCompletion:true,visits,writes:0,pageErrors:errors};
  }finally{release();}
}
