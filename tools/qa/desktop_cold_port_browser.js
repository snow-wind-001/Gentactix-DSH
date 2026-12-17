async (page,{api,sid,shot,phase})=>{
  const assert=(ok,message)=>{if(!ok) throw Error(message);};
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api) && page.url().startsWith('file://') &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the isolated packaged desktop');
  const errors=[],writes=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  const banner=page.getByTestId('desktop-backend-recovery');
  const occupied=banner.getByText('本机端口被另一服务占用，未连接该服务。',{exact:true});
  const retry=banner.getByRole('button',{name:'重启本机后端',exact:true});
  if(phase==='occupied') {
    await occupied.waitFor();
    await banner.getByText(new RegExp(api.replaceAll('.','\\.'))).waitFor();
    const before=await page.evaluate(async ({api,sid})=>{
      const desktop=window.gentactix;
      const state=await desktop.backendStatus();
      const saved=await desktop.readResumeId();
      let networkBlocked=false;
      try { await fetch(api+'/api/sessions',{cache:'no-store'}); }
      catch { networkBlocked=true; }
      window.__coldPortQa=[];
      desktop.onBackendState(update=>window.__coldPortQa.push(update.phase+':'+update.reason));
      return {phase:state?.phase,reason:state?.reason,networkBlocked,pinned:saved?.id===sid,
        launchInactive:document.querySelector('.launch-screen')?.inert===true};
    },{api,sid});
    assert(before.phase==='offline' && before.reason==='occupied' && before.networkBlocked && before.pinned &&
      before.launchInactive && !await page.getByTestId('map-workbench').count(),'Offline startup opened an unowned service or lost its saved choice');
    await page.keyboard.press('Tab');
    assert(await retry.evaluate(element=>element===document.activeElement),'Recovery is not the reachable first keyboard action');
    await page.keyboard.press('Enter');
    await page.waitForFunction(()=>window.__coldPortQa?.includes('restarting:') &&
      window.__coldPortQa.at(-1)==='offline:occupied');
    await occupied.waitFor();
    await page.waitForFunction(()=>document.activeElement?.textContent?.trim()==='重启本机后端');
    assert(!errors.length && !writes.length,'Retry while occupied produced a page error or a write');
    if(shot) await page.screenshot({path:shot});
    return {...before,retryRejectedUntilFree:true,keyboardRetryFocusPreserved:true,rendererWrites:0,pageErrors:errors};
  }
  await retry.press('Enter');
  await banner.waitFor({state:'detached'});
  await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
  const after=await page.evaluate(async sid=>({
    sameWindow:Array.isArray(window.__coldPortQa),
    state:(await window.gentactix.backendStatus())?.phase,
    restored:localStorage.getItem('gentactix-session')===sid,
  }),sid);
  assert(after.sameWindow && after.state==='ready' && after.restored && !writes.length && !errors.length,
    'Restart did not restore the original archive in place without writing');
  return {...after,entry:2,rendererWrites:0,pageErrors:errors};
}
