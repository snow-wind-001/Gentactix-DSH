// Real packaged desktop settings. Inject only the response seen by the renderer.
async (page,{api,phase})=>{
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api) &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the owned desktop backend');
  const url=api+'/api/llm/config',name=value=>({name:value,exact:true});
  const posts=[],errors=[];
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(request.method())) posts.push(request.method()+' '+request.url());
  });
  page.on('pageerror',error=>errors.push(error.message));
  const read=async()=>{
    const result=await page.request.get(url);
    assert(result.ok(),'Could not read the private vault');
    const values=await result.json();
    assert(!('api_key' in values),'The settings receipt exposed the key');
    return values;
  };
  await page.getByRole('navigation',name('应用菜单')).getByRole('button',name('模型配置')).press('Enter');
  const dialog=page.getByRole('dialog',name('DSH · LLM配置'));
  const button=label=>dialog.getByRole('button',name(label));
  const model=dialog.getByLabel('模型ID',{exact:true}), timeout=dialog.getByLabel('超时（秒）',{exact:true});
  await model.and(page.locator(':enabled')).waitFor();
  const before=await read();
  if(phase==='warm'){
    await model.fill('qa-gateway-receipt');
    await timeout.fill('71');
    let upstream;
    await page.route(url,async route=>{
      assert(route.request().method()==='PUT','Unexpected request while withholding the save reply');
      const response=await route.fetch({maxRetries:0});
      assert(response.ok(),'The backend did not commit the settings');
      upstream=await response.json();
      await route.fulfill({status:503,headers:{'access-control-allow-origin':'null'},
        contentType:'text/html; charset=utf-8',body:'<html>QA gateway unavailable</html>'});
    },{times:1});
    await button('保存配置').press('Enter');
    await dialog.getByRole('alert').filter({hasText:'未确认保存结果'}).waitFor();
    assert(upstream?.model==='qa-gateway-receipt'&&upstream.configuration_revision!==before.configuration_revision,
      'The controlled 503 did not hide a real save');
    const check=button('读取当前配置并核对保存结果');
    assert(await button('保存配置').isDisabled()&&await button('测试当前连接').isDisabled(),
      'Ambiguous save left the wrong actions enabled');
    await check.press('Enter');
    await dialog.getByRole('status').filter({hasText:'已读取当前生效配置'}).waitFor();
    assert(posts.length===1&&posts[0]==='PUT '+url,'Readback resent a save or started a model');
  }else assert(!posts.length,'Cold open requested a write or started a model');
  const saved=await read();
  assert(saved.model==='qa-gateway-receipt'&&saved.timeout_seconds===71,'The fresh settings do not match');
  assert(await model.inputValue()===saved.model&&await timeout.inputValue()==='71','The form did not read the saved values');
  assert(!errors.length,'Unexpected renderer error');
  return {gateway503AfterCommit:phase==='warm',readbackOnly:true,browserPuts:posts.length,
    model:saved.model,timeout:saved.timeout_seconds,pageErrors:errors};
}
