async (initial,{front,api,sid,importSid,backupPath,baseline})=>{
  const browser=initial.context().browser();
  const sources=new Set([front,api]);
  const path=api+'/api/sessions/'+sid;
  const upload=api+'/api/sessions/import';
  const assert=(ok,message)=>{if(!ok) throw Error(message);};
  assert([...sources].every(value=>/^http:\/\/127\.0\.0\.1:\d+$/.test(value)),'Use the isolated archive backend');
  const contexts=[], errors=[];
  async function open(){
    const ctx=await browser.newContext({viewport:{width:390,height:844}});
    contexts.push(ctx);
    await ctx.route(url=>!sources.has(url.origin),route=>route.abort());
    const page=await ctx.newPage();
    page.on('pageerror',e=>errors.push(e.name));
    await page.goto(front+'/?backend='+api);
    return page;
  }
  try {
    const [asking,importing]=await Promise.all([open(),open()]);
    await asking.getByRole('tab',{name:/已保存战局/}).click();
    await asking.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
    await asking.getByTestId('analysis-tab-chat').click();
    const doc=await (await asking.request.get(path)).json();
    await importing.getByRole('button',{name:'导入战局',exact:true}).click();
    const dialog=importing.getByRole('dialog',{name:'导入已保存战局'});
    const confirm=dialog.getByTestId('import-confirm');
    await dialog.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(backupPath);
    await dialog.getByTestId('import-replay-details').getByText(/第 2 条/).waitFor();

    await asking.getByRole('textbox',{name:'史料问题'}).fill('请核对文书日期，取消测试。');
    const pending=asking.waitForResponse(r=>r.url()===path+'/chat'&&r.request().method()==='POST')
      .then(response=>({response}),error=>({error}));
    await asking.getByRole('button',{name:'发送',exact:true}).click();
    const progress=async()=> (await asking.request.get(path+'/progress')).json();
    const running=await asking.waitForFunction(async progressUrl=>{
      const response=await fetch(progressUrl);
      const current=await response.json();
      return current.active?current:false;
    },path+'/progress',{timeout:7000,polling:100});
    const active=await running.jsonValue();
    assert(active?.operation_id,'The public-document question is not in progress');
    let observed;
    try {
      const [commit]=await Promise.all([importing.waitForResponse(r=>r.url()===upload&&r.request().method()==='POST'),confirm.click()]);
      const result=await commit.json();
      if(baseline) {
        assert(commit.status()===409 && String(result.detail).includes('模型正在工作'),
          'Could not reproduce import waiting for the unrelated question');
        await dialog.getByTestId('import-error').filter({hasText:'模型正在工作'}).waitFor();
        assert((await importing.request.get(api+'/api/sessions/'+importSid)).status()===404,'Refusal published a backup');
        observed={importHttp:409,blockedByUnrelatedQuestion:true};
      } else {
        assert(commit.ok() && result.session_id===importSid && result.turn_count===1,'The import did not preserve its archive and entry');
        await dialog.waitFor({state:'hidden'});
        await importing.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
        await importing.getByTestId('analysis-tab-history').click();
        await importing.getByTestId('archive-commentary').getByRole('heading',{name:'DSH 讲解 · 模型生成'}).waitFor();
        const exact=commit.request().postDataJSON();
        const repeat=await importing.request.post(upload,{data:exact});
        assert(repeat.ok() && JSON.stringify(await repeat.json())===JSON.stringify(result),
          'The same import could not return its original receipt while a question was running');
        const receipt=await importing.request.get(`${upload}/receipts/${importSid}/${exact.import_request_id}`);
        const saved=await receipt.json();
        assert(receipt.ok() && saved.state==='ready' && saved.receipt.archive_identity.instance===result.archive_identity.instance,
          'The model-independent receipt changed registration');
        observed={importHttp:200,originalReceiptReused:true,openedEntry:2};
      }
      assert((await progress()).active,'Import interrupted or delayed past the unrelated question');
    } finally {
      const stopped=await asking.request.post(path+'/cancel',{data:{operation_id:active.operation_id}});
      assert(stopped.ok() && (await stopped.json()).accepted,'The isolated question should remain cancellable');
    }
    const completion=await pending;
    if(completion.error) throw completion.error;
    const cancelled=completion.response;
    const final=await (await asking.request.get(path)).json();
    assert(cancelled.status()===409 && (await cancelled.json()).detail?.code==='documentary_annotation_cancelled' &&
      final.turn_count===doc.turn_count && JSON.stringify(final.chat_messages)===JSON.stringify(doc.chat_messages) &&
      JSON.stringify(final.history_commentary)===JSON.stringify(doc.history_commentary) && !errors.length,
      'Cancellation or import changed the unrelated document');
    return {...observed,questionWasStillRunning:true,unrelatedArchiveUnchanged:true,pageErrors:errors};
  } finally { for(const ctx of contexts.reverse()) await ctx.close(); }
}
