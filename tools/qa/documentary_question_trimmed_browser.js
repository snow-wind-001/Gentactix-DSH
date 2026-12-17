async (page,{front,api,sid,baseline}) => {
  const base = api + '/api/sessions/' + sid;
  const question = '请核对《终战诏书》的广播日期。';
  const errors = [], sent = [];
  let blockedReads = 0;
  const read = async () => {
    const reply = await page.request.get(base);
    if (!reply.ok()) throw Error('Cannot read the isolated archive');
    return reply.json();
  };
  const original = await read();
  const binding = {expected_archive_instance:original.archive_identity.instance,
    expected_dataset_hash:original.archive_identity.dataset_hash,expected_turn:original.turn_count};
  if (original.chat_messages.length) throw Error('Expected empty conversation');
  page.on('pageerror', e => errors.push(e.name));
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, r => r.abort());
  await page.goto(front+'/?backend='+api);
  await page.evaluate(id=>localStorage.setItem('gentactix-session',id),sid);
  await page.reload();
  await page.getByTestId('analysis-tab-chat').click();
  await page.route(base+'?expected_archive_instance=*', route => {
    if (sent.length===1 && !blockedReads && route.request().method()==='GET') {
      blockedReads++;
      return route.fulfill({status:503,json:{detail:'isolated lookup unavailable'}});
    }
    return route.continue();
  });
  await page.route(base+'/chat', async route => {
    sent.push(route.request().postDataJSON().question_request_id);
    if (sent.length!==1) return route.continue();
    const committed = await route.fetch({timeout:85000});
    if (!committed.ok()) throw Error('Original question was not committed');
    await route.abort('connectionreset');
  });
  const input=page.getByRole('textbox',{name:'史料问题'});
  const send=page.getByRole('button',{name:'发送',exact:true});
  await input.fill(question);
  await send.click();
  await page.getByText('未收到问答回执，保存结果尚未确认。重连后可重新打开档案查看，或用原问题重试。',{exact:true}).first().waitFor({timeout:85000});
  await page.waitForFunction(q=>document.querySelector('.chat-input input')?.value===q,question);

  // A second client can fill the recent window without acknowledging this window's receipt.
  for(let i=1;i<=20;i++) {
    const response=await page.request.post(base+'/chat',{data:{...binding,question_request_id:i.toString(16).padStart(32,'0'),
      message:`请核对课堂笔记第 ${i} 项的史料出处。`}});
    if(!response.ok()) throw Error('Could not fill the recent dialogue');
  }
  const before=await read();
  if (blockedReads!==1 || before.chat_messages.length!==40 || before.chat_messages.some(row=>row.content===question))
    throw Error('The original answer did not leave the recent dialogue');
  const [retry]=await Promise.all([page.waitForResponse(r=>r.url()===base+'/chat' && r.request().method()==='POST'),send.click()]);
  if (!retry.ok()) throw Error('The receipt replay was rejected');
  const reply=await retry.json();
  const after=await read();
  const retryReusedId=sent.length===2 && sent[0]===sent[1];
  const modelRunUnchanged=before.engine_meta.operation_id===after.engine_meta.operation_id;
  const transcriptUnchanged=JSON.stringify(before.chat_messages)===JSON.stringify(after.chat_messages);
  if (baseline ? (modelRunUnchanged || transcriptUnchanged) : (!modelRunUnchanged || !transcriptUnchanged))
    throw Error('Wrong model invocation result for the tested build');
  if (!retryReusedId || errors.length) throw Error('Receipt lookup escaped its original request');
  if (!baseline) {
    if (reply.documentary_question_receipt?.status!=='trimmed' || reply.documentary_question_receipt.request_id!==sent[0])
      throw Error('The reply is missing its committed but trimmed receipt');
    await page.getByText('这条问答此前已保存，已超出最近 20 组对话的保留范围。本次没有重新生成。',{exact:true}).first().waitFor();
    if (await input.inputValue()!=='') throw Error('A confirmed old receipt must not leave the draft as failed');
  }
  return {retryReusedId, blockedReads, visiblePairs:after.chat_messages.length/2,
    modelRunUnchanged, transcriptUnchanged, oldReceiptConfirmed:reply.documentary_question_receipt?.status==='trimmed',pageErrors:errors};
}
