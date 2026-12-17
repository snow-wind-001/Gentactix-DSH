// Run only against the isolated desktop API and its public-document model relay.
async (page,{phase,api,version,battle,model,id,checkFocus})=>{
  const assert=(ok,message)=>{if(!ok) throw Error(message);};
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api),'Use a loopback desktop fixture');
  assert(await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the owned desktop backend');
  const errors=[],writes=[];
  page.on('pageerror', e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.url().slice(api.length));
  });
  const launchPage=page.getByRole('navigation',{name:'应用菜单'});
  const entry=page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
  const commentary=page.getByTestId('archive-commentary');
  const firstFrame=page.getByTestId('history-replay');
  const endpoint=url=>api+'/api/'+url;
  const get=async(route)=>{
    const response=await page.request.get(endpoint(route));
    assert(response.ok(),'Could not read the isolated desktop archive');
    return await response.json();
  };
  const landing=await get('health');
  assert(landing.runtime?.enabled && !landing.harness_started,'Use a fresh native DSH runtime');
  let settingsTested=false;
  if (phase==='launch') {
    assert(landing.session_count===0,'Expected the empty archive library');
    await launchPage.getByRole('button',{name:'模型配置',exact:true}).press('Enter');
    const settings=page.getByRole('dialog',{name:'DSH · LLM配置'});
    const test=settings.getByRole('button',{name:'测试当前连接',exact:true}).and(page.locator('button:enabled'));
    await test.waitFor();
    const [connection]=await Promise.all([
      page.waitForResponse(r=>r.url()===endpoint('llm/test') && r.request().method()==='POST',{timeout:85000}),
      test.press('Enter'),
    ]);
    const response=await connection.json();
    assert(connection.ok() && response.ok && response.model===model && response.model_catalog_status==='listed',
      'The real connection button could not confirm the selected model');
    settingsTested=true;
    await settings.getByRole('button',{name:'完成',exact:true}).press('Enter');
    await settings.waitFor({state:'hidden'});
    await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
    await page.locator('.battle-option').first().press('Enter');
    await page.getByRole('button',{name:'阅读固定史料',exact:true}).press('Enter');
    assert(await page.getByLabel('使用类型',{exact:true}).inputValue()==='analysis','Only archived analysis is allowed');
    await page.getByLabel('执行方式',{exact:true}).selectOption('narrative');
    const archive=page.getByLabel('回溯史料版本',{exact:true});
    await archive.selectOption(version);
    const launch=page.getByRole('button',{name:'进入回溯分析',exact:true}).and(page.locator('button:enabled'));
    await launch.waitFor();
    const [opened]=await Promise.all([
      page.waitForResponse(r=>r.url()===endpoint('sessions/documentary-launch') && r.request().method()==='POST',{timeout:100000}),
      launch.press('Enter'),
    ]);
    assert(opened.ok(),'The actual first public document did not save');
    const saved=await opened.json();
    id=saved.session_id;
    assert(saved.archive_identity && saved.settings?.history_source_only!==true &&
      saved.history_commentary?.cursor===0 && saved.history_commentary?.explanation?.trim(),
      'Not a stored documentary archive');
    assert(writes.join(',')==='/api/llm/test,/api/sessions/documentary-launch','Unexpected extra submission during first open');
  }
  assert(/^[0-9a-f]{12}$/.test(id),'Expected the new archive ID');
  await entry.waitFor();
  let firstFocusVerified;
  if (phase==='launch' && checkFocus) {
    await page.waitForFunction(()=>document.activeElement?.matches('.workspace-clock'));
    const summary=page.locator('.workspace-clock');
    const label=await summary.getAttribute('aria-label');
    assert(label?.split(' · ').includes('史料事件 1'),'The focused label must describe the first saved entry');
    const accessibility=await summary.ariaSnapshot();
    assert(accessibility.includes(`group "${label}"`),'The accessible group name does not match the first entry');
    firstFocusVerified=true;
  }
  const rail=page.getByRole('tab',{name:'史料事件与来源'});
  if (!await firstFrame.isVisible()) await rail.press('Enter');
  await commentary.waitFor();
  const snapshot=await get('sessions/'+id);
  assert(snapshot.turn_count===0 && snapshot.archive_progress?.version===version && snapshot.history_commentary?.cursor===0,
    'The commentary is not bound to the first stored entry');
  assert(!battle || snapshot.war_state?.history_replay?.battle===battle,'The saved archive is not the public document selected');
  const state=await get('health');
  assert(state.session_count===1 && state.harness_started===(phase==='launch'),'Wrong runtime or duplicate saved archives');
  assert(!errors.length && (phase==='launch' || !writes.length),'The page errored or cold open submitted a write');
  return {id,version,entry:1,settingsTested,writeCount:writes.length,pageErrors:errors,commentaryVisible:true,firstFocusVerified};
}
