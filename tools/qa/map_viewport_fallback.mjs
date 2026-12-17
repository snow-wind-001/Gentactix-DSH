import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [module,raw]=process.argv.slice(2);
const {api,front,engine,out,sid,baseline,offscreenErrors}=JSON.parse(raw);
assert([api,front].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert(/^[a-f0-9]{12}$/.test(sid));
const browser=await createRequire(import.meta.url)(module)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
const tileUrl=/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/;
const placeholder='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#416578"/></svg>';
let mode='online',requests=0,failed=0;
let allowFailure;
const hold=new Promise(resolve=>{allowFailure=resolve;});
await context.route(url=>![api,front].includes(url.origin),async route=>{
  if (!tileUrl.test(route.request().url())) return route.abort();
  requests++;
  if (mode==='hold') {
    await hold;
    failed++;
    return route.abort().catch(()=>{});
  }
  return route.fulfill({contentType:'image/svg+xml',body:placeholder});
});
const page=await context.newPage();
page.setDefaultTimeout(12000);
const errors=[],writes=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',req=>{
  if(req.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(req.method())) writes.push(req.method());
});
const map=page.getByRole('region',{name:'战场态势地图',exact:true});
const status=page.getByTestId('map-base-status');
const online=()=>status.getByRole('button',{name:'恢复在线底图',exact:true});
const loaded=()=>map.evaluate(el=>{
  const viewport=el.getBoundingClientRect();
  const tiles=[...el.querySelectorAll('img.leaflet-tile-loaded')].map(img=>img.getBoundingClientRect());
  const visible=tiles.filter(tile=>tile.left<viewport.right && tile.right>viewport.left &&
    tile.top<viewport.bottom && tile.bottom>viewport.top);
  return {all:tiles.length,visible:visible.length,viewportWidth:viewport.width};
});
const pan=async(key='ArrowRight')=>{
  await map.press(key);
  await page.waitForFunction(()=>!document.querySelector('.map-workbench .leaflet-pan-anim'));
};

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator(`.saved-battle[data-session-id="${sid}"]`).getByRole('button',{name:/打开战局/}).press('Enter');
  await page.getByTestId('fixed-archive-map-entry').getByText('地图为已保存第 1 条',{exact:true}).waitFor();
  await map.locator('img.leaflet-tile-loaded').first().waitFor();
  await status.waitFor({state:'hidden'});
  assert((await loaded()).visible>0);
  const initialRequests=requests;
  mode='hold';
  await map.focus();
  if (offscreenErrors) {
    let pans=0;
    while (requests===initialRequests && pans<6) { await pan(); pans++; }
    await page.waitForFunction(()=>document.querySelectorAll('.map-workbench .leaflet-tile').length>0);
    assert(requests>initialRequests && (await loaded()).visible>0);
    mode='online';
    allowFailure();
    await status.getByText(/瓦片未载入/).waitFor();
    const failedInView=await status.innerText();
    for(let i=0;i<pans;i++) await pan('ArrowLeft');
    const failures=await map.evaluate(el=>{
      const view=el.getBoundingClientRect();
      const failed=[...el.querySelectorAll('img.leaflet-tile:not(.leaflet-tile-loaded)')]
        .filter(tile=>tile.complete && !tile.naturalWidth).map(tile=>tile.getBoundingClientRect());
      return {kept:failed.length, visible:failed.filter(tile=>tile.left<view.right && tile.right>view.left &&
        tile.top<view.bottom && tile.bottom>view.top).length};
    });
    assert(failures.kept>0 && failures.visible===0 && (await loaded()).visible>0);
    if (baseline) await status.getByText(/瓦片未载入/).waitFor();
    else await status.waitFor({state:'hidden'});
    assert.deepEqual(errors,[]);
    assert.deepEqual(writes,[]);
    console.log(JSON.stringify({partialFailureShownInView:failedInView.includes('瓦片未载入'),
      offscreenFailuresRetained:failures.kept,visibleFailedTiles:failures.visible,
      staleNoticeVisible:baseline,healthyTilesKeptOnline:true,pageErrors:errors,writes:0}));
  } else {
    let panels=0;
    for (;panels<12;panels++) {
      await pan();
      if (!(await loaded()).visible) break;
    }
    assert(panels<12 && requests>initialRequests);
    const offscreen=await loaded();
    assert(offscreen.all>0 && offscreen.visible===0, `Pan did not retain old tiles outside the current viewport: ${JSON.stringify(offscreen)}`);
    mode='online';
    allowFailure();
    let outcome;
    if(baseline){
      await status.getByText(/瓦片未载入/).waitFor();
      assert(!await online().count() && (await loaded()).all>0 && (await loaded()).visible===0);
      await page.screenshot({path:path.join(out,'offscreen-prevented-fallback.png')});
      outcome={offscreenCacheBlockedFallback:true};
    } else {
      await status.getByText(/在线底图不可用.*已临时显示离线/).waitFor();
      await online().waitFor();
      await page.screenshot({path:path.join(out,'viewport-offline.png')});
      assert.notEqual(await page.evaluate(()=>JSON.parse(localStorage.getItem('gentactix-map-base-v1')??'{}').offline),true);
      const noRequests=requests;
      await pan();
      assert.equal(requests,noRequests);
      await online().press('Enter');
      await map.locator('img.leaflet-tile-loaded').first().waitFor();
      await status.waitFor({state:'hidden'});
      assert((await loaded()).visible>0);
      outcome={fellBackWhenVisibleTilesFailed:true,manualRestore:true,offlinePanDidNotRetry:true};
    }
    assert(failed>0);
    assert.deepEqual(errors,[]);
    assert.deepEqual(writes,[]);
    console.log(JSON.stringify({...outcome,offscreenCachedAtFailure:offscreen.all,visibleCachedAtFailure:offscreen.visible,
      failedTileResponses:failed,keyboardPans:panels+1,pageErrors:errors,writes:0}));
  }
} finally { allowFailure(); await browser.close(); }
