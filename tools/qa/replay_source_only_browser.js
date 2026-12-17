// Run with both model and native replay calls guarded against execution.
async (page, base) => {
  await page.goto(base + '/preview/?backend=' + base);
  const scenario = page.getByRole('textbox', {name: '搜索战役'});
  await scenario.fill('第二次长沙');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button', {name: /继续配置/}).click();
  const executor = page.getByTestId('execution-backend');
  if (await executor.locator('option[value="source"]').count()) {
    throw new Error('开放推演出现了纯史料选项');
  }
  await page.locator('#draft-mode').selectOption('analysis');
  await executor.selectOption('source');
  const creation = page.waitForResponse(r => r.url() === base + '/api/sessions/fixed-launch' && r.request().method() === 'POST');
  await page.getByTestId('launch-start').click();
  const result = await creation;
  if (!result.ok()) throw new Error(await result.text());
  const initial = await result.json();
  const evidence = initial.war_state.history_replay;
  if (!initial.settings.history_source_only || initial.afsim || evidence.total < 2) {
    throw new Error('纯史料初态缺少固定来源或标为已执行引擎');
  }
  for (const tab of ['review', 'chat', 'plotting']) {
    if (await page.getByTestId('analysis-tab-' + tab).count()) throw new Error('显示了模型操作入口 ' + tab);
  }
  for (let turn = 1; turn < evidence.total; turn++) {
    const advance = page.getByRole('button', {name: '推进下一史料事件', exact: true});
    const [frameResponse] = await Promise.all([
      page.waitForResponse(r => r.url().endsWith('/next') && r.request().method() === 'POST'),
      advance.click(),
    ]);
    if (!frameResponse.ok()) throw new Error(await frameResponse.text());
    const frame = await frameResponse.json();
    if (frame.turn_count !== turn || frame.war_state.history_replay.dataset_hash !== evidence.dataset_hash ||
        (frame.history[0] || '').includes('DSH节点分析') || frame.war_state.engagements.length) {
      throw new Error('来源帧、讲解或交战记录不符合纯史料模式');
    }
    await page.reload();
    const progress = page.getByTestId('history-replay');
    await page.getByTestId('analysis-tab-history').click();
    if (!(await progress.innerText()).includes('史料重现 · ' + (turn + 1) + ' / ' + evidence.total)) {
      throw new Error('保存后重新载入未恢复同一帧');
    }
  }
  if (!(await page.getByRole('button', {name: '推进下一史料事件', exact: true}).isDisabled())) {
    throw new Error('最后一帧仍可推进');
  }
  return {frames: evidence.total, sourceVersion: initial.war_state.historical_initial.version, browserReloads: evidence.total - 1};
}
