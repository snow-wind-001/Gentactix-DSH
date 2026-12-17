async (page,{front,api,sid}) => {
  const path=api+'/api/sessions/'+sid;
  const errors=[];
  const oldQuestion='请核对旧阅读进度的文书日期。';
  const newQuestion='请核对重新打开的文书出处。';
  const read=async (suffix='') => {
    const response=await page.request.get(path+suffix);
    if (!response.ok()) throw Error('Cannot read the isolated documentary session');
    return response.json();
  };
  const source=await read();
  const previousProgress=await read('/progress');
  if (source.turn_count!==0 || source.chat_messages.length!==0) throw Error('Expected a fresh first source entry');
  const original={expected_archive_instance:source.archive_identity.instance,
    expected_dataset_hash:source.archive_identity.dataset_hash,expected_turn:0};
  const open=async () => {
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    await page.getByTestId('analysis-tab-chat').click();
  };
  const send=async question => {
    await page.getByRole('textbox',{name:'史料问题'}).fill(question);
    await page.getByRole('button',{name:'发送',exact:true}).click();
  };
  page.on('pageerror',error=>errors.push(error.name));
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  await page.goto(front+'/?backend='+api);
  await open();
  let shield=false, replaced, blocked, posted=0;
  await page.route(path+'/progress',r=>shield?r.fulfill({json:previousProgress}):r.continue());
  await page.route(path+'/chat',async route=>{
    posted++;
    if (posted!==1) return route.continue();
    shield=true;
    try {
      const body=route.request().postDataJSON();
      if (body.expected_archive_instance!==original.expected_archive_instance ||
          body.expected_turn!==original.expected_turn || body.message!==oldQuestion)
        throw Error('The old window was not using its original archive context');
      const reset=await page.request.post(path+'/init',{data:original});
      if (!reset.ok()) throw Error('The owner could not restart this source archive');
      replaced=await reset.json();
      const response=await route.fetch();
      blocked=response.status();
      await route.fulfill({response});
    } finally { shield=false; }
  });
  await send(oldQuestion);
  await page.getByTestId('archive-was-replaced').waitFor();
  const before=await read();
  if (blocked!==409 || before.chat_messages.length || replaced.turn_count!==source.turn_count ||
      replaced.archive_identity.dataset_hash!==source.archive_identity.dataset_hash ||
      replaced.archive_identity.instance===source.archive_identity.instance)
    throw Error('The old window was allowed to write into a restarted archive');

  await open();
  await send(newQuestion);
  await page.locator('.chat-log .msg.assistant').waitFor();
  const after=await read();
  if (posted!==2 || after.chat_messages.length!==2 || after.chat_messages[0].content!==newQuestion || errors.length)
    throw Error('The fresh window did not save exactly its new question');
  return {staleQuestionHttp:blocked, sameCursorAndSource:true, newArchiveInstance:true,
    oldQuestionDidNotCommit:true, reopenedQuestionCommitted:true,pageErrors:errors};
}
