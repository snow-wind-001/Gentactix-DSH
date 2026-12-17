async (page,{front,api,sid,otherSid,baseline}) => {
  const errors=[], writes=[];
  const firstDraft='仅属于甲档本条的课堂问题。';
  const secondDraft='仅属于乙档本条的出处问题。';
  const paths=[sid,otherSid].map(id=>api+'/api/sessions/'+id);
  const read=async path=>{
    const response=await page.request.get(path);
    if (!response.ok()) throw Error('Cannot open a QA documentary archive');
    return response.json();
  };
  const original=await Promise.all(paths.map(read));
  if (original.some(row=>row.turn_count!==1 || row.chat_messages.length)) throw Error('Incorrect archive fixtures');
  page.on('pageerror', e=>errors.push(e.name));
  page.on('request', r=>{if (r.method()==='POST' && r.url().startsWith(api+'/api/sessions/')) writes.push(r.url());});
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, r=>r.abort());
  await page.goto(front+'/?backend='+api);
  const input=page.getByRole('textbox',{name:'史料问题'});
  const chatTab=page.getByTestId('analysis-tab-chat');
  const showChat=async()=>{ if (await chatTab.getAttribute('aria-expanded')!=='true') await chatTab.click(); };
  const open=async(id,entry=2)=>{
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+id+'"]').locator('.open-battle').click();
    await page.locator('.workspace-clock').getByText('史料事件 '+entry,{exact:true}).waitFor();
    await showChat();
  };
  const leave=async()=>{
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  };
  await open(sid);
  await input.fill(firstDraft);
  await leave();
  await open(otherSid);
  const secondStartedEmpty=(await input.inputValue())==='';
  const leakedFirstDraft=(await input.inputValue())===firstDraft;
  await input.fill(secondDraft);
  await leave();
  await open(sid);
  const firstRestored=(await input.inputValue())===firstDraft;
  const leakedSecondDraft=(await input.inputValue())===secondDraft;
  await page.getByRole('button',{name:'推进下一史料事件'}).click();
  await page.locator('.workspace-clock').getByText('史料事件 3',{exact:true}).waitFor();
  await showChat();
  const nextEntryStartedEmpty=(await input.inputValue())==='';
  await leave();
  await open(otherSid);
  const secondRestored=(await input.inputValue())===secondDraft;
  const a=await read(paths[0]), b=await read(paths[1]);
  if (writes.length!==1 || writes[0]!==paths[0]+'/next' || a.chat_messages.length || b.chat_messages.length || errors.length)
    throw Error('Switching drafts must not send or persist a question');
  if (baseline ? (!leakedFirstDraft || !leakedSecondDraft || nextEntryStartedEmpty) :
      (!secondStartedEmpty || !firstRestored || !secondRestored || !nextEntryStartedEmpty))
    throw Error('Unexpected question draft isolation');
  let replacedArchiveStartedEmpty=null;
  if (!baseline) {
    const binding=b.archive_identity;
    const backup=await read(paths[1]+'/export?compact=true');
    const oldProgress=await read(paths[1]+'/progress');
    let replacing=true, replacement;
    await page.route(paths[1]+'/progress', r=>replacing?r.fulfill({json:oldProgress}):r.continue());
    try {
      const removed=await page.request.delete(paths[1]+`?expected_archive_instance=${binding.instance}&expected_dataset_hash=${binding.dataset_hash}`);
      if (!removed.ok()) throw Error('The fixture could not close the old registration');
      const restored=await page.request.post(api+'/api/sessions/import',{data:{export:backup}});
      if (!restored.ok()) throw Error('The fixture could not open the replacement registration');
      replacement=await restored.json();
    } finally { replacing=false; }
    if (replacement.session_id!==otherSid || replacement.archive_identity.dataset_hash!==binding.dataset_hash ||
        replacement.archive_identity.instance===binding.instance || replacement.turn_count!==b.turn_count)
      throw Error('Fixture did not preserve the document and cursor across replacement');
    await page.getByTestId('archive-was-replaced').waitFor();
    await open(otherSid);
    replacedArchiveStartedEmpty=(await input.inputValue())==='';
    if (!replacedArchiveStartedEmpty || (await read(paths[1])).chat_messages.length || writes.length!==1 || errors.length)
      throw Error('The old draft crossed into the replacement registration');
  }
  return {secondStartedEmpty, firstRestored, secondRestored, nextEntryStartedEmpty, leakedFirstDraft, leakedSecondDraft,
    replacedArchiveStartedEmpty,savedQuestions:a.chat_messages.length+b.chat_messages.length,
    chatPosts:writes.filter(url=>url.endsWith('/chat')).length,pageErrors:errors};
}
