async (page,{front,api,shot})=>{
  const endpoint=api+'/api/sessions/documentary-launch';
  const errors=[];
  page.on('pageerror',e=>errors.push(e.name));
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  await page.goto(front+'/?backend='+api);
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:/继续配置/}).click();
  await page.locator('#draft-mode').selectOption('analysis');
  await page.getByTestId('execution-backend').selectOption('narrative');
  await page.locator('#replay-source-version').selectOption('1.4.0');
  const start=page.getByTestId('launch-start');
  const cancel=page.getByTestId('documentary-launch-cancel');
  const stop=page.getByTestId('fixed-launch-stop');
  const read=async path=>{
    const result=await page.request.get(path);
    if(!result.ok()) throw Error('Cannot read launch status');
    return result.json();
  };
  async function launch() {
    const [request]=await Promise.all([page.waitForRequest(r=>r.url()===endpoint&&r.method()==='POST'),start.click()]);
    const ticket=request.postDataJSON().launch_id;
    const status=endpoint+'/'+ticket;
    await page.waitForFunction(async url=>{
      const reply=await fetch(url,{cache:'no-store'});
      if(!reply.ok) return false;
      const receipt=await reply.json();
      return receipt.state==='pending' && !!receipt.operation_id;
    },status);
    const receipt=await read(status);
    return {status, id:receipt.operation_id};
  }
  const first=await launch();
  if (shot) await page.screenshot({path:shot});
  const [cancelled]=await Promise.all([page.waitForResponse(r=>r.url()===endpoint&&r.request().method()==='POST'),cancel.click()]);
  if(cancelled.status()!==409 || (await cancelled.json()).detail?.code!=='documentary_launch_cancelled')
    throw Error('First launch was not reported as cancelled');
  await page.getByText('首条讲解已取消，未创建档案。',{exact:true}).waitFor();
  if((await read(first.status)).state!=='missing') throw Error('Cancelled launch was published');

  const second=await launch();
  await stop.click();
  await page.getByTestId('fixed-launch-check').waitFor();
  const detached=await read(second.status);
  if(detached.state!=='pending' || detached.operation_id!==second.id)
    throw Error('Stopping the browser wait cancelled the underlying generation');
  const [response]=await Promise.all([page.waitForResponse(r=>r.url()===second.status+'/cancel'&&r.request().method()==='POST'),cancel.click()]);
  if(!response.ok() || !(await response.json()).accepted) throw Error('Detached launch cannot be cancelled explicitly');
  await page.waitForFunction(async url=>{
    const reply=await fetch(url,{cache:'no-store'});
    return reply.ok && (await reply.json()).state==='missing';
  },second.status);
  await page.getByTestId('fixed-launch-check').click();
  await page.getByTestId('fixed-launch-retry').waitFor();
  const saved=(await read(api+'/api/sessions')).sessions;
  if(saved.length || errors.length) throw Error('Cancellation left a saved row or browser error');
  return {activeCancellationHttp:cancelled.status(), noSavedAfterCancel:true,
    detachedOperationUnaffected:true, detachedOperationExplicitlyCancelled:true,savedRows:saved.length,pageErrors:errors};
}
