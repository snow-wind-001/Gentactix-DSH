// Requires archive_cancel_fixture on 18734 and a current Vue preview on 15174.
async page => {
  const server = 'http://127.0.0.1:18734';
  const errors = [];
  page.on('pageerror', error => errors.push(error.name));
  await page.goto('http://127.0.0.1:15174/?backend=' + server);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload();
  await page.getByRole('textbox', {name:'搜索战役'}).fill('第二次长沙');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button', {name:'阅读固定史料',exact:true}).click();
  const edition = page.locator('#replay-source-version');
  await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
  await edition.selectOption('1.2.4');
  const [created] = await Promise.all([
    page.waitForResponse(response => response.url() === server + '/api/sessions/fixed-launch' && response.request().method() === 'POST'),
    page.getByTestId('launch-start').click(),
  ]);
  if (!created.ok()) throw Error('Cannot create the fixed archive');
  const {session_id: id} = await created.json();
  const api = server + '/api/sessions/' + id;
  const control = server + '/__qa/archive-hold/' + id;
  const advance = page.getByRole('button', {name:'推进下一史料事件'});
  const cancel = page.locator('.workspace-quick-actions button').filter({hasText:/^取消(中)?$/});
  const cursor = async () => (await (await page.request.get(api)).json()).turn_count;
  await page.locator('.workspace-clock').filter({hasText:/史料事件 1/}).waitFor();
  if (!(await page.request.post(control)).ok()) throw Error('Cannot hold first checkpoint');
  try {
    let releaseNext, capturedNext;
    const blocked = new Promise(resolve => { capturedNext = resolve; });
    const nextGate = new Promise(resolve => { releaseNext = resolve; });
    await page.route(api + '/next', async route => {
      capturedNext();
      await nextGate;
      await route.continue();
    }, {times:1});
    await advance.click();
    await blocked;
    await cancel.waitFor({state:'visible'});
    if (!(await cancel.isDisabled())) throw Error('Cancel was enabled without a live operation');
    releaseNext();
    await page.waitForFunction(() => [...document.querySelectorAll('.workspace-quick-actions button')]
      .some(button => button.textContent.trim() === '取消' && !button.disabled));
    const first = (await (await page.request.get(api + '/progress')).json()).operation_id;
    await page.reload();
    await page.waitForFunction(() => [...document.querySelectorAll('.workspace-quick-actions button')]
      .some(button => button.textContent.trim() === '取消' && !button.disabled));
    let releaseReply, capturedCancel;
    const pendingCancel = new Promise(resolve => { capturedCancel = resolve; });
    const replyGate = new Promise(resolve => { releaseReply = resolve; });
    await page.route(api + '/cancel', async route => {
      const response = await route.fetch();
      capturedCancel({status:response.status(), body:await response.json(), payload:route.request().postDataJSON()});
      await replyGate;
      // Simulate a late transport failure from the original cancellation.
      await route.abort();
    }, {times:1});
    try {
      await cancel.click();
      const accepted = await pendingCancel;
      if (accepted.status !== 200 || !accepted.body.accepted || first !== accepted.payload.operation_id)
        throw Error('Recovered cancel did not target the original operation');
      if (!(await cancel.isDisabled())) throw Error('Duplicate cancel remained enabled');
      await page.request.delete(control);
      await page.getByText('史料重现未提交：已取消史料重现，原帧保留', {exact:false}).first().waitFor();
      if (await cursor() !== 0) throw Error('Cancelled operation moved the archive cursor');
      if (!(await page.request.post(control)).ok()) throw Error('Cannot hold retry checkpoint');
      await advance.click();
      await page.waitForFunction(() => [...document.querySelectorAll('.workspace-quick-actions button')]
        .some(button => button.textContent.trim() === '取消' && !button.disabled));
      const stale = await page.request.post(api + '/cancel', {data:{operation_id:first}});
      if (!stale.ok() || (await stale.json()).accepted) throw Error('Stale operation cancelled the retry');
      const failedReply = page.waitForEvent('requestfailed', request => request.url() === api + '/cancel');
      releaseReply();
      await failedReply;
      await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 0)));
      if (await page.getByRole('alert').filter({hasText:'Failed to fetch'}).count())
        throw Error('The previous cancel response changed the retry UI');
      await page.request.delete(control);
      await page.locator('.workspace-clock').filter({hasText:/史料事件 2/}).waitFor();
      const final = await cursor();
      await page.reload();
      await page.locator('.workspace-clock').filter({hasText:/史料事件 2/}).waitFor();
      if (final !== 1 || await cursor() !== 1 || errors.length) throw Error('Retry or reload did not preserve the new cursor');
      return {cancelDisabledUntilActive:true,reloadRecoversActive:true,scopedCancel:true,duplicateDisabled:true,
        cancelledCursor:0,staleCancelIgnored:true,lateTransportErrorIgnored:true,
        retryCursor:final,reloadCursor:await cursor(),pageErrors:errors};
    } finally {
      releaseReply();
    }
  } finally {
    await page.request.delete(control);
  }
}
