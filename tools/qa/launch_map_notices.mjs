import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, engine, widths, out} = JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const pw = createRequire(import.meta.url)(modulePath);
const browser = await pw[engine].launch();
const tileUrl = /(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/;
const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#416578"/></svg>';

async function inspect(page, {wide, stage, width}) {
  const boxes = await page.evaluate(() => {
    const legend = document.querySelector('.overview-label');
    const status = document.querySelector('.launch-map [data-testid="map-base-status"]');
    const button = status?.querySelector('button');
    const attribution = document.querySelector('.launch-map .leaflet-control-attribution');
    const window = document.querySelector('.scenario-window');
    const area = node => {
      const r = node?.getBoundingClientRect();
      return r ? {x:r.x,y:r.y,w:r.width,h:r.height} : null;
    };
    const caption = area(legend), notice = area(status), action = area(button), attr = area(attribution), panel=area(window);
    const overlaps = (a,b) => !!a && !!b && Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x)>0.5 &&
      Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y)>0.5;
    const hit = action ? document.elementFromPoint(action.x+action.w/2,action.y+action.h/2) : null;
    return {caption,notice,action,attr,overlap:overlaps(caption,notice),attributionOverlap:overlaps(attr,notice),
            panelOverlap:overlaps(panel,notice)||overlaps(panel,caption),buttonHit:!!button?.contains(hit)};
  });
  assert.equal(!!boxes.caption?.w,wide,`Unexpected legend visibility at ${width}px`);
  await page.screenshot({path:path.join(out,`${width}-${stage}.png`)});
  assert(boxes.notice && boxes.action, 'Missing map status or action');
  assert(!boxes.overlap, `${width}px ${stage}: legend overlaps map status ${JSON.stringify(boxes)}`);
  assert(!boxes.attributionOverlap, `${width}px ${stage}: map attribution overlaps status`);
  assert(!boxes.panelOverlap, `${width}px ${stage}: the scenario window covers map status or caption`);
  assert(boxes.buttonHit, `${width}px ${stage}: map action was visually covered`);
  return boxes;
}

async function verifyWidth(width) {
  const context = await browser.newContext({viewport:{width,height:900}});
  let online = false;
  let tileRequests = 0;
  await context.route(url=>url.origin!==front && url.origin!==api, route=>{
    if (!tileUrl.test(route.request().url())) return route.abort();
    tileRequests++;
    return online ? route.fulfill({contentType:'image/svg+xml',body:svg}) : route.abort();
  });
  const page = await context.newPage();
  const writes=[], pageErrors=[];
  page.on('pageerror',error=>pageErrors.push(error.message));
  page.on('request', request=>{
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  const wide=width>680, sideSpace=width>=1300;
  const map=page.getByRole('region',{name:'中国地图',exact:true});
  const notice=page.getByTestId('map-base-status');
  const off=notice.getByRole('button',{name:'仅显示离线轮廓',exact:true});
  const on=notice.getByRole('button',{name:'恢复在线底图',exact:true});
  const legend=page.locator('.overview-label');
  const focused = locator => locator.evaluate(node=>document.activeElement===node);
  try {
    await page.goto(front+'/?backend='+encodeURIComponent(api));
    await notice.getByText(/在线底图有 .* 块瓦片未载入/).waitFor({state:'attached'});
    let wideInitial = null, mapNoticeFocusRecoveredOnResize = false;
    if (sideSpace) {
      wideInitial=await inspect(page,{wide,stage:'failed-provider',width});
      await off.focus();
      await page.setViewportSize({width:1024,height:900});
      await notice.waitFor({state:'hidden'});
      await page.waitForFunction(()=>document.activeElement?.id==='scenario-title');
      mapNoticeFocusRecoveredOnResize=true;
      await page.setViewportSize({width,height:900});
      await off.waitFor();
    } else {
      assert(!await notice.isVisible() && !await legend.isVisible(), 'Map messages must not peek behind the manager');
    }
    if(!wide) assert(await page.locator('.launch-map[inert]').count(), 'Covered narrow background map was not inert');
    await page.getByRole('button',{name:'收起想定窗口',exact:true}).press('Enter');
    await off.waitFor();
    const afterCollapse = await inspect(page,{wide,stage:'map-only',width});
    await off.press('Enter');
    await on.waitFor();
    assert(await focused(on), 'Offline switch lost focus instead of offering Restore');
    await notice.getByText(/离线地理轮廓 · 无道路与高程/).waitFor();
    const offline = await inspect(page,{wide,stage:'offline',width});
    online = true;
    const beforeRestore=tileRequests;
    await page.keyboard.press('Enter');
    await map.locator('.leaflet-tile-pane img.leaflet-tile-loaded').first().waitFor();
    await notice.waitFor({state:'hidden'});
    await page.waitForFunction(()=>document.activeElement===document.querySelector('.launch-map .map-fill'));
    assert.equal(await legend.isVisible(),wide, 'Online recovery lost the overview legend');
    const health = await (await page.request.get(api+'/api/health')).json();
    assert(tileRequests>beforeRestore && health.session_count===0 && !health.harness_started);
    assert.deepEqual(writes,[]);
    assert.deepEqual(pageErrors,[]);
    return {engine,width,wideInitial,afterCollapse,offline,restoredFocus:true,legendVisibleAfterRecovery:wide,
            hiddenByManager:!sideSpace,mapNoticeFocusRecoveredOnResize,narrowMapRevealed:!wide,
            sessionCount:health.session_count,extraWrites:writes.length,pageErrors};
  } finally {
    await context.close();
  }
}

try {
  const rows=[];
  for(const width of widths) rows.push(await verifyWidth(width));
  console.log(JSON.stringify(rows));
} finally {await browser.close();}
