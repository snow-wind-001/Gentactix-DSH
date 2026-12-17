import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import path from 'node:path';

const tileUrl = /(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/;
const placeholder = '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#416578"/></svg>';

export async function verifyMapBaseFallback(page,{id,evidence,browserName,writes,errors,baseline}) {
  const map = page.getByRole('region', {name:'战场态势地图', exact:true});
  const notice = page.getByTestId('map-base-status');
  const restore = notice.getByRole('button', {name:'恢复在线底图', exact:true});
  const switchOff = notice.getByRole('button', {name:'仅显示离线轮廓', exact:true});
  const loaded = map.locator('img.leaflet-tile-loaded');
  const saved = page.getByTestId('fixed-archive-map-entry');
  const history = page.getByTestId('history-replay');
  const preview = page.getByTestId('archival-preview-heading');
  const historyTab = page.getByTestId('analysis-tab-history');
  const layerToolbar = page.getByTestId('top-layers');
  const layerPanel = page.getByTestId('top-panel');
  const nativeLayerToggle = map.locator('.leaflet-control-layers-toggle');
  const coveredPickerIsSkipped = () => nativeLayerToggle.evaluate(toggle=>{
    const before=document.activeElement;
    toggle.focus();
    return document.activeElement===before && document.activeElement!==toggle;
  });
  const checkpoint = path.join(evidence,'sessions',id+'.json');
  const initial = readFileSync(checkpoint), writeCount = writes.length;
  const calls = [];
  page.on('request', req => { if (tileUrl.test(req.url())) calls.push(req.url()); });
  const zoomIn = map.locator('.leaflet-control-zoom-in');
  const idle = () => page.waitForFunction(() => !document.querySelector('.map-workbench .leaflet-zoom-anim'));
  if (baseline) {
    await notice.getByText(/瓦片未载入/).waitFor();
    assert(await switchOff.isVisible());
    await Promise.all([page.waitForRequest(req=>tileUrl.test(req.url())), zoomIn.press('Enter')]);
    await idle();
    assert(calls.length > 0 && !await restore.count());
    assert.deepEqual(readFileSync(checkpoint), initial);
    return {baseline:true, failedProviderRequestedAgain:true, writes:0, pageErrors:errors};
  }

  await notice.getByText(/在线底图不可用.*已临时显示离线/).waitFor();
  assert(await restore.isVisible() && !await loaded.count());
  const actionIsNotCovered = () => restore.evaluate(button=>{
    const box=button.getBoundingClientRect();
    const hit=document.elementFromPoint(box.x+box.width/2,box.y+box.height/2);
    return button.contains(hit);
  });
  assert(await actionIsNotCovered(), 'The fallback action was covered in the narrow map');
  const callCount = calls.length;
  await zoomIn.press('Enter');
  await idle();
  assert.equal(calls.length, callCount, 'Zooming the fallback requested the failed provider again');
  assert.notEqual(await page.evaluate(()=>JSON.parse(localStorage.getItem('gentactix-map-base-v1') ?? '{}').offline), true);
  await page.setViewportSize({width:1440,height:900});
  if (!await history.isVisible()) await historyTab.press('Enter');
  await history.getByText('查找史料条目',{exact:true}).press('Enter');
  await history.getByRole('button',{name:'查看第 5 条史料',exact:true}).press('Enter');
  await preview.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
  assert(!await nativeLayerToggle.isVisible() && await coveredPickerIsSkipped());

  let release, received;
  const held = new Promise(resolve=>{release=resolve;});
  const requested = new Promise(resolve=>{received=resolve;});
  let mode='hold', partialLoaded=0, partialFailed=0;
  let pending=0, finished=0;
  await page.route(tileUrl,async route=>{
    if (mode==='hold') {
      pending++;
      received();
      await held;
      try { await route.fulfill({contentType:'image/svg+xml',body:placeholder}); }
      catch { /* Removing the timed-out provider can cancel a response. */ }
      finally { finished++; }
      return;
    }
    if (mode==='partial') {
      // A resize can discard the first requested tile before it is displayed.
      // Use spatially stable partial coverage instead of the arrival order.
      const column = Number(new URL(route.request().url()).pathname.split('/').at(-1));
      assert(Number.isInteger(column),'Expected a numeric terrain tile column');
      if (column%2) { partialFailed++; return route.abort(); }
      partialLoaded++;
    }
    return route.fulfill({contentType:'image/svg+xml',body:placeholder});
  });
  try {
    await restore.press('Enter');
    await requested;
    await notice.getByText('正在载入在线底图…',{exact:true}).waitFor();
    await notice.getByText(/在线底图响应超时.*已临时显示离线/).waitFor();
    assert(await restore.evaluate(button=>button===document.activeElement));
    assert(await actionIsNotCovered(), 'The archival preview drawer covered the retry action');
    assert(await preview.isVisible() && await saved.getByText('地图为已保存第 1 条').isVisible());
    assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('gentactix-map-base-v1')).offline), false);
    await page.screenshot({path:path.join(evidence,browserName+'-offline-fallback-1440.png')});
  } finally {
    mode='partial';
    release();
  }
  for (let i=0; i<60 && finished<pending; i++) await new Promise(resolve=>setTimeout(resolve,25));
  assert.equal(finished,pending);
  assert(await restore.isVisible() && !await loaded.count(), 'A timed-out request reinstated its provider');
  // Follow U03 through the visible workbench controls. A synthetic click
  // on Leaflet's covered radio can race its expansion click guard.
  await layerToolbar.press('Enter');
  const terrain = layerPanel.getByRole('button',{name:'地形底图',exact:true});
  await Promise.all([
    page.waitForRequest(req=>new URL(req.url()).pathname.includes('/World_Topo_Map/')),
    terrain.press('Enter'),
  ]);
  await layerPanel.getByRole('button',{name:'卫星底图',exact:true}).waitFor();
  const awaitTile = async stage => {
    try { await loaded.first().waitFor({timeout:12000}); }
    catch(error) {
      await page.screenshot({path:path.join(evidence,browserName+'-map-'+stage+'-failure.png')}).catch(()=>{});
      throw Error(`${stage}: no visible tile, partial responses ${partialLoaded} loaded / ${partialFailed} failed`,{cause:error});
    }
  };
  await awaitTile('partial');
  await notice.getByText(/瓦片未载入/).waitFor();
  assert(partialLoaded>0 && partialFailed>0 && await switchOff.isVisible(), 'A partially working provider was not kept online');
  await layerPanel.getByRole('button',{name:'向上收起工具面板',exact:true}).press('Enter');
  await nativeLayerToggle.waitFor();
  await historyTab.press('Enter');
  await preview.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
  assert(!await nativeLayerToggle.isVisible() && await coveredPickerIsSkipped());
  mode='pass';
  await switchOff.press('Enter');
  await restore.press('Enter');
  await awaitTile('restored');
  await notice.waitFor({state:'hidden'});
  assert(await preview.isVisible() && await saved.getByText('地图为已保存第 1 条').isVisible());
  assert.equal(writes.length,writeCount);
  assert.deepEqual(readFileSync(checkpoint), initial);
  assert.deepEqual(errors,[]);
  return {failedProviderStopped:true, timedOutProviderStopped:true, staleTilesIgnored:true, manualRestore:true,
    partialProviderKeptOnline:true, preferencePreserved:true, previewPreserved:true, actionNotCovered:true,
    terrainSelectedFromToolbar:true, coveredPickerSkipped:true, pickerAvailableAfterDrawerClosed:true,
    extraWrites:0, pageErrors:errors};
}
