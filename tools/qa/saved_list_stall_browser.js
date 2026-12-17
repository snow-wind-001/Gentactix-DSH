import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';

// Simulate successful incremental responses while another reader holds a
// deferred checkpoint lock. The rows and the eventual retry use the real API.
export async function verifySavedListStall(page,{id,api,origin,evidence,browserName,writes,errors}) {
  const assert = (ok,detail) => { if(!ok) throw Error(detail); };
  const listing = api+'/api/sessions';
  const file = path.join(evidence,'sessions',id+'.json');
  const digest = () => createHash('sha256').update(readFileSync(file)).digest('hex');
  const original = digest(), originalWrites = writes.length;
  const real = await page.request.get(listing);
  assert(real.ok(),'Could not read the isolated saved list');
  const rows = await real.json();
  assert(rows.sessions.some(row=>row.session_id===id),'The actual fixture was missing from the saved list');

  const tab = page.getByRole('tab',{name:/已保存战局/});
  const refresh = page.getByRole('button',{name:/^(刷新存档列表|重试读取存档)$/});
  const row = page.locator('[data-session-id="'+id+'"]');
  const partial = page.getByTestId('saved-list-incomplete');
  let polls=0, firstObserved=0, lastProgress=0, released=false;
  let progressSent;
  const progressed = new Promise(resolve=>{progressSent=resolve;});
  await page.route(listing,async route=>{
    if(route.request().method()!=='GET' || released) return route.continue();
    polls++;
    if(!firstObserved) firstObserved=Date.now();
    const remaining = polls===1 ? 3 : Date.now()-firstObserved<5500 ? 2 : 1;
    await route.fulfill({status:200,json:{...rows,remaining_restore_count:remaining},
      headers:{'access-control-allow-origin':origin}});
    if(remaining===1 && !lastProgress){ lastProgress=Date.now(); progressSent(); }
  });
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  await tab.click();
  await row.waitFor();
  await page.getByText('正在核验其余 2 份存档，可打开已列出的档案。',{exact:true}).waitFor();
  await progressed;
  const continuing = page.getByText('正在核验其余 1 份存档，可打开已列出的档案。',{exact:true});
  await continuing.waitFor();
  await partial.waitFor({timeout:12000});
  const idleMs=Date.now()-lastProgress, stoppedAt=polls;
  assert(idleMs>=7500 && idleMs<11000 && (await partial.textContent()).includes('其余 1 份') &&
    await row.isVisible() && await refresh.getAttribute('aria-disabled')==='false',
    'The idle window did not reset on progress, or verified items were lost');
  await page.screenshot({path:path.join(evidence,browserName+'-saved-list-incomplete.png')});
  await page.waitForTimeout(800); // More than two polling intervals.
  assert(polls===stoppedAt && !await page.getByText(/暂无已保存战局/).isVisible(),
    'Polling continued after exhaustion or the partial list looked empty');

  released=true;
  const ready = page.waitForResponse(r=>r.ok() && r.url()===listing && r.request().method()==='GET');
  await refresh.focus();
  await page.keyboard.press('Enter');
  await ready;
  await continuing.waitFor({state:'hidden'});
  await partial.waitFor({state:'hidden'});
  assert(await refresh.getAttribute('aria-disabled')==='false' && await row.isVisible(),'Retry did not restore the complete real list');
  await row.getByRole('button',{name:/打开战局/}).press('Enter');
  await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
  assert(original===digest() && originalWrites===writes.length && !errors.length,
    'The retry altered the checkpoint or caused an uncaught page error: '+JSON.stringify(errors));
  return {idleMs,partialPolls:stoppedAt,stoppedPolling:true,readyToRetry:true,recoveredFromLiveApi:true,
    openedSavedEntry:1,extraWrites:0,pageErrors:errors};
}
