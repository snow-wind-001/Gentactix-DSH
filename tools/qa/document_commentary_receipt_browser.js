// Use a seeded local documentary API with copies of the same pinned public entry.
async (page, {front, api, lostSid, undeliveredSid, staleSid, baseline = false}) => {
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(api) ||
      !/^http:\/\/127\.0\.0\.1:\d+$/.test(front))
    throw Error('Use isolated loopback services');
  const pageErrors = [];
  async function monitor() {
    page.on('pageerror', e => pageErrors.push(e.name));
    await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, r => r.abort());
  }
  await monitor();
  const read = async path => {
    const res = await page.request.get(api + path);
    if (!res.ok()) throw Error('Documentary GET failed: HTTP ' + res.status());
    return res.json();
  };
  const event = n => page.locator('.workspace-clock').getByText('史料事件 ' + n, {exact:true});
  const next = () => page.getByRole('button', {name:'推进下一史料事件',exact:true});
  async function open(sid) {
    const path = '/api/sessions/' + sid;
    const before = await read(path);
    const hash=before.war_state?.history_replay?.dataset_hash;
    const frozen=await read(path+'/history-events/2?dataset_hash='+hash);
    if (before.turn_count!==1 || before.settings.history_source_only ||
        !frozen.replay.event.event.includes('终战诏书'))
      throw Error('Expected a saved session immediately before the pinned public document');
    await page.goto(front+'/?backend='+api);
    await page.evaluate(value => localStorage.setItem('gentactix-session',value), sid);
    await page.reload();
    await event(2).waitFor();
    return {path,before,frozen,hash};
  }

  const lost = await open(lostSid);
  let posts = 0;
  let status = 0;
  let lostProgressReads = 0;
  if (!baseline) await page.route(api+lost.path+'/progress',route=>{
    if (status!==200 || route.request().method()!=='GET') return route.continue();
    lostProgressReads++;
    return route.abort('connectionreset');
  });
  await page.route(api+lost.path+'/next', async route => {
    if (route.request().method() !== 'POST') return route.continue();
    posts++;
    const saved = await route.fetch();
    status = saved.status();
    await (posts===1 ? route.abort('connectionreset') : route.fulfill({response:saved}));
  });
  await next().click();
  if (baseline) {
    await page.getByRole('alert').filter({hasText:/Failed to fetch|NetworkError|Load failed/}).first().waitFor();
    await event(2).waitFor();
    const committed = await read(lost.path);
    const [retry] = await Promise.all([page.waitForResponse(r=>r.url()===api+lost.path+'/next' &&
      r.request().method()==='POST'),next().click()]);
    await event(2).waitFor();
    return {committedOnServer:committed.turn_count===2, stuckAtOldEntry:true,
      secondClick:retry.status(),unsolicitedPosts:posts-2};
  }
  await event(3).waitFor();
  await page.getByText('未收到讲解回执，已从存档恢复此条讲解。',{exact:true}).first().waitFor();
  const recovered = await read(lost.path);
  const separate = page.getByTestId('archive-commentary');
  await page.getByTestId('analysis-tab-history').click();
  await separate.waitFor();
  if (status!==200 || posts!==1 || lostProgressReads===0 || recovered.history_commentary?.cursor!==2 ||
      recovered.history_commentary?.dataset_hash!==lost.hash ||
      recovered.war_state.history_replay.event.event!==lost.frozen.replay.event.event)
    throw Error('Committed commentary was not reconciled through one read-only recovery');

  const browser = page.context().browser();
  if (!browser) throw Error('Independent browser contexts are required for distinct saved archives');
  const separateReaders = [];
  async function newReader() {
    const context = await browser.newContext();
    separateReaders.push(context);
    page = await context.newPage();
    await monitor();
  }
  try {
    await newReader();
    const missing = await open(undeliveredSid);
    const target = api + missing.path + '/next';
    let attempts=0;
    await page.route(target, async route => {
      if (route.request().method() !== 'POST') return route.continue();
      if (++attempts===1) await route.abort('connectionreset');
      else await route.continue();
    });
    await next().click();
    await page.getByText('未收到讲解回执，已核对存档仍在第 2 条。没有自动重试，可再次翻页。',{exact:true}).first().waitFor();
    await event(2).waitFor();
    const unchanged = await read(missing.path);
    if (attempts!==1 || unchanged.turn_count!==1 ||
        JSON.stringify(unchanged.history_commentary)!==JSON.stringify(missing.before.history_commentary))
      throw Error('The app replayed a write on its own or modified the previous commentary');
    await next().click();
    await event(3).waitFor();
    if (attempts!==2) throw Error('Explicit retry did not work');

    await newReader();
    const stale = await open(staleSid);
    const staleTarget = api+stale.path+'/next';
    let staleWrites = 0;
    await page.route(staleTarget, async route => {
      if (route.request().method() !== 'POST') return route.continue();
      if (++staleWrites === 1) {
        const external = await page.request.post(staleTarget,{data:{expected_turn:1}});
        if (!external.ok()) throw Error('Failed to establish a stale second reader');
      }
      await route.continue();
    });
    const [conflict] = await Promise.all([page.waitForResponse(r=>r.url()===staleTarget &&
      r.request().method()==='POST'),next().click()]);
    await page.getByText('已同步到最新保存的讲解。本次没有推进。',{exact:true}).first().waitFor();
    await event(3).waitFor();
    if (conflict.status()!==409 || staleWrites!==1 || (await read(stale.path)).turn_count!==2 || pageErrors.length)
      throw Error('Stale reader did not synchronize safely');
  } finally {
    for (const context of separateReaders.reverse()) await context.close();
  }
  return {committedRecoveredWithoutReload:true,commitPosts:posts,originalSourceUnchanged:true,
    progressReadWasUnavailable:true,undeliveredKeptPreviousEntry:true,explicitRetrySucceeded:true,staleReaderReconciled:true,pageErrors};
}
