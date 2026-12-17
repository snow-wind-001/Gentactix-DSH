import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';

// All online tile responses are simulated. Only fixed-source reading is active.
export async function verifyMapBaseKeyboard(page,{id,evidence,browserName,writes,errors}) {
  const assert = (ok,message) => {if(!ok) throw Error(message);};
  const workbench=page.getByTestId('map-workbench');
  const map=workbench.getByRole('region',{name:'战场态势地图',exact:true});
  const notice=workbench.getByTestId('map-base-status');
  const online=notice.getByRole('button',{name:'恢复在线底图',exact:true});
  const offline=notice.getByRole('button',{name:'仅显示离线轮廓',exact:true});
  const layers=page.getByTestId('top-layers');
  const history=page.getByTestId('history-replay');
  const rail=page.getByTestId('analysis-tab-history');
  const preview=page.getByTestId('archival-preview-heading');
  const saved=page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
  const mapEntry=workbench.getByTestId('fixed-archive-map-entry');
  const tile=map.locator('.leaflet-tile-pane img.leaflet-tile-loaded');
  const isFocused=locator=>locator.evaluate(element=>element===document.activeElement);
  const file=path.join(evidence,'sessions',id+'.json');
  const digest=()=>createHash('sha256').update(readFileSync(file)).digest('hex');
  const first=digest(), startWrites=writes.length;
  const svg='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#416578"/></svg>';
  let mode='partial', pending;
  let partialLoaded=0, partialFailed=0;
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,async route=>{
    if(mode==='partial'){
      // A resize can discard the first requested tile. Use both outcomes
      // across the current viewport instead of relying on arrival order.
      const coordinates=new URL(route.request().url()).pathname.split('/').slice(-2);
      const [a,b]=coordinates.map(value=>Number(value.replace(/\.png$/i,'')));
      assert(coordinates.length===2 && Number.isInteger(a) && Number.isInteger(b),'Expected tile coordinates');
      if((a+b)%2!==0){ partialFailed++; return route.abort(); }
      partialLoaded++;
    }
    if(mode==='hold') {
      const request=pending;
      request.report();
      await request.gate;
      try { await route.fulfill({contentType:'image/svg+xml',body:svg}); }
      catch { /* Map switched layers before the old response was released. */ }
      finally {request.finish();}
      return;
    }
    return route.fulfill({contentType:'image/svg+xml',body:svg});
  });

  async function choosePartialProvider(){
    mode='partial';
    partialLoaded=partialFailed=0;
    await layers.press('Enter');
    await page.getByTestId('top-panel').getByRole('button',{name:/^(地形|卫星)底图$/}).press('Enter');
    await layers.press('Enter');
    try {
      await tile.first().waitFor();
      await notice.getByText(/瓦片未载入/).waitFor();
      assert(partialLoaded>0 && partialFailed>0,'Partial provider did not receive both fixture outcomes');
    } catch(error) {
      await page.screenshot({path:path.join(evidence,browserName+'-base-partial-failure.png')}).catch(()=>{});
      throw Error(`Partial base: ${partialLoaded} loaded / ${partialFailed} failed`,{cause:error});
    }
  }

  async function roundTrip(width,withPreview){
    await page.setViewportSize({width,height:900});
    await offline.waitFor();
    if(withPreview){
      if(!await history.isVisible()) await rail.press('Enter');
      await history.getByText('查找史料条目',{exact:true}).press('Enter');
      await history.getByRole('button',{name:'查看第 5 条史料',exact:true}).press('Enter');
      await preview.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
    }
    assert(await mapEntry.isVisible() && await mapEntry.innerText()==='地图为已保存第 1 条',
      'The map did not distinguish saved entry 1 from the read-only preview of entry 5');
    assert(await map.evaluate(element=>document.getElementById(element.getAttribute('aria-describedby'))?.textContent?.includes('已保存第 1 条')),
      'The map region did not describe which saved entry it shows');
    if(withPreview){
      await layers.press('Enter');
      const locate=page.getByTestId('top-panel').getByRole('button',{name:'定位已保存条目地名',exact:true});
      await locate.press('Enter');
      await layers.press('Enter');
      await rail.press('Enter');
      await preview.waitFor();
      assert(await saved.isVisible(), 'Centering saved places committed the preview');
    }
    await offline.focus();
    await page.keyboard.press('Enter');
    await online.waitFor();
    const offlineKeptAction=await isFocused(online);
    assert(offlineKeptAction,'Switching to offline lost focus instead of offering restore');
    assert(await notice.getByText(/无道路与高程/).isVisible(),'Offline selection was not reflected');
    const sourceBox=await workbench.getByTestId('history-deployment-gap').boundingBox();
    const offlineBox=await notice.boundingBox();
    assert(sourceBox && offlineBox && (sourceBox.y+sourceBox.height<=offlineBox.y+1 ||
      sourceBox.x+sourceBox.width<=offlineBox.x+1), 'The map entry notice overlapped the offline control');
    let report, release, finish;
    const requested=new Promise(resolve=>{report=resolve;});
    const firstHeldResponse=new Promise(resolve=>{finish=resolve;});
    pending={report,finish,gate:new Promise(resolve=>{release=resolve;})};
    mode='hold';
    let pendingNotice, switchedOfflineBeforeResponse=false;
    try {
      await page.keyboard.press('Enter');
      await requested;
      await notice.getByText('正在载入在线底图…',{exact:true}).waitFor();
      pendingNotice=await isFocused(offline);
      assert(pendingNotice,'Pending tiles lacked a focused offline action');
      await page.screenshot({path:path.join(evidence,`${browserName}-base-pending-${width}.png`)});
      if(withPreview){
        await page.keyboard.press('Enter');
        await online.waitFor();
        switchedOfflineBeforeResponse=await isFocused(online);
        assert(switchedOfflineBeforeResponse,'Could not switch offline while the online requests were held');
      }
    } finally {
      mode='pass';
      release();
    }
    if(switchedOfflineBeforeResponse){
      await firstHeldResponse;
      assert(await notice.getByText(/无道路与高程/).isVisible(),'Old online requests took over the offline choice');
      await page.keyboard.press('Enter');
    }
    await tile.first().waitFor();
    await notice.waitFor({state:'hidden'});
    const onlineFocusedMap=await isFocused(map);
    assert(await saved.isVisible() && digest()===first && (!withPreview || await preview.isVisible()),
      'Base-layer recovery changed the saved entry or dismissed the preview');
    assert(onlineFocusedMap,'Online recovery removed the focused action without focusing the map');
    const feedback=workbench.getByTestId('routine-notices');
    const feedbackVisible=await feedback.isVisible();
    if(feedbackVisible){
      const feedbackClear=()=>page.waitForFunction(()=>{
        const source=document.querySelector('[data-testid="history-deployment-gap"]')?.getBoundingClientRect();
        const feedback=document.querySelector('[data-testid="routine-notices"]')?.getBoundingClientRect();
        return source && feedback && source.bottom<=feedback.top+1;
      },null,{timeout:1800});
      await feedbackClear();
      const summary=feedback.locator('summary');
      await summary.press('Enter');
      assert(await feedback.getAttribute('open')!==null,'Runtime notices could not open from the keyboard');
      await feedbackClear();
      await summary.press('Enter');
      await feedbackClear();
    }
    await page.screenshot({path:path.join(evidence,`${browserName}-base-${width}.png`)});
    return {width,withPreview,offlineKeptAction,onlineFocusedMap,pendingNotice,switchedOfflineBeforeResponse,mappedEntry:1,
      routineFeedbackDidNotCoverNotice:feedbackVisible ? true : null};
  }

  await page.setViewportSize({width:1440,height:900});
  await choosePartialProvider();
  const wide=await roundTrip(1440,true);
  await rail.press('Enter');
  await history.waitFor({state:'hidden'});
  await page.setViewportSize({width:390,height:900});
  await choosePartialProvider();
  const narrow=await roundTrip(390,false);
  assert(startWrites===writes.length && !errors.length,'The map issued a state write or caused a browser exception');
  return {controls:[wide,narrow],checkpointUnchanged:true,extraWrites:0,pageErrors:errors};
}
