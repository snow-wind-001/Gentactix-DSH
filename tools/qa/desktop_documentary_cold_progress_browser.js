async (page,{phase,api,id,peerId,entry,baseline,out})=>{
  const assert=(condition,message)=>{if(!condition)throw Error(message);};
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api) && id!==peerId &&
    [id,peerId].every(key=>/^[a-f0-9]{12}$/.test(key)) &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the isolated desktop renderer');
  const writes=[], pageErrors=[];
  page.on('pageerror',error=>pageErrors.push(error.message));
  page.on('request',req=>{
    if(req.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(req.method())) writes.push(req.url());
  });
  const archivePath='/api/sessions/'+id;
  const archive=api+archivePath;
  const progress=archive+'/progress';
  const managerButton=page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true});
  const controls=async()=>{
    if(!await managerButton.isVisible()) await page.getByTestId('top-controls').press('Enter');
  };
  const manager=async()=>{
    await controls();
    await managerButton.and(page.locator(':enabled')).waitFor();
    await managerButton.press('Enter');
  };
  const clock=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const selection=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const waitForArchive=async(sid,n)=>{
    await clock(n).waitFor();
    assert(await selection()===sid,'Renderer restored the wrong archive');
  };
  const open=async(sid,n)=>{
    await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
    const row=page.locator('[data-session-id="'+sid+'"]');
    if(!await row.isVisible()) await page.getByRole('button',{name:'刷新存档列表',exact:true}).press('Enter');
    await row.getByRole('button',{name:/打开战局/}).press('Enter');
    await waitForArchive(sid,n);
  };
  const unchanged=()=>{
    assert(!writes.length && !pageErrors.length,'This read-only flow wrote data or raised a renderer error: '+
      JSON.stringify({writes:writes.length,pageErrors}));
  };
  if(phase==='prepare') {
    await open(id,entry);
    unchanged();
    return {originalOpened:true};
  }
  assert(phase==='restore','Unexpected desktop test phase');
  await waitForArchive(id,entry);
  const check=page.getByTestId('archive-receipt-check');
  const next=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const stop=page.getByTestId('archive-receipt-stop');
  const unavailable=route=>route.fulfill({status:503,json:{detail:'桌面验收读取暂不可用'},
    headers:{'access-control-allow-origin':'*'}});
  const guarded=url=>url.origin===api && url.pathname===archivePath && url.searchParams.get('check')==='advance';
  let statusRejects=0, guardedRejects=0;
  const statusFault=route=>{
    if(route.request().method()!=='GET') return route.continue();
    statusRejects++;
    return unavailable(route);
  };
  const guardedFault=route=>{
    if(route.request().method()!=='GET') return route.continue();
    guardedRejects++;
    return unavailable(route);
  };
  const rejected=page.waitForResponse(response=>response.status()===503 && response.url()===progress);
  await page.route(progress,statusFault);
  await page.reload({waitUntil:'domcontentloaded'});
  await rejected;
  await waitForArchive(id,entry);
  await controls();
  if(baseline){
    await page.getByTestId('operation-status-offline').waitFor();
    assert(await managerButton.isDisabled() && await next.isDisabled() && !await check.isVisible() && !await stop.isVisible(),
      'The prior desktop did not reproduce the blocked archive switch');
    unchanged();
    await page.screenshot({path:out+'/old-package-blocked.png'});
    return {entry, idleStatusFailureBlocksArchiveSwitch:true, noManualCheck:true, statusRejects, writes:0, pageErrors};
  }

  await next.and(page.locator(':enabled')).waitFor();
  assert(!await managerButton.isDisabled() && !await check.isVisible(),'Idle archive did not recover despite a readable checkpoint');
  await page.route(guarded,guardedFault);
  await page.reload({waitUntil:'domcontentloaded'});
  await waitForArchive(id,entry);
  await check.and(page.locator(':enabled')).waitFor();
  await controls();
  assert(guardedRejects>0 && !await managerButton.isDisabled() && await next.isDisabled(),
    'The unresolved checkpoint should affect advance only');
  await page.screenshot({path:out+'/new-package-readonly-check.png'});
  await page.unroute(guarded,guardedFault);
  const [saved]=await Promise.all([
    page.waitForResponse(r=>r.ok() && r.url().startsWith(archive+'?') &&
      /[?&]check=advance(?:&|$)/.test(r.url()) && r.request().method()==='GET'),
    check.press('Enter'),
  ]);
  const snapshot=await saved.json();
  assert(snapshot.session_id===id && snapshot.turn_count===entry-1,'The recovered result is not the original saved position');
  await page.getByText(`已核对存档仍在第 ${entry} 条。`,{exact:true}).first().waitFor();
  await next.and(page.locator(':enabled')).waitFor();
  await manager();
  await open(peerId,1);
  assert(!await check.isVisible() && !await stop.isVisible(),'Recovery notice leaked to the other archive');
  await manager();
  await open(id,entry);
  await next.and(page.locator(':enabled')).waitFor();
  unchanged();
  return {entry, idleStatusFailureUnblocked:true, manualReadOnlyCheck:true, switchedArchives:true,
    originalSelectionRestored:true, statusRejects, guardedRejects, writes:0, pageErrors};
}
