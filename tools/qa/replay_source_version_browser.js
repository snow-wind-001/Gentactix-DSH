// Run against an isolated API using fixed, source-only replays.
async (page, base) => {
  const unexpectedBasisRequests = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/api/historical-scenarios/basis') unexpectedBasisRequests.push(request.url());
  });
  async function configure(battle, requiresReadable = true) {
    await page.goto(base + '/preview/?backend=' + base);
    await page.getByRole('textbox', {name: '搜索战役'}).fill(battle);
    await page.locator('.battle-option').first().click();
    await page.getByRole('button', {name: '阅读固定史料', exact: true}).click();
    if (await page.getByTestId('execution-backend').inputValue() !== 'source') throw new Error('资料库入口未选择固定史料');
    const version = page.getByLabel('回溯史料版本');
    if (requiresReadable) await page.waitForFunction(() => {
      const selector = document.querySelector('#replay-source-version');
      return selector && !selector.disabled && selector.value;
    });
    return version;
  }

  const selected = await configure('第二次长沙');
  const battle = await page.locator('#draft-battle').inputValue();
  const inventory = await (await page.request.get(base + '/api/history-archives', {params:{battle}})).json();
  const latestVersion = inventory.versions[0].version;
  const olderVersion = inventory.versions.find(version => version.default).version;
  if (await selected.inputValue() !== latestVersion || olderVersion === latestVersion) {
    throw new Error('最新封存版本或兼容默认版本异常');
  }
  const compatible = await selected.locator(`option[value="${olderVersion}"]`).innerText();
  if (!compatible.includes('兼容默认')) throw new Error('旧版标签未说明兼容默认');
  const newest = await selected.locator(`option[value="${latestVersion}"]`).innerText();
  if (!newest.includes('最新收录')) throw new Error('新版本缺少最新收录标签');

  async function create(version) {
    const created = page.waitForResponse(r => r.url() === base + '/api/sessions' && r.request().method() === 'POST');
    const initialized = page.waitForResponse(r => r.url().endsWith('/init') && r.request().method() === 'POST');
    await page.getByRole('button', {name: '进入回溯分析', exact: true}).click();
    const creation = await created;
    if (!creation.ok() || creation.request().postDataJSON().historical_source_version !== version) {
      throw new Error('提交版本不一致 ' + version);
    }
    const result = await initialized;
    const snapshot = await result.json();
    if (!result.ok() || snapshot.war_state?.historical_initial?.version !== version) {
      throw new Error('回溯快照未固定所选版本 ' + version);
    }
    return snapshot;
  }

  const latest = await create(latestVersion);
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  const selector = await configure('第二次长沙');
  await selector.selectOption(olderVersion);
  const older = await create(olderVersion);
  await page.reload();
  await page.getByTestId('analysis-tab-roster').click();
  const roster = await page.getByTestId('historical-roster').innerText();
  if (!roster.includes('v' + olderVersion)) throw new Error('旧版恢复后丢失档案版本');
  if (latest.war_state.history_replay.total <= older.war_state.history_replay.total) {
    throw new Error('两个固定版本的档案事件数量异常');
  }

  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  let catalogState = 'newest-unreadable';
  await page.route('**/api/history-archives?*', async route => {
    if (!decodeURIComponent(route.request().url()).includes('武汉会战')) return route.continue();
    const response = await route.fetch();
    const body = await response.json();
    const coverage = {notes: []};
    body.versions = catalogState === 'none-readable' ? [] : [
      ...(catalogState === 'recovered' ? [{version: '1.11.0', default: false, coverage}] : []),
      {version: '1.10.0', default: false, coverage}, {version: '1.9.0', default: true, coverage},
    ];
    body.latest_registered_version = '1.11.0';
    if (catalogState === 'legacy-server') delete body.latest_registered_version;
    body.unavailable_versions = catalogState === 'recovered' ? ['1.8.0'] :
      catalogState === 'none-readable' ? ['1.11.0', '1.10.0', '1.9.0'] : ['1.11.0'];
    await route.fulfill({response, json: body});
  });
  const numeric = await configure('武汉会战');
  if (await numeric.inputValue() !== '1.10.0') throw new Error('未采用目录给出的首个可读版本');
  if (await numeric.locator('option[value="1.11.0"]').count()) throw new Error('不可读取的版本仍可选择');
  const optionLabel = (select, version) => select.locator(`option[value="${version}"]`).innerText();
  const fallbackLabel = await optionLabel(numeric, '1.10.0');
  if (!fallbackLabel.includes('最新可读') || fallbackLabel.includes('最新收录')) {
    throw new Error('不能用“最新收录”标记回退档案');
  }
  await page.getByTestId('replay-archive-latest-unavailable').getByText(/1\.11\.0/).waitFor();
  await numeric.selectOption('1.9.0');
  catalogState = 'recovered';
  await page.getByRole('button', {name:'重新读取', exact:true}).click();
  await numeric.locator('option[value="1.11.0"]').waitFor({state:'attached'});
  if (await numeric.inputValue() !== '1.9.0') throw new Error('刷新目录覆盖了用户选择的旧档案');
  if (!(await optionLabel(numeric, '1.11.0')).includes('最新收录')) throw new Error('恢复的最新版未正确标记');
  if (await page.getByTestId('replay-archive-latest-unavailable').count()) throw new Error('把更早的不可读版误判为最新不可读');

  const unavailable = page.getByTestId('unavailable-archive-editions');
  await unavailable.locator('summary').click();
  if (JSON.stringify(await unavailable.getByRole('listitem').allTextContents()) !== '["1.8.0"]') {
    throw new Error('刷新后不可读版号清单未同步');
  }

  catalogState = 'none-readable';
  const blocked = await configure('武汉会战', false);
  await page.getByText('没有可读的封存史料版本。', {exact:true}).waitFor();
  if (await blocked.inputValue() !== '' || !await page.getByTestId('launch-start').isDisabled()) {
    throw new Error('无可读版本时仍可创建回溯');
  }
  await page.getByTestId('replay-archive-latest-unavailable').getByText(/1\.11\.0/).waitFor();
  catalogState = 'recovered';
  await page.getByRole('button', {name:'重新读取', exact:true}).click();
  await blocked.locator('option[value="1.11.0"]').waitFor({state:'attached'});
  if (await blocked.inputValue() !== '1.11.0') throw new Error('没有用户偏好时应推荐恢复的最新版');

  catalogState = 'legacy-server';
  const legacy = await configure('武汉会战');
  const legacyLabel = await optionLabel(legacy, '1.10.0');
  if (!legacyLabel.includes('最新可读') || legacyLabel.includes('最新收录')) {
    throw new Error('旧后端部分档案不可读时不能声明最新收录');
  }
  if (unexpectedBasisRequests.length) throw new Error('阅读固定史料触发了想定构建请求');
  return { latest: latestVersion, explicit: olderVersion, restored: olderVersion,
    latestEventCount: latest.war_state.history_replay.total, oldEventCount: older.war_state.history_replay.total,
    numericOrder: '1.10.0', manualAfterRetry:'1.9.0', recovered:'1.11.0', noReadableBlocked:true,
    legacyLabel };
}
