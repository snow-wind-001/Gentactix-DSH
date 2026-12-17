// Follow U08 on an isolated desktop without contacting a model provider.
async (page,{api,model,expectedPath})=>{
  const proof=(value,message)=>{if(!value)throw Error(message);};
  proof(/^http:\/\/127\.0\.0\.1:\d+$/.test(api) &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use only the packaged desktop’s owned backend');
  const endpoint=api+'/api/llm/config';
  const writes=[],pageErrors=[];
  page.on('pageerror',error=>pageErrors.push(error.message));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method()))writes.push(request.url());
  });
  const launch=page.getByRole('navigation',{name:'应用菜单'});
  await launch.getByRole('button',{name:'模型配置',exact:true}).press('Enter');
  const dialog=page.getByRole('dialog',{name:'DSH · LLM配置'});
  await dialog.getByText('加密配置：'+expectedPath,{exact:true}).waitFor();
  const modelField=dialog.getByLabel('模型ID',{exact:true});
  await modelField.fill(model);
  const save=dialog.getByRole('button',{name:'保存配置',exact:true});
  const [response]=await Promise.all([
    page.waitForResponse(reply=>reply.url()===endpoint && reply.request().method()==='PUT'),save.press('Enter'),
  ]);
  proof(response.ok(),'Saving the test setting failed: HTTP '+response.status());
  const result=await response.json();
  proof(result.model===model && result.storage?.path===expectedPath && !Object.hasOwn(result,'api_key'),
    'The live settings response has the wrong storage path or model');
  await dialog.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
  await dialog.getByRole('button',{name:'完成',exact:true}).press('Enter');
  await dialog.waitFor({state:'hidden'});
  proof(!pageErrors.length && writes.length===1 && writes[0]===endpoint,'The configuration flow issued an extra request or raised a renderer error');
  return {savedThroughButton:true,shownPathMatches:true,configurationWrites:1,providerRequests:0,pageErrors};
}
