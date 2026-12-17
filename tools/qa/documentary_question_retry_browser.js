async (page,{front,api,sid,baseline,reloadQuestions}) => {
  const questions = ['请核对这份公开文书的日期。', '请说明这份公开文书的公布来源。'];
  const undelivered = '请核对这份公开文书的标题。';
  const archiveUrl = api + '/api/sessions/' + sid;
  const path = archiveUrl + '/chat';
  const sent = [];
  const errors = [];
  const blockedReads = [];
  let toBlock = null;
  const snapshot = async () => {
    const response = await page.request.get(archiveUrl);
    if (!response.ok()) throw Error('Could not read the isolated documentary archive');
    return response.json();
  };
  const first = await snapshot();
  if (first.chat_messages.length) throw Error('Expected a fresh public documentary archive');
  await page.setViewportSize({width:390,height:844});
  page.on('pageerror',e => errors.push(e.name));
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, r => r.abort());
  await page.goto(front + '/?backend=' + api);
  await page.evaluate(id => localStorage.setItem('gentactix-session',id), sid);
  await page.reload();
  await page.getByTestId('analysis-tab-chat').click();
  await page.route(archiveUrl+'?expected_archive_instance=*', async route => {
    if (toBlock && route.request().method()==='GET') {
      blockedReads.push(toBlock);
      toBlock=null;
      return route.fulfill({status:503,json:{detail:'isolated receipt lookup unavailable'}});
    }
    await route.continue();
  });
  await page.route(path, async route => {
    const payload=route.request().postDataJSON();
    if (!payload) return route.continue();
    const previous=sent.some(attempt=>attempt.message===payload.message);
    sent.push(payload);
    if (previous) return route.continue();
    if (payload.message!==undelivered) {
      const committed=await route.fetch();
      if (!committed.ok()) throw Error('Original answer was not saved');
    }
    toBlock=payload.question_request_id;
    await route.abort('connectionreset');
  });
  const input = page.getByRole('textbox',{name:'史料问题'});
  const send = page.getByRole('button',{name:'发送',exact:true});
  const progress = page.getByTestId('operation-progress');
  const submitWithoutReceipt = async question => {
    await input.fill(question);
    await send.click();
    await page.getByText('未收到问答回执，保存结果尚未确认。重连后可重新打开档案查看，或用原问题重试。',{exact:true}).first().waitFor();
    await page.waitForFunction(q=>document.querySelector('.chat-input input')?.value===q,question);
    if (await progress.getAttribute('data-state')!=='unconfirmed') throw Error('Receipt should be unresolved');
  };
  for (const question of questions) await submitWithoutReceipt(question);
  const before = await snapshot();
  if (before.chat_messages.length!==4 || sent.length!==2 || blockedReads.length!==2)
    throw Error('Both answers must commit once with independent missing receipts');

  const reload = async () => {
    const posts=sent.length;
    await page.reload();
    await page.getByTestId('analysis-tab-chat').click();
    await input.waitFor();
    if (sent.length!==posts) throw Error('Reload resubmitted a question without user action');
  };
  if (reloadQuestions) await reload();

  const finish = async (text, method='POST') => {
    await input.fill(text);
    const [reply] = await Promise.all([page.waitForResponse(r=>r.request().method()===method &&
      (method==='POST' ? r.url()===path : r.url().startsWith(archiveUrl+'?expected_archive_instance='))),send.click()]);
    if (!reply.ok()) throw Error('Explicit submit failed');
    await page.waitForFunction(()=>document.querySelector('.chat-input input')?.disabled===false);
    return snapshot();
  };
  const unchanged = (record) => record.engine_meta.operation_id===before.engine_meta.operation_id &&
      JSON.stringify(record.chat_messages)===JSON.stringify(before.chat_messages);
  if (reloadQuestions && !baseline) {
    const stored=async()=>page.evaluate(()=>Object.entries(sessionStorage)
      .filter(([key])=>key.startsWith('gentactix-documentary-question:')));
    const tickets=await stored();
    if (tickets.length!==2 || tickets.some(([key,id])=>!key.includes(before.archive_identity.instance) ||
      questions.some(text=>key.includes(text)) || !sent.some(row=>row.question_request_id===id)))
      throw Error('Persisted tickets contain unexpected data or are not scoped to the archive');
    for (const text of questions) {
      await input.fill(text);
      const [receipt]=await Promise.all([page.waitForResponse(r=>r.url().startsWith(archiveUrl+'?expected_archive_instance=') &&
        r.request().method()==='GET'),send.click()]);
      if (!receipt.ok()) throw Error('Reloaded question did not use its read-only receipt');
      await page.getByText('未收到问答回执，已从存档恢复本次回答。',{exact:true}).first().waitFor();
      await page.waitForFunction(()=>document.querySelector('.chat-input input')?.disabled===false);
      if (sent.length!==2 || !unchanged(await snapshot()))
        throw Error('Reopening a saved answer submitted another question');
    }
    await reload();
    const explicitNew=await finish(questions[0]);
    if (sent.length!==3 || sent.slice(0,2).some(row=>row.question_request_id===sent[2].question_request_id) ||
      explicitNew.chat_messages.length!==before.chat_messages.length+2)
      throw Error('Confirming an old receipt prevented a deliberate new question');
    await submitWithoutReceipt(undelivered);
    if (sent.length!==4 || (await snapshot()).chat_messages.length!==explicitNew.chat_messages.length)
      throw Error('The undelivered test question reached the server');
    await reload();
    const after=await finish(undelivered);
    if (sent.length!==5 || sent[3].question_request_id!==sent[4].question_request_id ||
      after.chat_messages.length!==explicitNew.chat_messages.length+2 || (await stored()).length || errors.length)
      throw Error('Explicit retry of an undelivered request lost its receipt or duplicated an answer');
    return {reloadSubmittedAutomatically:false, recoveredReadOnly:2, deliberateRepeatGotNewId:true,
      keptUndeliveredRequestId:true, noQuestionTextInRetryStorage:true, clearedConfirmedTickets:true, pageErrors:errors};
  }
  const afterA = await finish(questions[0]);
  const afterB = await finish(questions[1],baseline?'POST':'GET');
  const retryAReused = sent[0].question_request_id===sent[2].question_request_id;
  const retryBReused = sent[1].question_request_id===sent[3]?.question_request_id;
  const retryBRecoveredReadOnly = sent.length===3;
  const bound=sent.every(attempt=>attempt.expected_archive_instance===before.archive_identity.instance &&
    attempt.expected_dataset_hash===before.archive_identity.dataset_hash && attempt.expected_turn===before.turn_count);
  if (!bound || errors.length || sent.length!==(baseline?4:3)) throw Error('Receipt recovery left its expected archive scope');
  if (baseline) {
    if (retryAReused || retryBReused || afterB.chat_messages.length!==8)
      throw Error('Baseline did not reproduce the lost identities');
  } else if (!retryAReused || !retryBRecoveredReadOnly || !unchanged(afterA) || !unchanged(afterB)) {
    throw Error('A retry duplicated a committed answer or started another model run');
  }
  const previousCount=sent.length;
  const explicitNew = await finish(questions[0]);
  const deliberateRepeatGotNewId=sent.length===previousCount+1 &&
    !sent.slice(0,previousCount).some(row=>row.question_request_id===sent[previousCount].question_request_id);
  if (!deliberateRepeatGotNewId || explicitNew.chat_messages.length!==afterB.chat_messages.length+2 ||
      explicitNew.engine_meta.operation_id===afterB.engine_meta.operation_id)
    throw Error('The user must still be able to explicitly ask the same question anew');
  return {blockedReads:blockedReads.length, retryAReused, retryBReused, retryBRecoveredReadOnly,
    questionCountBeforeRetry:before.chat_messages.length/2, questionCountAfterRetry:afterB.chat_messages.length/2,
    retriesDidNotRegenerate:unchanged(afterA)&&unchanged(afterB),deliberateRepeatGotNewId,pageErrors:errors};
}
