// Run with the isolated reader API on port 18742. Tiles are not fetched.
async (page, desktopArchive) => {
  const options=await page.evaluate(()=>({...Object.fromEntries(new URLSearchParams(location.search)),
    desktop:window.gentactix?.backendUrl}));
  const api=options.desktop || 'http://127.0.0.1:18742';
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  assert(options.desktop ? page.url().startsWith('file://') && /^http:\/\/127\.0\.0\.1:\d+$/.test(api) :
    options.backend===api,'Use the isolated reader API');
  const health=await(await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Expected isolated fixed reader');
  const errors=[],writes=[],tileRequests=[];
  let tryPartial=false, partialLoaded=false;
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method()))writes.push(r);});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>{
    tileRequests.push(r.request().url());
    if(tryPartial && !partialLoaded){
      partialLoaded=true;
      return r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>'});
    }
    return r.abort();
  });
  if(!options.desktop) await page.setViewportSize({width:Number(options.width)||390,height:844});
  const width=await page.evaluate(()=>innerWidth);
  let id=desktopArchive || options.archive;
  if(!id){
    const ticket=await page.evaluate(()=>crypto.randomUUID().replaceAll('-',''));
    const created=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:ticket,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
    assert(created.ok(),'Could not create archive fixture');
    id=(await created.json()).session_id;
  }
  const path=api+'/api/sessions/'+id;
  const original=await(await page.request.get(path)).json();
  assert(original.settings?.history_source_only && original.archive_identity,'Use a fixed reader');
  if(!options.desktop){
    await page.evaluate(value=>{localStorage.setItem('gentactix-session',value);},id);
    await page.reload();
  }
  const workbench=page.getByTestId('map-workbench');
  const map=workbench.getByRole('region',{name:'战场态势地图',exact:true});
  const mapStatus=workbench.getByTestId('map-base-status');
  const sourceNotice=workbench.getByTestId('history-deployment-gap');
  await map.waitFor();
  await sourceNotice.waitFor();
  if(options.baseline==='1'){
    await mapStatus.getByText(/在线底图有/).waitFor();
    const legacy=map.locator('a.leaflet-control-fullscreen');
    const tabIndex=await legacy.evaluate(node=>node.tabIndex);
    const keyboardFocused=await legacy.evaluate(node=>{node.focus();return document.activeElement===node;});
    await page.keyboard.press('Enter');
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    const keyboardEntered=await page.evaluate(()=>!!document.fullscreenElement);
    if(!keyboardEntered) await legacy.click();
    await page.waitForFunction(()=>!!document.fullscreenElement);
    const result=await page.evaluate(()=>({mapOnly:document.fullscreenElement?.classList.contains('map-fill'),
      showsOfflineControl:document.fullscreenElement?.contains(document.querySelector('[data-testid="map-base-status"]')),
      showsSourceNotice:document.fullscreenElement?.contains(document.querySelector('[data-testid="history-deployment-gap"]'))}));
    await page.evaluate(()=>document.exitFullscreen());
    return {tabIndex,keyboardFocused,keyboardEntered,...result};
  }
  await mapStatus.getByText(/在线底图不可用.*已临时显示离线/).waitFor();
  const failedRequests=tileRequests.length;
  await map.locator('.leaflet-control-zoom-in').press('Enter');
  await page.waitForFunction(()=>!document.querySelector('.map-workbench .leaflet-zoom-anim'));
  assert(tileRequests.length===failedRequests,'Zooming the fallback requested the failed provider again');
  tryPartial=true;
  await mapStatus.getByRole('button',{name:'恢复在线底图',exact:true}).click();
  await map.locator('img.leaflet-tile-loaded').first().waitFor();
  await mapStatus.getByText(/瓦片未载入/).waitFor();
  const fullscreen=map.getByRole('button',{name:'展开全屏地图',exact:true});
  const leave=map.getByRole('button',{name:'退出全屏地图',exact:true});
  const historyTab=workbench.getByTestId('analysis-tab-history');
  const nativeLayers=map.locator('.leaflet-control-layers-toggle');
  const wideDrawer=width>=1100;
  if(wideDrawer){
    if(await historyTab.getAttribute('aria-expanded')!=='true') await historyTab.press('Enter');
    await nativeLayers.waitFor({state:'hidden'});
  }
  if(options.desktop) await workbench.evaluate(element=>{
    const shell=element.querySelector('.map-shell');
    const original=shell.requestFullscreen;
    shell.requestFullscreen=async function(){
      window.__archiveFullscreenDiagnostic={enabled:document.fullscreenEnabled,active:navigator.userActivation.isActive};
      try{return await original.call(this);}
      catch(error){window.__archiveFullscreenDiagnostic.error=String(error);throw error;}
    };
  });
  await fullscreen.focus();
  assert(await fullscreen.evaluate(node=>document.activeElement===node && node.tabIndex===0),'Fullscreen is not keyboard reachable');
  await page.keyboard.press('Enter');
  try{await leave.waitFor({timeout:7000});}
  catch(error){
    if(!options.desktop) throw error;
    throw Error('Desktop fullscreen did not open: '+JSON.stringify(await page.evaluate(()=>window.__archiveFullscreenDiagnostic)));
  }
  await page.waitForFunction(()=>{
    const fs=document.fullscreenElement;
    return fs?.classList.contains('map-shell') &&
      fs.contains(document.querySelector('[data-testid="map-base-status"]')) &&
      fs.contains(document.querySelector('[data-testid="history-deployment-gap"]'));
  });
  if(wideDrawer) await nativeLayers.waitFor();
  assert(await leave.getAttribute('aria-label')==='退出全屏地图','Fullscreen state was not announced');
  await mapStatus.getByRole('button',{name:'仅显示离线轮廓',exact:true}).click();
  await mapStatus.getByText(/无道路与高程/).waitFor();
  assert(await workbench.evaluate(()=>!!document.fullscreenElement),'Switching offline exited fullscreen');
  if(options.capture==='1')
    await page.screenshot({path:'.cache/qa/commercial-2026-12-09/archive-fullscreen/offline-fullscreen-390.png'});
  await leave.focus();
  await page.keyboard.press('Space');
  await fullscreen.waitFor();
  await page.waitForFunction(()=>!document.fullscreenElement);
  assert(await fullscreen.getAttribute('aria-label')==='展开全屏地图','Exit did not update the control');
  if(wideDrawer){
    await nativeLayers.waitFor({state:'hidden'});
    await historyTab.press('Enter');
    await nativeLayers.waitFor();
  }
  // Simulate only denial of the browser UI capability in this disposable page.
  await page.evaluate(()=>{
    document.querySelector('.map-workbench .map-shell').requestFullscreen=()=>Promise.reject(new Error('QA: fullscreen denied'));
  });
  await fullscreen.click();
  await workbench.getByTestId('map-fullscreen-status').getByText(/未能切换全屏/).waitFor();
  assert(await mapStatus.getByText(/无道路与高程/).isVisible(),'Fullscreen denial broke the map');
  await page.evaluate(()=>{
    document.querySelector('.map-workbench .map-shell').requestFullscreen=()=>new Promise(()=>{});
  });
  await fullscreen.click();
  await workbench.getByTestId('map-fullscreen-status').getByText(/暂未切换全屏/).waitFor({timeout:6000});
  assert(await mapStatus.getByText(/无道路与高程/).isVisible(),'A pending fullscreen request blocked the map');
  const beforeReload=tileRequests.length;
  await page.reload();
  await mapStatus.getByText(/无道路与高程/).waitFor();
  assert(tileRequests.length===beforeReload,'Offline preference was lost');
  const now=await(await page.request.get(path)).json();
  assert(now.turn_count===original.turn_count && now.archive_identity.instance===original.archive_identity.instance &&
    !writes.length && !errors.length,'Fullscreen changed the archive or raised a browser error');
  return {width,entry:now.turn_count+1,keyboardEntry:true,keyboardExit:true,
    automaticFallbackBeforeFullscreen:true,noProviderRequestsAfterFallback:true,
    offlineControlInFullscreen:true,sourceNoticeInFullscreen:true,denialHandled:true,
    wideDrawerFullscreenLayerPicker:wideDrawer,
    delayHandled:true,offlineSurvivedReload:true,browserWrites:0,pageErrors:errors};
}
