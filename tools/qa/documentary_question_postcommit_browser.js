async (page, a) => {
  const endpoint = a.api + '/api/sessions/' + a.sid;
  const input = page.getByRole('textbox', {name:'史料问题'});
  const send = page.getByRole('button', {name:'发送', exact:true});
  const errors = [];
  const sent = [];
  const listen = req => {
    if (req.url() === endpoint + '/chat' && req.method() === 'POST') sent.push(req.postDataJSON());
  };
  const onError = error => errors.push(error.name);
  page.on('request', listen);
  page.on('pageerror', onError);
  try {
    if (a.phase === 'first') {
      await page.setViewportSize({width:390,height:844});
      await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
      await page.goto(a.front + '/?backend=' + a.api);
      await page.evaluate(id => localStorage.setItem('gentactix-session', id), a.sid);
      await page.reload();
      await page.locator('.workspace-clock').getByText('史料事件 3',{exact:true}).waitFor();
      await page.getByTestId('analysis-tab-chat').click();
      await input.fill(a.question);
      const broken = page.waitForEvent('requestfailed', {predicate:r=>r.url()===endpoint+'/chat' && r.method()==='POST',timeout:85000});
      await send.click();
      await broken;
      const node = await input.elementHandle();
      await page.waitForFunction(({node,question})=>node.value===question, {node,question:a.question},{timeout:12000});
      if (sent.length!==1 || errors.length) throw new Error('Browser must send the question exactly once before reconnection');
      const status = page.getByTestId('operation-progress');
      const outcome = await status.getAttribute('data-state');
      if (outcome!==a.expectedState) throw new Error('Unexpected display state: '+outcome);
      const honestCopy = page.getByText('未收到问答回执，保存结果尚未确认。重连后可重新打开档案查看，或用原问题重试。',{exact:true});
      const uncertaintyVisible=await honestCopy.first().isVisible();
      if (uncertaintyVisible === (a.expectedState==='failed')) throw new Error('Wrong copy for unresolved save state');
      if (a.screenshot) await page.screenshot({path:a.screenshot});
      await page.setViewportSize({width:1440,height:920});
      const label = a.expectedState==='failed' ? '未完成' : '结果未确认';
      const topBadge = page.getByTestId('operation-status');
      const wideLabel = await topBadge.isVisible() && (await topBadge.innerText()).includes(label);
      if (!wideLabel) throw new Error('Desktop viewport did not distinguish the receipt state');
      await page.setViewportSize({width:390,height:844});
      const body=sent[0];
      return {requestId:body.question_request_id, originalBinding:body.expected_archive_instance===a.instance && body.expected_dataset_hash===a.dataset && body.expected_turn===2,
        draftRestored:await input.inputValue()===a.question, posts:sent.length, outcome,uncertaintyVisible,wideLabel,pageErrors:errors};
    }
    await send.click();
    await page.locator('.chat-log .msg.assistant').waitFor({timeout:12000});
    if (sent.length!==1 || sent[0].question_request_id!==a.requestId) throw new Error('Manual retry did not reuse the same question receipt');
    const beforeReload = await page.locator('.chat-log .msg.assistant').count();
    await page.reload();
    await page.locator('.workspace-clock').getByText('史料事件 3',{exact:true}).waitFor();
    await page.getByTestId('analysis-tab-chat').click();
    await page.locator('.chat-log .msg.assistant').waitFor({timeout:12000});
    const afterReload = await page.locator('.chat-log .msg.assistant').count();
    const explicitRetryPosts=sent.length;
    if (a.testDefiniteFailure) {
      const testQuestion = '请核对《终战诏书》的登记日期。';
      await page.route(endpoint + '/chat', route => route.fulfill({status:502,
        json:{detail:'璇玑问答失败：无法保存史料结果，原存档未改动。请恢复存储后重试。'}}), {times:1});
      await input.fill(testQuestion);
      await send.click();
      await page.getByRole('alert').filter({hasText:'无法保存史料结果，原存档未改动'}).waitFor();
      if (await page.getByTestId('operation-progress').getAttribute('data-state')!=='failed')
        throw new Error('A confirmed save failure must remain a failure');
      if (await input.inputValue()!==testQuestion || await page.locator('.chat-log .msg.assistant').count()!==1)
        throw new Error('A confirmed save failure must leave only the previous assistant answer');
    }
    return {beforeReload, afterReload, sameRequestId:sent[0].question_request_id===a.requestId,
      explicitRetryPosts, definiteFailureAsserted:!!a.testDefiniteFailure, pageErrors:errors};
  } finally {
    page.off('request', listen);
    page.off('pageerror', onError);
  }
}
