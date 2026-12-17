async (original,{front,api,sid,manualSid,supersededSid,reloadSid,baseline})=>{
  const errors=[];
  const contexts=[];
  const browser=original.context().browser();
  async function test(id, mode) {
    const context=await browser.newContext({viewport:{width:390,height:844}});
    contexts.push(context);
    const page=await context.newPage();
    page.on('pageerror',e=>errors.push(e.name));
    await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
    const path=api+'/api/sessions/'+id;
    const read=async()=>{
      const result=await page.request.get(path);
      if(!result.ok()) throw Error('Cannot read the isolated review archive');
      return result.json();
    };
    const original=await read();
    const archive=original.archive_identity;
    const attempts=[];
    let attemptsToRead=0, first, reopening=false;
    await page.goto(front+'/?backend='+api);
    await page.getByRole('tab',{name:/已保存战局/}).click();
    await page.locator('[data-session-id="'+id+'"]').locator('.open-battle').click();
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    const control=page.getByRole('button',{name:/呼叫总参谋长复盘/});
    const start=async()=>{
      if(!await control.isVisible()) await page.getByTestId('top-controls').click();
      await control.click();
    };
    const show=async text=>{
      const tab=page.getByTestId('analysis-tab-review');
      if(await tab.getAttribute('aria-expanded')!=='true') await tab.click();
      const generated=text.match(/文书出处复核第 \d+ 次。/)?.[0];
      if(!generated) throw Error('Review must contain the fixture’s explanatory paragraph');
      await page.locator('.review article').filter({hasText:generated}).waitFor();
    };
    await page.route(path+'?expected_archive_instance=*',r=>{
      if(reopening || attempts.length!==1 || r.request().method()!=='GET') return r.continue();
      attemptsToRead++;
      return mode==='auto' ? r.continue() : r.fulfill({status:503,json:{detail:'isolated receipt lookup unavailable'}});
    });
    await page.route(path+'/review',async r=>{
      const body=r.request().postDataJSON();
      attempts.push(body.review_request_id);
      if(body.expected_archive_instance!==archive.instance || body.expected_dataset_hash!==archive.dataset_hash ||
          body.expected_turn!==1 || !/^[a-f0-9]{32}$/.test(body.review_request_id))
        throw Error('Review request does not match its original archive');
      if(attempts.length!==1) return r.continue();
      const answered=await r.fetch();
      if(!answered.ok()) throw Error('The first review did not commit');
      first=await answered.json();
      await r.abort('connectionreset');
    });
    await start();
    if(mode==='auto') {
      await page.getByText('未收到复盘回执，已从存档恢复本次复盘。',{exact:true}).first().waitFor();
      await show(first.review.text);
      if(attempts.length!==1 || attemptsToRead!==1 || (await read()).review.request_id!==attempts[0])
        throw Error('Read-only recovery generated a second review');
      const [again]=await Promise.all([page.waitForResponse(r=>r.url()===path+'/review'&&r.request().method()==='POST'),start()]);
      if(!again.ok()) throw Error('Could not deliberately request a new review');
      const fresh=await read();
      if(attempts.length!==2 || attempts[1]===attempts[0] || fresh.review.audit.artifact_id===first.review.audit.artifact_id)
        throw Error('A deliberate request for another review should create a new result');
      return {readOnlyRecovery:true, deliberateNewReview:true};
    }

    await page.getByText('未收到复盘回执，保存结果尚未确认。可重新打开档案查看，或重试核对本次复盘。',{exact:true}).first().waitFor();
    if(mode==='superseded') {
      const newer=await page.request.post(path+'/review',{data:{expected_archive_instance:archive.instance,
        expected_dataset_hash:archive.dataset_hash,expected_turn:1,review_request_id:'f'.repeat(32)}});
      if(!newer.ok()) throw Error('The other client could not save its newer review');
    }
    if(mode==='reload') {
      reopening=true;
      await page.reload();
      await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
      if(attempts.length!==1) throw Error('Reload submitted a review without user action');
    }
    const before=await read();
    if(mode==='reload' && !baseline) {
      await start();
      await page.getByText('未收到复盘回执，已从存档恢复本次复盘。',{exact:true}).first().waitFor();
      await show(before.review.text);
      const after=await read();
      if(attempts.length!==1 || before.review.audit.artifact_id!==after.review.audit.artifact_id ||
        before.engine_meta.operation_id!==after.engine_meta.operation_id)
        throw Error('Reopening did not confirm the saved review without writing');
      await page.reload();
      await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
      const [newReview]=await Promise.all([page.waitForResponse(r=>r.url()===path+'/review'&&r.request().method()==='POST'),start()]);
      if(!newReview.ok() || attempts.length!==2 || attempts[1]===attempts[0] ||
        (await read()).review.audit.artifact_id===after.review.audit.artifact_id)
        throw Error('Confirmed receipt survived a second reload or blocked a deliberate new review');
      return {reloadSubmittedAutomatically:false, readOnlyConfirmation:true, noAdditionalModelRun:true,
        deliberateNewReviewAfterConfirmation:true};
    }
    const [retry]=await Promise.all([page.waitForResponse(r=>r.url()===path+'/review'&&r.request().method()==='POST'),start()]);
    if(!retry.ok()) throw Error('The existing receipt was rejected');
    const recovered=await retry.json();
    if(mode==='superseded') await page.getByText('这次复盘此前已保存。当前显示较新的复盘，本次没有重新生成。',{exact:true}).first().waitFor();
    const after=await read();
    if(mode==='reload' && baseline) {
      if(attempts.length!==2 || attempts[1]===attempts[0] ||
        before.review.audit.artifact_id===after.review.audit.artifact_id || before.engine_meta.operation_id===after.engine_meta.operation_id)
        throw Error('Baseline did not reproduce review regeneration after reload');
      return {reloadSubmittedAutomatically:false, reusedReceipt:false, duplicateModelRun:true};
    }
    await show(before.review.text);
    const expected=mode==='superseded'?'superseded':'current';
    if(attemptsToRead!==1 || attempts.length!==2 || attempts[1]!==attempts[0] ||
      recovered.documentary_review_receipt?.status!==expected ||
      before.review.audit.artifact_id!==after.review.audit.artifact_id || before.engine_meta.operation_id!==after.engine_meta.operation_id)
      throw Error('Retry regenerated a review or displaced an already committed result');
    return {sameRequestId:true, receipt:expected, noAdditionalModelRun:true};
  }
  try {
    const automatic=await test(sid,'auto');
    const manual=await test(manualSid,'manual');
    const superseded=await test(supersededSid,'superseded');
    const reload=await test(reloadSid,'reload');
    if(errors.length) throw Error('Unexpected browser errors');
    return {automatic,manual,superseded,reload,pageErrors:errors};
  } finally { for(const context of contexts.reverse()) await context.close(); }
}
