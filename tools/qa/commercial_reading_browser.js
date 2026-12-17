// Run via playwright-cli run-code on the isolated source UI and API described in tools/qa/README.md.
async page => {
  const current = await page.evaluate(() => ({href: location.href, origin: location.origin,
    hostname: location.hostname, backend: new URLSearchParams(location.search).get('backend')}));
  const backend = current.backend;
  if (current.hostname !== '127.0.0.1' ||
      !['http://127.0.0.1:18700', 'http://127.0.0.1:18734', 'http://127.0.0.1:18736', 'http://127.0.0.1:18750'].includes(backend)) {
    throw new Error('Open the frontend with the documented isolated QA backend first.');
  }
  const results = [];
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const passed = (check, evidence) => results.push({check, evidence});
  const body = page.locator('body');
  const selectedTab = page.locator('.creation-modes [aria-selected=true]');
  const catalog = page.getByRole('tab', {name: /战役资料库/});
  const list = page.locator('.battle-option');
  const status = page.getByTestId('launch-runtime-status');
  const advance = page.getByRole('button', {name:'推进下一史料事件', exact:true});
  const workspace = page.getByTestId('map-workbench');
  const apiResponse = (path, method) => page.waitForResponse(r =>
    r.url().split('?')[0] === backend + path && r.request().method() === method);
  const readSessionId = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const fake = (route, code, detail) => route.fulfill({status:code, json:{detail},
    headers:{'access-control-allow-origin':current.origin}});
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(String(error)));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());

  await page.setViewportSize({width:1440,height:900});
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.goto(current.href);
  await list.first().waitFor();
  const catalogData = await (await page.request.get(backend + '/api/battles')).json();
  assert(await list.count() === catalogData.battles.length, 'Browser and API catalog counts diverge');
  await page.getByRole('button', {name:'抗美援朝', exact:true}).click();
  assert(await list.count() === catalogData.battles.filter(b => b.name.startsWith('抗美援朝-')).length, 'Category filter count');
  const search = page.getByRole('textbox', {name:'搜索战役'});
  await search.fill('没有匹配的资料名-验收');
  assert(await list.count() === 0 && await page.getByText(/没有匹配的战役/).isVisible(), 'Missing search result is not explained');
  await page.getByRole('button', {name:'全部战役', exact:true}).click();
  await search.fill('第二次长沙');
  assert(await list.count() === 1, 'Catalog search must yield exactly one matching case');
  await status.filter({hasText:/^DSH ·/}).waitFor();
  passed('catalog', {count:catalogData.battles.length, category:'抗美援朝', empty:true, search:true});

  await list.first().click();
  await page.getByRole('button', {name:/继续配置/}).click();
  const executor = page.getByTestId('execution-backend');
  const product = page.getByLabel('使用类型');
  const launchHealth = await (await page.request.get(backend + '/api/health')).json();
  const afsimEnabled = launchHealth.afsim?.available && launchHealth.afsim?.verified === true && launchHealth.runtime?.enabled !== false;
  assert(await executor.locator('option[value="afsim"]').isEnabled() === !!afsimEnabled, 'AFSIM selector disagrees with local verification');
  assert(await executor.locator('option[value="source"]').count() === 0, 'Open workflow exposes the source-only executor');
  await product.selectOption('synthetic');
  assert(await executor.locator('option[value="source"]').count() === 0, 'Synthetic workflow exposes the source-only executor');
  await product.selectOption('analysis');
  assert(await executor.locator('option[value="source"]').count() === 1, 'Analysis workflow must allow source-only reading');
  await page.getByRole('button', {name:'返回选择',exact:true}).click();
  passed('product and executor gate', {modes:['historical','synthetic','analysis'], afsimEnabled:!!afsimEnabled});

  await catalog.focus();
  await catalog.press('ArrowRight');
  assert(await selectedTab.innerText() === '问答生成', 'ArrowRight must switch and focus the assistant tab');
  assert(await page.locator('#launch-tab-assistant:focus').count() === 1, 'Assistant tab lost keyboard focus');
  assert(await page.getByRole('tabpanel').count() === 1, 'Only active tab panel should be visible to assistive technology');
  const question = page.getByLabel('你的想定需求');
  await question.fill('请为课堂整理一份公开史料检索范围。');
  const planPath = '**/api/scenarios/plan';
  await page.route(planPath, route => fake(route, 503, '验收：想定服务暂不可用'));
  await page.getByRole('button', {name:'发送需求'}).click();
  await body.getByRole('alert').filter({hasText:'想定服务暂不可用'}).waitFor();
  assert((await question.inputValue()).includes('公开史料'), 'Failed planner request lost the question');
  await page.unroute(planPath);
  await selectedTab.press('End');
  assert((await selectedTab.innerText()).includes('已保存战局'), 'End must select last tab');
  await selectedTab.press('Home');
  assert((await selectedTab.innerText()).includes('战役资料库'), 'Home must select first tab');
  passed('launch keyboard and planner failure', {keys:['ArrowRight','End','Home'], draftPreserved:true});

  await page.getByRole('button', {name:'模型配置', exact:true}).click();
  const settings = page.getByRole('dialog', {name:'DSH · LLM配置'});
  await settings.locator('#llm-model').waitFor();
  assert((await settings.locator('#llm-key').inputValue()) === '', 'Configuration must not echo a key');
  const testPath = '**/api/llm/test';
  await page.route(testPath, route => fake(route, 503, '验收：模型连接暂不可用'));
  await settings.getByRole('button', {name:'测试当前连接'}).click();
  await settings.getByRole('alert').filter({hasText:'模型连接暂不可用'}).waitFor();
  assert(await settings.getByRole('button', {name:'测试当前连接'}).isEnabled(), 'Connection failure left retry disabled');
  await page.unroute(testPath);
  await settings.getByRole('button', {name:'完成', exact:true}).click();
  passed('model settings', {realConfigRead:true, keyMasked:true, connectionFailureInjected:true});

  const healthPath = '**/api/health';
  await page.route(healthPath, route => route.abort());
  await page.setViewportSize({width:390,height:844});
  await page.reload();
  await list.first().waitFor();
  await status.filter({hasText:'运行状态未知'}).waitFor();
  const healthRetry = page.getByRole('button', {name:'重新检查运行状态', exact:true});
  assert(await healthRetry.isVisible(), 'Narrow viewport hides health retry');
  await page.unroute(healthPath);
  const [health] = await Promise.all([apiResponse('/api/health','GET'), healthRetry.click()]);
  assert(health.ok(), 'Manual health retry failed');
  await status.filter({hasText:/^DSH ·/}).waitFor();
  assert(await workspace.count() === 0, 'Health retry should not change the current screen');
  await page.route(healthPath, route => route.abort());
  await page.reload();
  await status.filter({hasText:'运行状态未知'}).waitFor();
  await search.fill('第二次长沙');
  await list.first().click();
  await page.getByRole('button', {name:'阅读固定史料', exact:true}).click();
  const launch = page.getByTestId('launch-start');
  await page.waitForFunction(() => !document.querySelector('[data-testid=launch-start]')?.disabled);
  const edition = '1.2.4';
  await page.locator('#replay-source-version').selectOption(edition);
  const [creation] = await Promise.all([apiResponse('/api/sessions/fixed-launch','POST'), launch.click()]);
  assert(creation.ok() && (await creation.json()).settings.history_source_only === true &&
    creation.request().postDataJSON().source_version === edition, 'Creation must pin the selected fixed source');
  await advance.waitFor();
  const id = await readSessionId();
  assert(id, 'Session ID not saved by the browser');
  await page.unroute(healthPath);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Workspace overflows its narrow viewport');
  passed('offline runtime and narrow viewport', {viewport:390, healthRetry:true, fixedArchiveWithoutHealth:true, edition});

  await page.setViewportSize({width:1440,height:900});
  const historyTab = page.getByTestId('analysis-tab-history');
  await historyTab.click();
  await page.getByTestId('history-replay').waitFor();
  for (const tab of ['review','chat','plotting']) {
    assert(await page.getByTestId('analysis-tab-' + tab).count() === 0, 'Source-only mode exposes model tab ' + tab);
  }
  const [next] = await Promise.all([apiResponse('/api/sessions/' + id + '/next','POST'), advance.click()]);
  assert(next.ok(), 'Next source event failed');
  const frame = await next.json();
  assert(frame.turn_count === 1 && frame.war_state.historical_initial.version === edition, 'Advancing changed the pinned edition or skipped an event');
  await page.locator('.workspace-clock').filter({hasText:'史料事件 2'}).waitFor();
  await page.getByTestId('history-deployment-gap').filter({hasText:'固定史料 · 仅供查阅'}).waitFor();
  await page.getByTestId('top-layers').click();
  const layers = page.getByTestId('top-panel');
  await layers.waitFor();
  await page.getByTestId('top-layers').press('Escape');
  assert(!await layers.isVisible() && await page.getByTestId('top-layers').evaluate(el => el === document.activeElement), 'Escape did not close map layers or repair focus');
  passed('source playback and map', {frame:2, pinnedEdition:edition, noModelTabs:true, mapDrawerFocus:true});

  const sessionPath = backend + '/api/sessions/' + id;
  await page.route(sessionPath, route => fake(route, 503, '验收：暂时无法读取'));
  await page.reload();
  await page.getByText('暂时无法恢复上次会话。已保留存档标识，可重新连接后继续。').waitFor();
  assert(await readSessionId() === id, 'Temporary outage erased the last session ID');
  await page.unroute(sessionPath);
  await page.getByRole('button', {name:'重新连接', exact:true}).click();
  await page.locator('.workspace-clock').filter({hasText:'史料事件 2'}).waitFor();
  passed('reload and transient restore', {retainedId:true, restoredFrame:2});

  const controls = page.getByTestId('top-controls');
  await controls.click();
  const actions = page.getByRole('navigation', {name:'工作台菜单'});
  const [download] = await Promise.all([page.waitForEvent('download'), actions.getByRole('button', {name:'导出紧凑史料存档'}).click()]);
  const exported = await download.path();
  await actions.getByRole('button', {name:'导入战局'}).click();
  const importer = page.getByRole('dialog', {name:'导入已保存战局'});
  const file = importer.getByLabel('战局 JSON 文件');
  const confirm = importer.getByRole('button', {name:'确认导入并打开'});
  await file.evaluate(input => {
    const data = new DataTransfer();
    data.items.add(new File(['{'], 'invalid.json', {type:'application/json'}));
    input.files = data.files;
    input.dispatchEvent(new Event('change', {bubbles:true}));
  });
  await importer.getByRole('alert').filter({hasText:'无法读取 JSON'}).waitFor();
  assert(await confirm.isDisabled(), 'Invalid JSON can be committed');
  await file.setInputFiles(exported);
  await importer.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
  assert(await confirm.isDisabled(), 'Duplicate ID can be committed');
  await importer.getByRole('button', {name:'取消',exact:true}).click();

  await actions.getByRole('button', {name:'想定管理'}).click();
  await page.getByRole('tab', {name:/已保存战局/}).click();
  const saved = page.locator('.saved-battle').filter({has:page.getByRole('button', {name:'删除战局 ' + id})});
  await saved.waitFor();
  const remove = saved.getByRole('button', {name:'删除战局 ' + id});
  await remove.click();
  const deletion = page.getByRole('dialog', {name:'删除已保存战局'});
  await deletion.getByRole('button', {name:'取消',exact:true}).click();
  assert(await saved.isVisible(), 'Cancel removed the saved session');
  await remove.click();
  const [removed] = await Promise.all([
    apiResponse('/api/sessions/' + id,'DELETE'),
    deletion.getByRole('button', {name:'确认删除',exact:true}).click(),
  ]);
  assert(removed.ok(), 'Isolated saved session could not be deleted');
  await saved.waitFor({state:'detached'});
  assert(await readSessionId() === null, 'Delete left a stale last-session pointer');
  await page.getByRole('navigation', {name:'应用菜单'}).getByRole('button', {name:'导入战局'}).click();
  await file.setInputFiles(exported);
  await importer.getByTestId('import-replay-details').filter({hasText:'第 2 条'}).waitFor();
  const sessionListPath = backend + '/api/sessions';
  await page.route(sessionListPath, route => fake(route, 503, '验收：存档列表暂不可用'));
  const listFailure = apiResponse('/api/sessions','GET');
  const [imported] = await Promise.all([apiResponse('/api/sessions/import','POST'), confirm.click()]);
  assert(imported.ok(), 'Export could not be imported after freeing its ID');
  await page.locator('.workspace-clock').filter({hasText:'史料事件 2'}).waitFor();
  await listFailure;
  passed('export/import and delete', {invalidRejected:true, duplicateRejected:true, deleteCancel:true, roundTripFrame:2});

  await controls.click();
  await actions.getByRole('button', {name:'想定管理'}).click();
  await page.getByRole('tab', {name:/已保存战局/}).click();
  const listRetry = page.getByRole('button', {name:'重试读取存档'});
  await listRetry.waitFor();
  await page.unroute(sessionListPath);
  const [listRecovered] = await Promise.all([apiResponse('/api/sessions','GET'), listRetry.click()]);
  assert(listRecovered.ok(), 'Saved session list did not recover');
  await listRetry.waitFor({state:'detached'});
  assert(await saved.isVisible() && await workspace.count() === 0 && await readSessionId() === id,
    'Retrying a saved session list changed the current screen or active pointer');
  passed('isolated retry of saved list', {activePointerRetained:true, remainedInList:true});

  // A definitive 404 differs from the transient 503 exercised above.
  await page.route(sessionPath, route => fake(route, 404, {code:'saved_session_missing',session_id:id,message:'验收：不存在'}));
  await page.reload();
  await list.first().waitFor();
  await page.waitForFunction(() => !localStorage.getItem('gentactix-session'));
  await page.unroute(sessionPath);
  await page.getByRole('tab', {name:/已保存战局/}).click();
  await saved.getByRole('button', {name:/打开战局/}).click();
  await page.locator('.workspace-clock').filter({hasText:'史料事件 2'}).waitFor();
  passed('missing active pointer', {clearedOn404:true, explicitOpenFromList:true});
  assert(pageErrors.length === 0, 'Uncaught browser exceptions: ' + pageErrors.join('; '));
  return {results, pageErrors};
}
