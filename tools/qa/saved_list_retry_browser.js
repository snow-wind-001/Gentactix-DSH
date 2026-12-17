import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';

// Exercise the actual saved list, keeping the local checkpoint untouched.
export async function verifySavedListRetry(page,{id,api,origin,evidence,browserName,writes,errors}) {
  const assert = (ok,message) => { if (!ok) throw Error(message); };
  const list = api+'/api/sessions';
  const checkpoint = path.join(evidence,'sessions',id+'.json');
  const digest = () => createHash('sha256').update(readFileSync(checkpoint)).digest('hex');
  const original = digest(), initialWrites = writes.length;
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  await page.getByRole('tab',{name:/已保存战局/}).click();
  const row = page.locator('[data-session-id="'+id+'"]');
  const refresh = page.getByRole('button',{name:/^(刷新存档列表|重试读取存档)$/});
  const unavailable = page.getByRole('alert').filter({hasText:'暂时无法刷新存档列表。'});
  const loading = page.getByRole('status').filter({hasText:'正在读取存档列表…'});
  const focused = () => refresh.evaluate(button=>document.activeElement===button);
  await row.waitFor();
  await loading.waitFor({state:'hidden'});

  let releaseFault, releaseTimeout, finishTimeout;
  const faultGate = new Promise(resolve=>{releaseFault=resolve;});
  const timeoutGate = new Promise(resolve=>{releaseTimeout=resolve;});
  const oldSettled = new Promise(resolve=>{finishTimeout=resolve;});
  let gets=0;
  await page.route(list,async route=>{
    if(route.request().method()!=='GET') return route.continue();
    switch(++gets){
      case 1:
        await faultGate;
        return route.fulfill({status:503,json:{detail:'Isolated list unavailable'},headers:{'access-control-allow-origin':origin}});
      case 2:
        await timeoutGate;
        try {
          await route.fulfill({status:200,json:{sessions:[]},headers:{'access-control-allow-origin':origin}});
        } catch { /* The real client times out before this superseded result is released. */ }
        finally { finishTimeout(); }
        return;
      default: return route.continue();
    }
  });

  await refresh.focus();
  await page.keyboard.press('Enter');
  let firstPendingFocus, firstFailureFocus, timeoutFocus, successFocus, timeoutMs;
  try {
    await loading.waitFor();
    firstPendingFocus=await focused();
    assert(await refresh.getAttribute('aria-disabled')==='true','The refresh control did not expose its pending state');
    // A second key press while the same request is pending must not restart it.
    await page.keyboard.press('Enter');
    releaseFault();
    await unavailable.waitFor();
    firstFailureFocus=await focused();
    assert(gets===1 && await row.isVisible(),'List failure duplicated the request or discarded the known archive');
    assert(firstPendingFocus && firstFailureFocus,'The focused refresh control lost focus during a failed request');

    const started = Date.now();
    await page.keyboard.press('Enter');
    await loading.waitFor();
    await unavailable.waitFor({timeout:12000});
    timeoutMs = Date.now()-started;
    timeoutFocus=await focused();
    assert(gets===2 && timeoutMs>=7500 && await row.isVisible(),'The lost list response did not time out without clearing known rows');
    assert(timeoutFocus,'An unanswered request discarded keyboard focus');

    const renewed=page.waitForResponse(r=>r.ok() && r.url()===list && r.request().method()==='GET');
    await page.keyboard.press('Enter');
    await renewed;
    await loading.waitFor({state:'hidden'});
    await unavailable.waitFor({state:'hidden'});
    successFocus=await focused();
    releaseTimeout();
    await oldSettled;
    assert(gets===3 && await row.isVisible(),'A late list response replaced the recovered list');
    assert(successFocus && await refresh.getAttribute('aria-disabled')==='false',
      'Successful retry lost keyboard focus or left the control unavailable');
    await page.screenshot({path:path.join(evidence,browserName+'-saved-list-recovered.png')});
  } finally {
    releaseFault();
    releaseTimeout();
  }
  await row.getByRole('button',{name:/打开战局/}).press('Enter');
  await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
  assert(digest()===original && initialWrites===writes.length && !errors.length,
    'Recovery changed the saved archive or caused a page exception: '+JSON.stringify(errors));
  return {firstPendingFocus,firstFailureFocus,timeoutFocus,successFocus,timeoutMs,refreshRequests:gets,
    openedSavedEntry:1,extraWrites:0,pageErrors:errors};
}
