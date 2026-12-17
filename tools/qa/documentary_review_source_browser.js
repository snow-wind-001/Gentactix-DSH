async (page,{front,api,sid,shot,baseline})=>{
  const errors=[], writes=[];
  const path=api+'/api/sessions/'+sid;
  page.on('pageerror',e=>errors.push(e.name));
  page.on('request',r=>{if(r.method()==='POST' && r.url().startsWith(path)) writes.push(r.url());});
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const read=async()=>{
    const response=await page.request.get(path);
    if(!response.ok()) throw Error('Cannot read the isolated source archive');
    return response.json();
  };
  const original=await read();
  const archive=original.archive_identity;
  const created=await page.request.post(path+'/review',{data:{expected_turn:1,
    expected_archive_instance:archive.instance,expected_dataset_hash:archive.dataset_hash,review_request_id:'2'.repeat(32)}});
  if(!created.ok()) throw Error('Cannot create the isolated review');
  const reviewed=(await created.json()).review;
  if(reviewed.archive_context?.cursor!==1 || reviewed.archive_context.dataset_hash!==archive.dataset_hash ||
      reviewed.text.includes('状态核对摘要（程序生成）')) throw Error('The review was not saved separately as commentary');
  await page.goto(front+'/?backend='+api);
  await page.evaluate(id=>localStorage.setItem('gentactix-session',id),sid);
  await page.reload();
  const tab=page.getByTestId('analysis-tab-review');
  const source=page.getByTestId('review-archive-context');
  const show=async()=>{if(await tab.getAttribute('aria-expanded')!=='true') await tab.click();};
  await show();
  await page.getByRole('heading',{name:'史料复盘 · 模型解读',exact:true}).waitFor();
  await source.getByText('复盘依据第 2 条史料',{exact:true}).waitFor();
  if(await source.getByText(/当前阅读第/).isVisible()) throw Error('The review currently belongs to the open entry');
  await page.getByRole('button',{name:'推进下一史料事件',exact:true}).click();
  await page.locator('.workspace-clock').getByText('史料事件 3',{exact:true}).waitFor();
  await show();
  await source.getByText('复盘依据第 2 条史料',{exact:true}).waitFor();
  await source.getByText('当前阅读第 3 条',{exact:true}).waitFor();
  if(shot) await page.screenshot({path:shot});
  const origin=source.getByRole('button',{name:'查看复盘所依据的史料'});
  const back=page.getByRole('button',{name:'返回本次复盘',exact:true});
  const saved=page.getByRole('button',{name:'返回已保存位置',exact:true});
  const heading=page.getByTestId('archival-preview-heading');
  const isSource=r=>r.url().startsWith(path+'/history-events/1?')&&r.request().method()==='GET';
  async function returnToReview(useCurrentFocus=false) {
    if(useCurrentFocus) {
      await page.waitForFunction(()=>document.activeElement?.textContent.trim()==='返回本次复盘');
      await page.keyboard.press('Enter');
    } else await back.press('Enter');
    await origin.waitFor();
    await page.waitForFunction(()=>document.activeElement?.textContent.trim()==='查看复盘所依据的史料');
    await source.getByText('当前阅读第 3 条',{exact:true}).waitFor();
  }
  const [readSource]=await Promise.all([
    page.waitForResponse(isSource), origin.press('Enter'),
  ]);
  if(!readSource.ok()) throw Error('The source link should open a read-only preview');
  await heading.getByText('只读预览 · 第 2 条',{exact:true}).waitFor();
  if(baseline) {
    await saved.waitFor();
    if(await back.count()) throw Error('Baseline unexpectedly has a return-to-review control');
    return {reviewEntry:2,readingEntry:3,originOpenedReadOnly:true,returnToReviewMissing:true,pageErrors:errors};
  }
  if(shot) await page.screenshot({path:shot.replace('.png','-return.png')});
  const narrowButton=await back.boundingBox();
  if(!narrowButton || narrowButton.x<0 || narrowButton.x+narrowButton.width>390) throw Error('Return controls overflow at 390 pixels');
  await returnToReview();

  let failNext=true, rejected=0;
  await page.route(path+'/history-events/1?*',async route=>{
    if(!failNext) return route.continue();
    failNext=false; rejected++;
    return route.fulfill({status:503,json:{detail:'QA isolated archive read unavailable'}});
  });
  await origin.press('Enter');
  await page.locator('.history-replay').getByRole('alert').filter({hasText:'QA isolated archive read unavailable'}).waitFor();
  if(rejected!==1 || await heading.count()) throw Error('The preview failure was not rendered distinctly');
  await returnToReview(true);

  await page.setViewportSize({width:1440,height:950});
  let release;
  const gate=new Promise(resolve=>{release=resolve;});
  await page.route(path+'/history-events/1?*',async route=>{await gate; await route.continue();});
  await origin.press('Enter');
  await page.getByText('正在读取史料条目…',{exact:true}).waitFor();
  await back.focus();
  release();
  await heading.waitFor();
  if(!await back.evaluate(el=>document.activeElement===el)) throw Error('The loaded preview removed the focused return control');
  if(shot) await page.screenshot({path:shot.replace('.png','-return-wide.png')});
  await returnToReview();

  let startCancelled, resumeCancelled;
  const cancelledStarted=new Promise(resolve=>{startCancelled=resolve;});
  const cancelledGate=new Promise(resolve=>{resumeCancelled=resolve;});
  await page.route(path+'/history-events/1?*', async route=>{
    startCancelled();
    await cancelledGate;
    await route.abort();
  },{times:1});
  await origin.press('Enter');
  await cancelledStarted;
  const cancel=page.getByRole('button',{name:'取消读取史料条目',exact:true});
  await cancel.press('Enter');
  resumeCancelled();
  await returnToReview(true);

  await origin.press('Enter');
  await heading.waitFor();
  await saved.press('Enter');
  await page.getByText(/^史料重现 · 3 \/ /).waitFor();
  if(await back.count()) throw Error('Returning to the saved position left a stale review link');
  const current=await read();
  if(current.turn_count!==2 || JSON.stringify(current.review)!==JSON.stringify(reviewed) ||
      writes.length!==1 || writes[0]!==path+'/next' || errors.length)
    throw Error('Review preview changed the saved position or review');

  const question=await page.request.post(path+'/chat',{data:{message:'请核对这份公开文书的日期。',expected_turn:2,
    expected_archive_instance:archive.instance,expected_dataset_hash:archive.dataset_hash,question_request_id:'3'.repeat(32)}});
  if(!question.ok()) throw Error('Could not prepare the independent question return regression');
  const expectedQuestion=await read();
  await page.reload();
  await page.getByTestId('analysis-tab-chat').click();
  const questionSource=page.getByTestId('chat-archive-context').getByRole('button');
  await questionSource.press('Enter');
  await heading.getByText('只读预览 · 第 3 条',{exact:true}).waitFor();
  await page.getByRole('button',{name:'返回本次问答',exact:true}).press('Enter');
  await questionSource.waitFor();
  await page.waitForFunction(()=>document.activeElement?.getAttribute('data-archive-source-kind')==='context');
  const final=await read();
  if(final.turn_count!==2 || JSON.stringify(final.chat_messages)!==JSON.stringify(expectedQuestion.chat_messages) ||
      JSON.stringify(final.review)!==JSON.stringify(reviewed) || writes.length!==1 || errors.length)
    throw Error('Returning to a question changed the saved archive');
  return {reviewEntry:reviewed.archive_context.cursor+1,readingEntry:current.turn_count+1,
    battleLedgerNotDisplayed:true,originOpenedReadOnly:true,reviewFocusRestored:true,
    returnedAfterReadFailure:true,returnFocusPreservedThroughResponse:true,savedPositionStillAvailable:true,
    returnedAfterExplicitCancel:true,questionReturnStillRestoresFocus:true,viewportWidths:[390,1440],
    noUnexpectedWrites:true,pageErrors:errors};
}
