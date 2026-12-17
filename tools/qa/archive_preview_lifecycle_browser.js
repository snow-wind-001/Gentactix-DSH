// Use an isolated source-only API on 18760 and the built UI on 15174.
async page => {
  const backend = 'http://127.0.0.1:18760', origin = 'http://127.0.0.1:15174';
  if (page.url() !== origin + '/?backend=' + backend) throw Error('Use the isolated archive preview QA page');
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  const created = await page.request.post(backend + '/api/sessions',{data:{scenario:'史料预览生命周期回归',
    battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',product_mode:'analysis',simulation_mode:'replay',
    historical_source_version:'1.2.4',history_source_only:true}});
  assert(created.ok(),'Could not create the isolated fixed-source fixture');
  const {session_id:sid} = await created.json();
  const path = backend + '/api/sessions/' + sid;
  assert((await page.request.post(path + '/init')).ok(),'Could not initialize the fixture');
  const saved = async () => (await (await page.request.get(path)).json());
  const errors = [], writes = [], checks = [];
  let positionRequests = 0, snapshotRequests = 0;
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url() === path && request.method() === 'GET') snapshotRequests++;
    if (request.url().startsWith(path + '/history-position?') && request.method() === 'GET') positionRequests++;
    if (request.url().startsWith(backend + '/api/') && ['POST','PUT','DELETE','PATCH'].includes(request.method()))
      writes.push(request.url().slice(backend.length));
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route => route.abort());
  await page.evaluate(id => localStorage.setItem('gentactix-session',id),sid);
  const rail = page.getByTestId('analysis-tab-history');
  const history = page.getByTestId('history-replay');
  const search = history.getByText('查找史料条目',{exact:true});
  const term = history.getByRole('searchbox',{name:'查找史料事件'});
  const result = n => history.getByRole('button',{name:'查看第 '+n+' 条史料',exact:true});
  const heading = history.getByTestId('archival-preview-heading');
  const opened = n => heading.getByText('只读预览 · 第 '+n+' 条',{exact:true});
  const entry = n => page.locator('.workspace-clock b').getByText('史料事件 '+n,{exact:true});
  const back = history.getByRole('button',{name:'返回已保存位置',exact:true});
  const loading = history.getByText('正在读取史料条目…',{exact:true});
  const other = history.getByRole('button',{name:'返回本机当前显示位置',exact:true});
  const fault = (route,status) => route.fulfill({status,json:{detail:'Isolated QA read fault'},
    headers:{'access-control-allow-origin':origin}});
  async function hold(pattern) {
    let seen, release, finish;
    const started = new Promise(resolve => {seen = resolve;});
    const gate = new Promise(resolve => {release = resolve;});
    const done = new Promise(resolve => {finish = resolve;});
    await page.route(pattern,async route => {
      try {
        const reply = await route.fetch();
        seen(reply.status());
        await gate;
        try { await route.fulfill({response:reply}); } catch { /* The browser may already have cancelled the read. */ }
      } finally { finish(); }
    },{times:1});
    return {started,release,done};
  }
  const eventPath = n => path + '/history-events/' + (n-1) + '?*';
  const getPosition = path + '/history-position?*';
  await page.setViewportSize({width:1440,height:900});
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(1).waitFor();
  await page.waitForFunction(() => !document.querySelector('.advance-button')?.disabled);
  await rail.click();
  await search.click();
  await result(3).click();
  await opened(3).waitFor();
  assert((await page.request.post(path + '/next',{data:{expected_turn:0}})).ok(), 'Second client did not advance');
  const beforeNew = {position:positionRequests, snapshot:snapshotRequests};
  await back.click();
  await heading.waitFor({state:'hidden'});
  await entry(2).waitFor();
  await page.waitForFunction(() => document.activeElement?.getAttribute('aria-label') === '查看第 3 条史料');
  assert(positionRequests === beforeNew.position+1 && snapshotRequests === beforeNew.snapshot+1,'Changed cursor was not checked exactly once');
  checks.push({check:'a save made after opening preview is picked up on return',width:1440,savedEntry:2});

  await result(3).click();
  await opened(3).waitFor();
  const beforeSame = {position:positionRequests,snapshot:snapshotRequests};
  await back.click();
  await heading.waitFor({state:'hidden'});
  assert(positionRequests === beforeSame.position+1 && snapshotRequests === beforeSame.snapshot,
    'Unchanged cursor downloaded a full snapshot');
  checks.push({check:'unchanged return reads only the small position response',snapshotReads:0});

  await result(3).click();
  await opened(3).waitFor();
  await page.route(getPosition,route => fault(route,503),{times:1});
  await back.click();
  await history.getByRole('alert').filter({hasText:'暂时无法核对已保存位置'}).waitFor();
  assert(await opened(3).isVisible(),'Failed verification discarded the preview');
  const beforeLocal = positionRequests + snapshotRequests;
  await other.click();
  await heading.waitFor({state:'hidden'});
  assert(await entry(2).isVisible() && positionRequests+snapshotRequests === beforeLocal,'Local return requested or changed state');
  await result(3).click();
  await opened(3).waitFor();
  await page.route(getPosition,route => fault(route,404),{times:1});
  const beforeLegacy = snapshotRequests;
  await back.click();
  await heading.waitFor({state:'hidden'});
  assert(snapshotRequests === beforeLegacy+1 && await entry(2).isVisible(),'Older backend did not fall back to a full read');
  checks.push({check:'failed verification offers an honest local return, and older API falls back to one read'});

  const collapsed = await hold(eventPath(4));
  await result(4).click();
  try {
    assert(await collapsed.started === 200,'Could not hold a real preview');
    await search.click();
    await loading.waitFor({state:'hidden'});
  } finally {collapsed.release(); await collapsed.done;}
  await search.click();
  await result(4).waitFor();
  assert(!await heading.isVisible(),'Late response reopened collapsed search');

  const hidden = await hold(eventPath(5));
  await result(5).click();
  try {
    assert(await hidden.started === 200,'Could not hold a real drawer read');
    await rail.click();
    await history.waitFor({state:'hidden'});
  } finally {hidden.release(); await hidden.done;}
  await rail.click();
  await history.waitFor();
  assert(!await heading.isVisible() && !await loading.isVisible(),'Hidden drawer applied a late preview');
  await result(3).click();
  await opened(3).waitFor();
  const pendingReturn = await hold(getPosition);
  await back.click();
  try {
    assert(await pendingReturn.started === 200,'Could not hold the cursor lookup');
    await rail.click();
    await history.waitFor({state:'hidden'});
  } finally {pendingReturn.release(); await pendingReturn.done;}
  await rail.click();
  await opened(3).waitFor();
  assert(await back.isEnabled(),'Hiding the drawer did not release its pending return action');
  await back.click();
  await heading.waitFor({state:'hidden'});
  checks.push({check:'closing search or drawer abandons in-flight reads without applying late results'});

  await page.setViewportSize({width:390,height:844});
  const superseded = await hold(eventPath(6));
  await result(6).click();
  try {
    assert(await superseded.started === 200,'Could not hold the earlier requested entry');
    await result(7).click();
    await opened(7).waitFor();
  } finally {superseded.release(); await superseded.done;}
  assert(await opened(7).isVisible(),'Older response replaced the newer selection');
  await back.click();
  await heading.waitFor({state:'hidden'});
  const cancelled = await hold(eventPath(6));
  await result(6).click();
  try {
    assert(await cancelled.started === 200,'Could not capture cancellable preview');
    await history.getByRole('button',{name:'取消读取史料条目',exact:true}).press('Enter');
    await loading.waitFor({state:'hidden'});
    await page.waitForFunction(() => document.activeElement?.getAttribute('aria-label') === '查看第 6 条史料');
  } finally {cancelled.release(); await cancelled.done;}
  assert(!await heading.isVisible() && await entry(2).isVisible(),'Cancellation opened a preview or changed the saved entry');
  checks.push({check:'latest selection wins; explicit cancellation returns keyboard focus',width:390});

  await search.click();
  const heldIndex = await hold(path+'/history-review-sources?*');
  const heldEvent = await hold(eventPath(4));
  let timeoutMs = 0;
  try {
    await search.click();
    assert(await heldIndex.started === 200,'Could not delay the source index');
    const started = Date.now();
    await result(4).click();
    assert(await heldEvent.started === 200,'Could not delay the preview');
    await term.fill('不匹配的验收关键词');
    await history.getByRole('status').filter({hasText:'正在查找补充出处…'}).waitFor();
    await history.getByRole('alert').filter({hasText:'读取史料条目超时'}).waitFor({timeout:14000});
    timeoutMs = Date.now()-started;
    await history.getByTestId('archive-review-search-unavailable').waitFor();
    await term.fill('');
    await result(2).waitFor();
  } finally {heldIndex.release(); heldEvent.release(); await Promise.all([heldIndex.done,heldEvent.done]);}
  await history.getByRole('button',{name:'重新读取补充出处',exact:true}).click();
  await history.getByTestId('archive-review-search-unavailable').waitFor({state:'hidden'});
  await result(4).click();
  await opened(4).waitFor();
  await back.click();
  await heading.waitFor({state:'hidden'});
  const end = await saved();
  assert(await entry(2).isVisible() && end.turn_count === 1 && writes.length === 0 && errors.length === 0,
    'Preview handling sent a browser write, lost the saved cursor, or threw');
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),'Preview UI overflowed the narrow screen');
  checks.push({check:'preview and supplementary search time out independently and can be retried',timeoutMs});
  return {checks, browserWrites:writes.length, uncaughtErrors:errors.length};
}
