async (page,{phase, oldId, ticket, id, baseline})=>{
  const api=await page.evaluate(()=>window.gentactix?.backendUrl);
  if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(api ?? '')) throw Error('The test needs an isolated desktop');
  const writes=[], errors=[];
  page.on('pageerror',e=>errors.push(e.name));
  page.on('request',r=>{if(r.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(r.method())) writes.push(r.url());});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const launch=api+'/api/sessions/documentary-launch';
  const workbench=page.getByTestId('map-workbench');
  const list=async()=> (await (await page.request.get(api+'/api/sessions')).json()).sessions;
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  if(phase==='restore') {
    const check=page.getByTestId('fixed-launch-check');
    if(baseline) {
      await workbench.waitFor();
      if(await check.isVisible() || await pointer()!==oldId || writes.length) throw Error('Unexpected baseline restore');
      return {recoveryPrompt:false, previousArchiveOpened:true, writes:writes.length,pageErrors:errors};
    }
    await check.waitFor();
    if(await workbench.isVisible() || await pointer()!==oldId) throw Error('The pending launch did not take precedence');
    const [response]=await Promise.all([page.waitForResponse(r=>r.url()===launch+'/'+ticket&&r.request().method()==='GET'),check.click()]);
    const receipt=await response.json();
    if(!response.ok() || receipt.state!=='ready' || receipt.snapshot.session_id!==id || receipt.snapshot.history_commentary?.cursor!==0)
      throw Error('Wrong saved documentary receipt');
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    if(await pointer()!==id || (await list()).filter(row=>row.session_id===id).length!==1 || writes.length || errors.length)
      throw Error('Cold reopen created a duplicate or selected the wrong archive');
    return {id,ticket,entry:1,recoveryPrompt:true,readOnlyRecovery:true,writes:writes.length,pageErrors:errors};
  }

  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.getByRole('button',{name:'刷新存档列表',exact:true}).click();
  await page.locator('[data-session-id="'+oldId+'"]').locator('.open-battle').click();
  await workbench.waitFor();
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:/继续配置/}).click();
  await page.locator('#draft-mode').selectOption('analysis');
  await page.getByTestId('execution-backend').selectOption('narrative');
  await page.locator('#replay-source-version').selectOption('1.4.0');
  let notify;
  const submitted=new Promise(resolve=>{notify=resolve;});
  await page.route(launch,async route=>{
    const payload=route.request().postDataJSON();
    try {
      const response=await route.fetch();
      const saved=await response.json();
      notify(response.ok()?{ticket:payload.launch_id,id:saved.session_id}:null);
      // Leave the acknowledgement held until the owning test terminates this window.
      await new Promise(()=>{});
    } catch {notify(null);}
  },{times:1});
  await page.getByTestId('launch-start').click();
  const pending=await submitted;
  if(!pending?.id || !(await list()).some(row=>row.session_id===pending.id && row.archive_progress?.entry===1) ||
      writes.length!==1 || await workbench.isVisible() || await pointer()!==oldId || errors.length)
    throw Error('No committed first entry with its reply held at the desktop boundary');
  return {...pending,withheld:true,writes:writes.length};
}
