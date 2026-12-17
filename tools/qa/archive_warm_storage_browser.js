// Run three times on one live backend and one browser. The runner detaches
// and then restores the isolated session directory between calls.
async page => {
  const api = 'http://127.0.0.1:18804';
  const assert = (value, reason) => { if (!value) throw Error(reason); };
  assert(await page.evaluate(()=>new URLSearchParams(location.search).get('backend')) === api,
    'Use the dedicated fixture');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.status === 'ok' && health.runtime?.enabled === false && !health.harness_started,
    'Use an isolated fixed reader');
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
  const errors = [], writes = [], navigations = [];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('framenavigated',frame=>{ if (frame === page.mainFrame()) navigations.push(frame.url()); });
  page.on('request',r=>{
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.url());
  });
  const alert = page.getByTestId('archive-storage-unavailable');
  const recent = page.getByRole('tab',{name:/已保存战局/});
  const entry = page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
  const selection = () => page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const row = id => page.locator('[data-session-id="'+id+'"]');
  const open = id => row(id).getByRole('button',{name:/打开战局/}).click();
  const get = path => page.request.get(api + path);
  const state = await page.evaluate(()=>window.__qaWarmStorage || null);
  let result;
  if (!state) {
    const launch = await page.evaluate(()=>crypto.randomUUID().replaceAll('-',''));
    const ready = await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:launch,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
    assert(ready.ok(),'Could not create a fixed archive');
    const {session_id:id,archive_identity:identity} = await ready.json();
    assert((await page.request.post(api+'/api/sessions/'+id+'/next',{data:{expected_turn:0}})).ok(),
      'Could not commit entry two');
    await recent.click();
    await page.getByRole('button',{name:'刷新存档列表',exact:true}).click();
    await open(id);
    await entry.waitFor();
    assert(await selection()===id,'Reader selection not stored');
    const newState = {id,launch,identity,pid:health.build.pid,stage:'detach'};
    await page.evaluate(value=>{window.__qaWarmStorage=value;},newState);
    result = {stage:newState.stage,id,entry:2,pid:health.build.pid};
  } else {
    const {id,launch,pid,identity} = state;
    assert(health.build.pid===pid && await selection()===id,'Browser and backend must be reused');
    if (state.stage==='detach') {
      await entry.waitFor();
      for (const path of ['/api/sessions','/api/sessions/'+id,'/api/sessions/fixed-launch/'+launch]) {
        const response = await get(path);
        assert(response.status()===503 && (await response.json()).detail.code==='saved_session_storage_unavailable',
          'An unavailable directory was reported as empty or its cached contents were confirmed');
      }
      await page.getByTestId('top-controls').click();
      await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
      await recent.click();
      await alert.waitFor();
      assert(await row(id).isVisible() && !await page.getByText(/暂无已保存战局/).isVisible(),
        'The outage hid the known row or showed an empty library');
      await page.evaluate(()=>{window.__qaWarmStorage.stage='restore';});
      result = {stage:'restore',id,pid,cachedPageKept:true,storageUnavailable:true};
    } else {
      assert(state.stage==='restore','Unexpected stage');
      const response = page.waitForResponse(r=>r.url()===api+'/api/sessions' && r.ok());
      await page.getByRole('button',{name:'重试读取存档',exact:true}).click();
      const listing = await (await response).json();
      await alert.waitFor({state:'hidden'});
      assert(listing.sessions.some(r=>r.session_id===id && r.turn_count===1 &&
        r.archive_identity?.instance===identity.instance),'The same saved entry did not recover');
      const receipt = await (await get('/api/sessions/fixed-launch/'+launch)).json();
      assert(receipt.state==='ready' && receipt.snapshot.archive_identity.instance===identity.instance,
        'The original launch receipt did not recover');
      await open(id);
      await entry.waitFor();
      assert(await selection()===id,'Recovery changed the selected archive');
      result = {stage:'complete',id,pid,entry:2,sameRegistration:true};
    }
  }
  assert(!errors.length && !writes.length && !navigations.length,
    'Browser had errors, wrote to storage, or reloaded during the test');
  return {...result,errors,writes:writes.length,mainFrameNavigations:navigations.length};
}
