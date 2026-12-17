async (page,{api,sid,phase,shot})=>{
  const assert=(ok,message)=>{if(!ok) throw Error(message);};
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api) && page.url().startsWith('file://') &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the isolated packaged desktop');
  const errors=[],writes=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  const banner=page.getByTestId('desktop-backend-recovery');
  const retry=banner.getByRole('button',{name:'重启本机后端',exact:true});
  if(phase==='waiting') {
    await banner.getByText('正在启动本机后端…',{exact:true}).waitFor();
    const before=await page.evaluate(async ({api,sid})=>{
      const desktop=window.gentactix;
      const state=await desktop.backendStatus();
      const saved=await desktop.readResumeId();
      let networkBlocked=false;
      try { await fetch(api+'/api/sessions',{cache:'no-store'}); }
      catch { networkBlocked=true; }
      window.__slowStartQa=true;
      return {state:state?.phase,pinned:saved?.id===sid,networkBlocked,
        configurationDeferred:!performance.getEntriesByType('resource').some(entry=>entry.name===api+'/api/llm/config'),
        launchInactive:document.querySelector('.launch-screen')?.inert===true};
    },{api,sid});
    assert(before.state==='restarting' && before.pinned && before.launchInactive && before.networkBlocked && before.configurationDeferred &&
      !await retry.count() && !await page.getByTestId('map-workbench').count() && !errors.length && !writes.length,
      'Startup did not display an inert window while the owned backend was unready');
    if(shot) await page.screenshot({path:shot});
    return {...before,rendererWrites:0,pageErrors:errors};
  }
  if(phase==='timeout') {
    await banner.getByText('本机后端未在等待时间内就绪，可重试或查看应用日志。',{exact:true}).waitFor({timeout:70_000});
    await page.keyboard.press('Tab');
    const state=await page.evaluate(()=>window.gentactix.backendStatus());
    assert(state?.reason==='start_timeout' && state.phase==='offline' && state.canRestart &&
      await retry.evaluate(button=>document.activeElement===button) && !errors.length && !writes.length,
      'Timeout did not keep the window open with a keyboard-reachable retry');
    if(shot) await page.screenshot({path:shot});
    return {state:state.phase,reason:state.reason,keyboardReachable:true,rendererWrites:0,pageErrors:errors};
  }
  if(phase==='retry') await retry.press('Enter');
  await banner.waitFor({state:'detached'});
  await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
  const after=await page.evaluate(async sid=>({
    sameWindow:window.__slowStartQa===true,
    state:(await window.gentactix.backendStatus())?.phase,
    restored:localStorage.getItem('gentactix-session')===sid,
  }),sid);
  assert(after.sameWindow && after.state==='ready' && after.restored && !writes.length && !errors.length,
    'Readiness did not restore the saved position in the original window without writing');
  return {...after,entry:2,rendererWrites:0,pageErrors:errors};
}
