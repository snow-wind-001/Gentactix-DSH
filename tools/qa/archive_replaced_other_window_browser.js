// Fixed-source reader identity checks on a fresh loopback API, no real runtime.
async page => {
  const api = 'http://127.0.0.1:18770';
  const ui = 'http://127.0.0.1:15174/?backend=' + api;
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  assert(page.url() === ui, 'Open the isolated reader URL');
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.session_count === 0 && health.runtime?.enabled === false && !health.harness_started,
    'Use an empty checkpoint store with native runtime disabled');
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const fixtures = [];
  for (const version of ['1.2.0','1.2.4']) {
    const created = await page.request.post(api+'/api/sessions', {data:{
      scenario:'课堂档案 '+version, battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:version,
    }});
    assert(created.ok(), 'Could not create a reader fixture');
    const {session_id:id} = await created.json();
    const path = api+'/api/sessions/'+id;
    const opened = await page.request.post(path+'/init');
    assert(opened.ok(), 'Could not initialize a reader fixture');
    fixtures.push({id,path,identity:(await opened.json()).archive_identity});
  }
  const [a,b] = fixtures;
  assert(a.identity.dataset_hash !== b.identity.dataset_hash, 'The fixture editions are not different');
  const document = await (await page.request.get(b.path+'/export')).json();
  assert(!('_local_archive_instance' in document.session), 'A portable export leaked the local registration');
  document.session.id = a.id;
  const current = async () => (await (await page.request.get(a.path)).json());
  const replace = async () => {
    assert((await page.request.delete(a.path)).ok(), 'Could not remove the current fixture');
    assert((await page.request.post(api+'/api/sessions/import',{data:{export:document}})).ok(), 'Could not import its replacement');
    return current();
  };

  const row = page.locator('.saved-battle').filter({
    has:page.getByRole('button',{name:'删除战局 '+a.id,exact:true}),
  });
  const workbench = page.getByTestId('map-workbench');
  const replacementNotice = page.getByTestId('archive-was-replaced');
  const advance = page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const progress = a.path+'/progress';
  const deferIdentityPoll = () => page.route(progress, route => route.fulfill({status:200,
    json:{active:false,progress:{}}, headers:{'Access-Control-Allow-Origin':'http://127.0.0.1:15174'}}));
  const reopen = async () => {
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await row.getByRole('button',{name:/打开战局/}).click();
    await workbench.waitFor();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
  };
  const readRequests = [];
  page.on('request', req => { if (req.method()==='POST' && req.url()===a.path+'/next') readRequests.push(req); });
  try {
    await page.reload();
    await reopen();
    await deferIdentityPoll();
    const replacement = await replace();
    assert(replacement.turn_count===0 && replacement.archive_identity.instance!==a.identity.instance &&
      replacement.archive_identity.dataset_hash===b.identity.dataset_hash, 'First fixture replacement was not registered');
    const [rejected] = await Promise.all([
      page.waitForResponse(r => r.url()===a.path+'/next' && r.request().method()==='POST'), advance.click(),
    ]);
    assert(rejected.status()===409 && (await rejected.json()).detail.code==='archive_identity_changed',
      'A stale click reached the replacement archive');
    const stalePayload = rejected.request().postDataJSON();
    assert(stalePayload.expected_archive_instance===a.identity.instance &&
      stalePayload.expected_dataset_hash===a.identity.dataset_hash, 'Stale reader did not send its own identity');
    await replacementNotice.waitFor();
    assert(!await workbench.isVisible() && (await current()).turn_count===0, 'A rejected click changed the reading position');
    await page.unroute(progress);

    await reopen();
    await deferIdentityPoll();
    const same = await replace();
    assert(same.archive_identity.dataset_hash===replacement.archive_identity.dataset_hash &&
      same.archive_identity.instance!==replacement.archive_identity.instance, 'Same-edition reimport lacks a new local identity');
    await page.unroute(progress);
    await replacementNotice.waitFor();
    assert(!await workbench.isVisible() && readRequests.length===1 && (await current()).turn_count===0,
      'Polling a new instance either wrote a turn or left the stale workspace open');

    await reopen();
    const [accepted] = await Promise.all([
      page.waitForResponse(r => r.url()===a.path+'/next' && r.request().method()==='POST'), advance.click(),
    ]);
    assert(accepted.ok() && readRequests.length===2 &&
      accepted.request().postDataJSON().expected_archive_instance===same.archive_identity.instance,
      'A freshly opened copy cannot advance exactly once');
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    assert(!errors.length, errors.join(', '));
    return {staleClick:rejected.status(), replacementWasNotWritten:true, sameEditionRetiredByPolling:true,
      reopenedEntry:2, nextRequests:readRequests.length, pageErrors:errors};
  } finally {
    await page.unroute(progress);
  }
}
