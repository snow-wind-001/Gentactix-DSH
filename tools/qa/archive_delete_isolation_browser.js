// Local fault fixture: stop waiting on a pending deletion while another window reads.
async (page,{api,ui,a,b,peer})=>{
  for(const url of [api,ui,...(peer?[peer]:[])]){
    if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw Error('Use isolated loopback services');
  }
  const driver=page.context().browser();
  if(!driver) throw Error('Independent browser windows are unavailable');
  const assert=(value,message)=>{if(!value)throw Error(message);};
  const contexts=[],errors=[],writes=[];
  const path=id=>api+'/api/sessions/'+id;
  const gate=api+'/__qa/delete-hold/'+a;
  const status=path(a)+'/progress?check=deletion';
  const row=(tab,id)=>tab.locator('[data-session-id="'+id+'"]');
  const entry=(tab,n)=>tab.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  let armed=false;
  try {
    for(const _ of [a,b]){
      const context=await driver.newContext({viewport:{width:390,height:844}});
      contexts.push(context);
      await context.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
    }
    const [deleter,reader]=await Promise.all(contexts.map(context=>context.newPage()));
    for(const tab of [deleter,reader]){
      tab.on('pageerror',e=>errors.push(e.message));
      tab.on('request',r=>{
        if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method()))
          writes.push([r.method(),r.url().split('?')[0]]);
      });
    }
    const library=async tab=>{
      await tab.goto(ui+'/?backend='+api,{waitUntil:'domcontentloaded'});
      await tab.getByRole('tab',{name:/已保存战局/}).click();
    };
    await library(deleter);
    const dialog=deleter.getByRole('dialog',{name:'删除已保存战局'});
    await row(deleter,a).getByRole('button',{name:'删除战局 '+a,exact:true}).click();
    const confirm=dialog.getByRole('button',{name:'确认删除',exact:true});
    const check=dialog.getByRole('button',{name:'核对删除结果',exact:true});
    assert((await page.request.post(gate+'?fail=true')).ok(),'Could not hold the deletion');
    armed=true;
    await confirm.click();
    await deleter.waitForFunction(async url=>(await(await fetch(url)).json()).reached===true,gate,{timeout:8000});
    const list=reader.waitForResponse(r=>r.request().method()==='GET' && r.url()===api+'/api/sessions',{timeout:6000});
    await library(reader);
    assert((await list).ok(),'Library was unavailable while deletion was pending');
    await row(reader,b).getByRole('button',{name:/打开战局/}).click();
    await entry(reader,1).waitFor({timeout:7000});
    await reader.getByRole('button',{name:'推进下一史料事件',exact:true}).click();
    await entry(reader,2).waitFor({timeout:7000});
    await dialog.getByRole('button',{name:'停止等待',exact:true}).click();
    await check.click();
    const notice=dialog.locator('[data-delete-notice]');
    await notice.getByText('后台仍在处理删除。稍后可再次核对，系统不会重发删除请求。',{exact:true}).waitFor();
    assert(await confirm.isDisabled() && writes.filter(([method])=>method==='DELETE').length===1,
      'A pending result enabled another deletion');
    let peerWhileHeld=null;
    const routePeerStatus=()=>deleter.route(status,async route=>{
      const response=await route.fetch({url:peer+status.slice(api.length)});
      await route.fulfill({response});
    },{times:1});
    if(peer){
      await routePeerStatus();
      const [response]=await Promise.all([deleter.waitForResponse(r=>r.url()===status && r.request().method()==='GET'),check.click()]);
      const outcome=await response.json();
      if(response.ok()){
        await notice.getByText('原存档目前仍在。如仍需删除，请再次确认。',{exact:true}).waitFor();
        assert(!await check.isVisible() && await confirm.isEnabled(),'Baseline did not offer another deletion while held');
        peerWhileHeld={status:response.status(),code:null,retryBlocked:false};
      }else{
        assert(response.status()===409 && outcome.detail?.code==='archive_writer_busy','Unexpected peer lookup result');
        await dialog.getByRole('alert').getByText(/另一进程正在写入此存档/).waitFor();
        assert(await check.isEnabled() && await confirm.isDisabled(),'A live writer released the deletion guard');
        peerWhileHeld={status:response.status(),code:outcome.detail.code,retryBlocked:true};
      }
    }
    assert((await page.request.delete(gate)).ok(),'Could not release the fault fixture');
    armed=false;
    await deleter.waitForFunction(async url=>!(await(await fetch(url)).json()).archive_delete_pending,status,{timeout:8000});
    if(!peerWhileHeld || peerWhileHeld.retryBlocked){
      if(peer) await routePeerStatus();
      await check.click();
    }
    await notice.getByText('原存档目前仍在。如仍需删除，请再次确认。',{exact:true}).waitFor();
    assert(!await confirm.isDisabled() && (await page.request.get(path(a))).ok(),'Failed delete did not retain the original');
    await confirm.click();
    await dialog.waitFor({state:'hidden'});
    await row(deleter,a).waitFor({state:'detached'});
    assert((await page.request.get(path(a))).status()===404 && await entry(reader,2).isVisible(),
      'Successful retry left the deleted row or disturbed another archive');
    assert(writes.filter(([method,url])=>method==='DELETE' && url===path(a)).length===2 &&
      writes.filter(([method,url])=>method==='POST' && url===path(b)+'/next').length===1 &&
      writes.length===3 && !errors.length,'Unexpected requests or page failures');
    return {width:390,pendingBlockedRetry:true,otherOpenedAndAdvanced:true,failedDeletionRetained:true,
      explicitRetrySucceeded:true,writes:writes.length,pageErrors:errors,otherEntry:2,
      ...(peerWhileHeld?{peerWhileHeld}:{})};
  } finally {
    if(armed) await page.request.delete(gate);
    await Promise.all(contexts.map(context=>context.close()));
  }
}
