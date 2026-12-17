async (page,{front,api,baseline})=>{
  const errors=[];
  let archivePosts=0, committed=0, lost=false;
  const path=api+'/api/sessions';
  const launch=page.getByTestId('launch-start');
  const event=page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
  const listing=async()=>{
    const response=await page.request.get(path);
    if(!response.ok()) throw Error('Could not list the isolated archives');
    return (await response.json()).sessions.filter(row=>row.initialized);
  };
  page.on('pageerror',e=>errors.push(e.name));
  page.on('request',r=>{if(r.method()==='POST' && (r.url()===path || r.url()===path+'/documentary-launch')) archivePosts++;});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  await page.route(baseline ? /\/api\/sessions\/[0-9a-f]{12}\/init$/ : path+'/documentary-launch',async route=>{
    if(lost || route.request().method()!=='POST') return route.continue();
    const result=await route.fetch({timeout:80000});
    committed=result.status();
    lost=true;
    await route.abort('connectionreset');
  });
  await page.setViewportSize({width:390,height:844});
  await page.goto(front+'/?backend='+api);
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:/继续配置/}).click();
  await page.locator('#draft-mode').selectOption('analysis');
  await page.getByTestId('execution-backend').selectOption('narrative');
  await page.locator('#replay-source-version').selectOption('1.4.0');
  const rejected=page.waitForEvent('requestfailed', {predicate:r=>r.method()==='POST' && /(?:\/init|\/documentary-launch)$/.test(r.url()),timeout:85000});
  await launch.click();
  await rejected;
  const before=await listing();
  if(committed!==200 || before.length!==1) throw Error('Expected a saved first documentary entry with a missing acknowledgement');
  if (baseline) {
    await launch.click();
  } else {
    await page.getByTestId('fixed-launch-check').waitFor();
    await page.reload();
    await page.getByTestId('fixed-launch-check').click();
  }
  await event.waitFor({timeout:85000});
  const after=await listing();
  if(errors.length || archivePosts!==(baseline?2:1) || after.length!==(baseline?2:1) ||
      (!baseline && before[0].session_id!==after[0].session_id))
    throw Error('Unexpected duplicate launch or receipt recovery');
  return {archivePosts,originalCommittedHttp:committed,archivesBeforeRecovery:before.length,
    archivesAfterRecovery:after.length,originalRegistrationPreserved:!baseline,pageErrors:errors};
}
