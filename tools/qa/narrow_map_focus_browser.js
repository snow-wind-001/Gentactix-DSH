import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import path from 'node:path';

export async function verifyNarrowMapFocus(page,{id,evidence,browserName,writes,errors,baseline}) {
  const file = path.join(evidence,'sessions',id+'.json');
  const checkpoint = readFileSync(file), before = writes.length;
  const map = page.locator('.workbench-canvas');
  const base = map.getByTestId('map-base-status');
  const restore = base.locator('button');
  const rail = page.getByTestId('analysis-tab-history');
  const right = page.getByTestId('analysis-panel');
  const left = page.getByTestId('left-panel');
  const leftButton = page.getByTestId('left-toggle');
  const history = page.getByTestId('history-replay');
  const preview = page.getByTestId('archival-preview-heading');
  const saved = page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
  const focusMap = page.getByTestId('focus-map');
  const isFocused = locator=>locator.evaluate(el=>document.activeElement===el);
  const blockState = expected => page.waitForFunction(value=>
    !!document.querySelector('.workbench-canvas')?.inert===value,expected);
  const waitFocused = locator => locator.evaluate(node=>new Promise((resolve,reject)=>{
    const until=performance.now()+1500;
    function check(){
      if(document.activeElement===node) return resolve();
      if(performance.now()>=until) return reject(new Error('Focused control was not restored'));
      requestAnimationFrame(check);
    }
    check();
  }));
  const targetUncovered = button => button.evaluate(el=>{
    const b=el.getBoundingClientRect();
    const hit=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
    return el.contains(hit);
  });
  const focusLastDrawerControl = drawer => drawer.evaluate(panel=>{
    const controls=[...panel.querySelectorAll('button,input,textarea,select,a[href],summary,[tabindex]')]
      .filter(node=>node.tabIndex>=0 && !node.disabled && node.getClientRects().length);
    controls.at(-1)?.focus();
    if(!panel.contains(document.activeElement)) throw Error('No keyboard control remained in the drawer');
  });
  const scanTabs = async count => {
    const visits=[];
    for(let i=0;i<count;i++){
      await page.keyboard.press('Tab');
      visits.push(await page.evaluate(()=>{
        const node=document.activeElement;
        const b=node.getBoundingClientRect(), hit=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
        return {map:!!node.closest('.workbench-canvas'), restore:node.matches('[data-testid="map-base-status"] button'),
          covered:!!hit?.closest('[data-testid="analysis-panel"],[data-testid="left-panel"]') && !node.contains(hit)};
      }));
    }
    return visits;
  };

  await page.setViewportSize({width:390,height:844});
  await base.getByText(/已临时显示离线/).waitFor();
  assert(await targetUncovered(restore),'Map restore was already covered without a drawer');
  await rail.press('Enter');
  await history.getByText('查找史料条目',{exact:true}).press('Enter');
  await history.getByRole('button',{name:'查看第 5 条史料',exact:true}).press('Enter');
  await preview.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
  await focusLastDrawerControl(right);
  const visits=await scanTabs(30);
  if(baseline){
    assert(visits.some(at=>at.map && at.restore && at.covered),
      'The original keyboard order did not reach the covered restore control');
    assert.equal(writes.length,before);
    assert.deepEqual(readFileSync(file),checkpoint);
    return {baseline:true,coveredRestoreReachedByTab:true,extraWrites:0,pageErrors:errors};
  }
  await blockState(true);
  assert(!visits.some(at=>at.map),'A visually obscured map entered the Tab order');
  assert(!await map.getByRole('region',{name:'战场态势地图',exact:true}).count(),
    'The covered map was still exposed as an interactive region');
  await page.setViewportSize({width:820,height:900});
  await blockState(true);
  assert(await preview.isVisible(),'The preview did not survive a tablet-width resize');
  await page.setViewportSize({width:1440,height:900});
  await blockState(false);
  assert(await right.isVisible() && await preview.isVisible() && await targetUncovered(restore));
  await leftButton.press('Enter');
  assert(await left.isVisible() && await right.isVisible(),'Desktop drawers stopped being independently accessible');
  await preview.focus();
  await page.setViewportSize({width:390,height:844});
  await blockState(true);
  await left.waitFor({state:'hidden'});
  assert(await isFocused(preview),'Resizing moved focus already inside the open preview');
  await page.setViewportSize({width:1440,height:900});
  await blockState(false);
  await restore.focus();
  assert(await isFocused(restore));
  await page.setViewportSize({width:390,height:844});
  await blockState(true);
  await waitFocused(rail);
  assert(await preview.isVisible(),'Resizing the reader closed a read-only preview');
  await page.screenshot({path:path.join(evidence,browserName+'-390-preview-focus.png')});
  await page.keyboard.press('Escape');
  await right.waitFor({state:'hidden'});
  await blockState(false);
  await waitFocused(rail);

  await leftButton.press('Enter');
  await left.waitFor();
  await blockState(true);
  await focusLastDrawerControl(left);
  assert(!(await scanTabs(24)).some(at=>at.map),'The left drawer exposed covered map controls');
  await focusMap.press('Enter');
  await left.waitFor({state:'hidden'});
  await blockState(false);
  await waitFocused(map.getByRole('region',{name:'战场态势地图',exact:true}));
  assert((await scanTabs(20)).some(at=>at.restore && !at.covered),'Returning to the map did not restore keyboard access');
  assert(await saved.isVisible());
  assert.deepEqual(readFileSync(file),checkpoint);
  assert.equal(writes.length,before);
  assert.deepEqual(errors,[]);
  return {narrowRightSkippedMap:true,narrowLeftSkippedMap:true,wideKeptMapAvailable:true,
    resizeReturnedFocus:true,resizePreservedDrawerFocus:true,escapeKeptFocus:true,explicitMapFocusRestored:true,
    resizeKeptOnlyFocusedDrawer:true,previewPreserved:true,extraWrites:0,pageErrors:errors};
}
