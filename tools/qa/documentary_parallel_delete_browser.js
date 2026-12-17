async (initial,{front,api,sid,deleteSid})=>{
  const browser=initial.context().browser();
  const asking=api+'/api/sessions/'+sid;
  const deleting=api+'/api/sessions/'+deleteSid;
  const origins=new Set([front,api]);
  const assert=(ok,message)=>{if(!ok) throw Error(message);};
  assert([...origins].every(value=>/^http:\/\/127\.0\.0\.1:\d+$/.test(value)),'Use the isolated archive backend');
  const contexts=[],errors=[];
  async function open(){
    const context=await browser.newContext({viewport:{width:390,height:844}});
    contexts.push(context);
    await context.route(url=>!origins.has(url.origin),route=>route.abort());
    const page=await context.newPage();
    page.on('pageerror',error=>errors.push(error.name));
    await page.goto(front+'/?backend='+api);
    await page.getByRole('tab',{name:/已保存战局/}).click();
    return page;
  }
  try {
    const [a,b]=await Promise.all([open(),open()]);
    await a.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
    await a.getByTestId('analysis-tab-chat').click();
    await b.locator('[data-session-id="'+deleteSid+'"]').locator('.delete-battle').click();
    await a.getByRole('textbox',{name:'史料问题'}).fill('请核对文书日期，取消测试。');
    const ended=a.waitForResponse(r=>r.url()===asking+'/chat'&&r.request().method()==='POST')
      .then(response=>({response}),error=>({error}));
    await a.getByRole('button',{name:'发送',exact:true}).click();
    const active=await (await a.waitForFunction(async url=>{
      const status=await (await fetch(url)).json();
      return status.active?status:false;
    },asking+'/progress',{timeout:7000,polling:100})).jsonValue();
    assert(active.operation_id,'The public document question did not start');
    let deletes=0,committed;
    b.on('request',r=>{if(r.method()==='DELETE') deletes++;});
    try {
      const modal=b.getByRole('dialog',{name:'删除已保存战局'});
      await b.route(url=>url.href.startsWith(deleting+'?'),async route=>{
        if(route.request().method()!=='DELETE') return route.continue();
        const result=await route.fetch();
        committed=result.status();
        await route.abort('connectionreset');
      });
      await modal.getByRole('button',{name:'确认删除',exact:true}).click();
      await modal.getByRole('alert').filter({hasText:'未收到删除结果'}).waitFor();
      assert(committed===200 && deletes===1,'The first deletion must commit once and lose its reply');
      const checked=b.waitForResponse(r=>r.url()===deleting+'/progress?check=deletion'&&r.request().method()==='GET');
      await modal.getByRole('button',{name:'核对删除结果',exact:true}).click();
      const missing=await checked;
      assert(missing.status()===404 && (await missing.json()).detail?.session_id===deleteSid,'The lookup did not confirm the same archive');
      await modal.waitFor({state:'hidden'});
      await b.locator('[data-session-id="'+deleteSid+'"]').waitFor({state:'hidden'});
      assert(deletes===1 && !(await b.getByTestId('pending-fixed-deletions').count()) &&
        (await (await a.request.get(asking+'/progress')).json()).operation_id===active.operation_id,
        'Deletion replayed, left a pending ticket, or stopped the other question');
    } finally {
      const response=await a.request.post(asking+'/cancel',{data:{operation_id:active.operation_id}});
      assert(response.ok() && (await response.json()).accepted,'The unrelated question should still be cancellable');
    }
    const complete=await ended;
    if(complete.error) throw complete.error;
    assert(complete.response.status()===409 && (await complete.response.json()).detail?.code==='documentary_annotation_cancelled',
      'The unrelated question did not end as cancelled');
    assert(!errors.length,'Unexpected page exception');
    return {deleteHttp:200,deleteRequests:deletes,readOnlyConfirmation:true,questionWasStillRunning:true,pageErrors:errors};
  } finally { for(const context of contexts.reverse()) await context.close(); }
}
