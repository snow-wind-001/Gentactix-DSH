// Real documentary probe on 18748. Failure/reconnect fixture on 18749.
async page => {
  const requested = await page.evaluate(() => Object.fromEntries(new URLSearchParams(location.search)));
  const live = requested.backend === 'http://127.0.0.1:18748';
  if (!live && requested.backend !== 'http://127.0.0.1:18749') throw Error('Use the isolated documentary API');
  const api = requested.backend;
  const base = 'http://127.0.0.1:15174/?backend=' + api;
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const read = async path => {
    const response = await page.request.get(api + path);
    if (!response.ok()) throw Error('Documentary API returned HTTP ' + response.status());
    return response.json();
  };
  const context = await read('/api/health');
  const event = entry => page.locator('.workspace-clock').getByText('史料事件 ' + entry, {exact:true});
  const advance = page.getByRole('button', {name:'推进下一史料事件',exact:true});
  const historyPanel = page.getByTestId('history-replay');
  const commentary = page.getByTestId('archive-commentary');
  const historyTab = page.getByTestId('analysis-tab-history');
  const capture = (path, method) => page.waitForResponse(r => r.url() === api+path && r.request().method() === method,{timeout:70000});
  if (live && requested.cold === '1') {
    if (!requested.session || context.harness_started || context.runtime?.enabled !== false)
      throw Error('Restart the test API with the same checkpoint but the model disconnected');
    await page.setViewportSize({width:390,height:844});
    await page.goto(base);
    await page.evaluate(sid => localStorage.setItem('gentactix-session',sid),requested.session);
    await page.reload();
    await event(3).waitFor();
    await historyTab.click();
    await commentary.getByRole('heading',{name:'DSH 讲解 · 模型生成'}).waitFor();
    const data = await read('/api/sessions/' + requested.session);
    const health = await read('/api/health');
    if (data.history_commentary?.cursor !== 2 || health.harness_started || pageErrors.length ||
        !await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      throw Error('Saved commentary needed a runtime or exceeded the narrow reader');
    return {coldProcess:true,modelDisabled:true,entry:3,commentaryStillVisible:true,width:390,pageErrors};
  }
  if (context.harness_started || context.runtime?.enabled !== live) throw Error('Use a fresh isolated documentary runtime');
  if (live) {
    if (!requested.session || context.model !== 'qwen3.8-flash-next-iq3_s')
      throw Error('Seed the saved documentary cursor and the verified local model profile first');
    const path = '/api/sessions/' + requested.session;
    const initial = await read(path);
    const digest = initial.war_state.history_replay.dataset_hash;
    if (initial.settings.history_source_only || initial.turn_count !== 1)
      throw Error('Expected a saved documentary session just before the public broadcast entry');
    const frozen = await read(path + '/history-events/2?dataset_hash=' + digest);
    if (!frozen.replay.event.event.includes('终战诏书')) throw Error('Wrong archived event for the live probe');
    await page.goto(base);
    await page.evaluate(sid => localStorage.setItem('gentactix-session',sid),requested.session);
    await page.reload();
    await event(2).waitFor();
    const [advanced] = await Promise.all([capture(path+'/next','POST'),advance.click()]);
    if (!advanced.ok()) throw Error('Live documentary commentary failed: HTTP ' + advanced.status());
    const saved = await advanced.json();
    const generated = saved.history_commentary;
    if (!generated || generated.cursor !== 2 || generated.dataset_hash !== digest ||
        !/(诏书|广播|波茨坦)/.test(generated.explanation) ||
        saved.war_state.history_replay.event.event !== frozen.replay.event.event ||
        saved.engine_meta?.finish_reason !== 'completed')
      throw Error('Commentary did not complete against the pinned public document');
    await event(3).waitFor();
    await historyTab.click();
    await commentary.getByRole('heading',{name:'DSH 讲解 · 模型生成'}).waitFor();
    await historyPanel.getByText('查找史料条目',{exact:true}).click();
    await historyPanel.getByRole('button',{name:'查看第 4 条史料',exact:true}).click();
    await historyPanel.getByTestId('archival-preview-heading').filter({hasText:'第 4 条'}).waitFor();
    if (await commentary.count()) throw Error('Commentary from the saved entry appeared in a preview of another document');
    await historyPanel.getByRole('button',{name:'返回已保存位置'}).click();
    await commentary.waitFor();
    await page.getByTestId('analysis-tab-reports').click();
    const source = page.getByTestId('archive-current-source-report');
    await source.getByText(/终战诏书/).first().waitFor();
    await commentary.waitFor();
    if ((await source.innerText()).includes(generated.explanation))
      throw Error('The original report displayed generated text inside its source block');
    await page.reload();
    await event(3).waitFor();
    await historyTab.click();
    await commentary.waitFor();
    const after = await read(path);
    const health = await read('/api/health');
    if (!health.runtime?.connected || after.history_commentary.explanation !== generated.explanation || pageErrors.length)
      throw Error('Runtime proof, persistence, or browser state changed');
    return {actualDshRun:true,entry:3,model:health.model,pinnedSourceUnchanged:true,
      labeledSeparately:true,absentInOtherPreview:true,restoredAfterReload:true,pageErrors};
  }

  await page.goto(base);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload();
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
  const version = page.locator('#replay-source-version');
  await version.locator('option[value="1.4.0"]').waitFor({state:'attached'});
  await version.selectOption('1.4.0');
  await page.getByTestId('execution-backend').selectOption('narrative');
  const [created] = await Promise.all([capture('/api/sessions/documentary-launch','POST'),page.getByTestId('launch-start').click()]);
  if (!created.ok()) throw Error('Could not create the isolated documentary fixture');
  const path = '/api/sessions/' + (await created.json()).session_id;
  await event(1).waitFor();
  const previous = await read(path);
  await advance.click();
  try {
    await page.waitForFunction(async url => (await (await fetch(url)).json()).active,
      api + path + '/progress');
    await page.reload();
    await page.getByTestId('operation-status').waitFor();
  } finally {
    const released = await page.request.post(api+'/__qa/release-interrupted-commentary');
    if (!released.ok()) throw Error('Did not reach the controlled interrupted output');
  }
  await page.getByRole('alert').filter({hasText:'finish_reason=max-tokens'}).first().waitFor();
  await event(1).waitFor();
  const status = await read(path + '/progress');
  const after = await read(path);
  if (status.last_operation?.outcome !== 'failed' || status.failed_operation?.phase !== 'history_commentary' ||
      after.turn_count !== 0 || after.history_commentary.explanation !== previous.history_commentary.explanation ||
      JSON.stringify(after.history).includes('不得保存的半句夹具'))
    throw Error('The interrupted explanation altered the saved frame or lost its failure receipt');
  const [retried] = await Promise.all([capture(path+'/next','POST'),advance.click()]);
  await event(2).waitFor();
  if (!retried.ok() || (await read(path)).history_commentary?.cursor !== 1 ||
      (await read('/api/health')).harness_started || pageErrors.length)
    throw Error('Retry skipped the document, launched a model, or caused a browser error');
  return {interruptedOutputRejected:true,recoveredFailureAfterReload:true,originalEntryPreserved:1,
    explicitRetryReachedEntry:2,partialTextNeverSaved:true,pageErrors};
}
