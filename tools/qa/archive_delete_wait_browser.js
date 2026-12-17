// Fixed-source delete acknowledgement QA. The baseline mode measures a held real response.
async page => {
  const api = 'http://127.0.0.1:18796', origin = 'http://127.0.0.1:15174';
  const url = origin + '/?backend=' + api, baseline = page.url()===url+'&baseline=1';
  const narrow = page.url()===url+'&width=390';
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  assert(baseline || narrow || page.url()===url,'Open the isolated deletion QA URL');
  if (narrow) await page.setViewportSize({width:390,height:844});
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Use an isolated fixed-reader API');
  const seed = async version => {
    const created = await page.request.post(api+'/api/sessions',{data:{
      scenario:'课堂史料删除测试',battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',product_mode:'analysis',
      simulation_mode:'replay',historical_source_version:version,history_source_only:true,
    }});
    assert(created.ok(),'Cannot create archive');
    const {session_id:id} = await created.json();
    const path = api+'/api/sessions/'+id;
    assert((await page.request.post(path+'/init')).ok(),'Cannot initialize archive');
    return {id,path};
  };
  const first = await seed('1.2.0'), second = await seed('1.2.4'), third = await seed('1.2.0');
  const dialog = page.getByRole('dialog',{name:'删除已保存战局'});
  const confirm = dialog.getByRole('button',{name:'确认删除',exact:true});
  const stop = dialog.getByRole('button',{name:'停止等待',exact:true});
  const check = dialog.getByRole('button',{name:'核对删除结果',exact:true});
  const alert = dialog.getByRole('alert'), workbench = page.getByTestId('map-workbench');
  const recent = page.getByRole('tab',{name:/已保存战局/});
  const row = item => page.locator('[data-session-id="'+item.id+'"]');
  const pointer = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const writes = [], errors = [];
  page.on('request', request => {
    if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request);
  });
  page.on('pageerror', error => errors.push(error.message));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const ms = Date.now;
  const hold = async (item, send) => {
    let ready, release, finished;
    const started = new Promise(resolve => {ready=resolve;});
    const latch = new Promise(resolve => {release=resolve;});
    const done = new Promise(resolve => {finished=resolve;});
    await page.route(address => String(address).startsWith(item.path+'?'), async route => {
      try {
        if (route.request().method()!=='DELETE') return route.continue();
        const response = send ? await route.fetch() : null;
        ready(response?.status() ?? 0);
        await latch;
        if (response) await route.fulfill({response});
        else await route.abort();
      } catch {ready(-1);} finally {finished();}
    },{times:1});
    await row(item).getByRole('button',{name:'删除战局 '+item.id,exact:true}).click();
    await confirm.click();
    return {started,release,done};
  };
  const checkPath = item => item.path+'/progress?check=deletion';
  const checked = item => page.waitForResponse(r => r.url()===checkPath(item) && r.request().method()==='GET');
  await page.reload({waitUntil:'domcontentloaded'});
  await recent.click();
  await row(second).getByRole('button',{name:/打开战局/}).click();
  await workbench.waitFor();
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  await recent.click();
  const committed = await hold(first,true);
  try {
    assert(await committed.started===200,'Initial deletion did not commit');
    if (baseline) {
      const start = ms();
      await page.evaluate(() => new Promise(resolve => setTimeout(resolve,13100)));
      return {heldMs:ms()-start, dialogStillBusy:await dialog.getByRole('button',{name:'正在删除…'}).isDisabled(),
        hadStopButton:await stop.isVisible(), hadReconciliation:await check.isVisible()};
    }
    await page.waitForFunction(() => document.activeElement === document.querySelector('[data-delete-stop]'));
    await page.keyboard.press('Enter');
    await alert.filter({hasText:'未收到删除结果'}).waitFor();
    assert(await confirm.isDisabled() && await row(first).count()===1 && await pointer()===second.id,
      'Unconfirmed delete reported success or affected the other choice');
    await dialog.getByRole('button',{name:'关闭',exact:true}).click();
    await row(first).getByRole('button',{name:'删除战局 '+first.id,exact:true}).click();
    assert(await confirm.isDisabled() && await check.isEnabled(),'Reopening the dialog bypassed the read-only check');
    const [reply] = await Promise.all([checked(first),check.click()]);
    assert(reply.status()===404 && (await reply.json()).detail.code==='saved_session_missing',
      'Read-only confirmation did not see the deletion');
    await dialog.waitFor({state:'hidden'});
    await row(first).waitFor({state:'detached'});
  } finally {committed.release(); await committed.done;}
  assert(writes.length===1 && await pointer()===second.id,'Reconciliation resubmitted a deletion or cleared the other selection');

  const start = ms();
  const timed = await hold(second,false);
  let elapsed;
  try {
    assert(await timed.started===0,'Fixture sent a request it was meant to hold');
    await alert.filter({hasText:'未收到删除结果'}).waitFor({timeout:17500});
    elapsed = ms()-start;
  } finally {timed.release(); await timed.done;}
  assert(await confirm.isDisabled() && await check.isEnabled(),'Timed-out confirmation did not release the dialog');
  const [exists] = await Promise.all([checked(second),check.click()]);
  assert(exists.ok(),'Original archive was not readable for reconciliation');
  await dialog.getByText(/原存档目前仍在/).waitFor();
  assert(await confirm.isEnabled() && writes.length===2 && await pointer()===second.id,
    'Read-only check changed the archive or automatically retried the deletion');
  await dialog.getByRole('button',{name:'取消',exact:true}).click();

  const fallback = await hold(third,true);
  try {
    assert(await fallback.started===200,'Could not commit the last test deletion');
    await stop.click();
    await alert.filter({hasText:'未收到删除结果'}).waitFor();
    await page.route(checkPath(third),route => route.fulfill({status:404,json:{detail:'QA proxy did not route this request'},
      headers:{'access-control-allow-origin':origin}}),{times:1});
    await check.click();
    await alert.filter({hasText:'暂时无法核对删除结果'}).waitFor();
    assert(await confirm.isDisabled() && await row(third).count()===1,'Untyped proxy 404 erased the saved row');
    let checkStarted, releaseStatus;
    const observedStatus = new Promise(resolve => {checkStarted=resolve;});
    const statusLatch = new Promise(resolve => {releaseStatus=resolve;});
    await page.route(checkPath(third),async route => {
      checkStarted();
      await statusLatch;
      await route.abort().catch(() => {});
    },{times:1});
    const checkStart = ms();
    await check.click();
    try {
      await observedStatus;
      const fits = await dialog.locator('.window-footer').evaluate(footer => footer.scrollWidth <= footer.clientWidth);
      assert(fits && await stop.isEnabled(),'Checking overflowed or blocked stopping');
      await alert.filter({hasText:'暂时无法核对删除结果'}).waitFor({timeout:12000});
      assert(ms()-checkStart>=7800 && await check.isEnabled(),'Status wait did not expire safely');
    } finally {releaseStatus();}
    await check.click();
    await dialog.waitFor({state:'hidden'});
    await row(third).waitFor({state:'detached'});
  } finally {fallback.release(); await fallback.done;}

  const old = await seed('1.2.0'), replacement = await seed('1.2.4');
  const exported = await (await page.request.get(replacement.path+'/export')).json();
  exported.session.id = old.id;
  await page.reload({waitUntil:'domcontentloaded'});
  await workbench.waitFor();
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  await recent.click();
  const replaced = await hold(old,true);
  try {
    assert(await replaced.started===200,'The original archive was not removed');
    const restored = await page.request.post(api+'/api/sessions/import',{data:{export:exported}});
    assert(restored.ok(),'Could not register the replacement');
    await stop.click();
    await alert.filter({hasText:'未收到删除结果'}).waitFor();
    const [status] = await Promise.all([checked(old),check.click()]);
    assert(status.ok() && (await status.json()).archive_identity.instance===(await restored.json()).archive_identity.instance,
      'The check did not identify the newly registered instance');
    await alert.filter({hasText:'此存档已替换'}).waitFor();
    assert(await confirm.isDisabled(),'A new archive unlocked the old delete request');
    await dialog.getByRole('button',{name:'取消',exact:true}).click();
    await row(old).getByText(/档案 1\.2\.4/).waitFor();
    assert((await page.request.get(old.path)).ok(),'Replacement was erased');
  } finally {replaced.release(); await replaced.done;}
  assert(writes.length===4 && !errors.length && await pointer()===second.id &&
    (await page.request.get(second.path)).ok(),'Unexpected writes, lost selection, or browser errors');
  return {stoppedWaitReconciled:true,deadlineMs:elapsed,readOnlyRetry:true,untyped404Preserved:true,
    timeoutDidNotDelete:true,checkTimeoutReleased:true,replacementPreserved:true,
    viewport:narrow?390:await page.evaluate(()=>innerWidth),writes:writes.length,uncaughtErrors:errors.length};
}
