// Browser half of the full fixed-reader lifecycle probe. No model or executor.
async (page, action) => {
  const api=await page.evaluate(()=>window.gentactix?.backendUrl || new URLSearchParams(location.search).get('backend'));
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api || ''),'Use the isolated fixed-reader backend');
  const health=await(await page.request.get(api+'/api/health')).json();
  assert(health.status==='ok' && health.runtime?.enabled===false && !health.harness_started,'Expected isolated reader');
  await page.setViewportSize({width:action.width ?? 390,height:action.width ? 950 : 844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const writes=[],errors=[];
  page.on('request',r=>{if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method()))writes.push(r);});
  page.on('pageerror',e=>errors.push(e.message));
  const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const mappedEntry=n=>page.getByTestId('fixed-archive-map-entry').getByText(`地图为已保存第 ${n} 条`,{exact:true});
  const advance=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const identityMatches=(snapshot,expected)=>snapshot.archive_identity?.instance===expected.instance &&
    snapshot.archive_identity?.dataset_hash===expected.dataset_hash;
  const frameMatches=(snapshot, turn)=>snapshot.turn_count===turn && snapshot.archive_progress?.entry===turn+1 &&
    snapshot.archive_progress.total===67 && snapshot.archive_progress.version==='2.3.26' &&
    snapshot.settings?.history_source_only===true && !snapshot.afsim;
  if(action.phase==='begin'){
    const search=page.getByRole('textbox',{name:'搜索战役'});
    const source=page.getByRole('button',{name:'阅读固定史料',exact:true});
    const start=page.getByTestId('launch-start');
    const inventoryPath=url=>url.origin===api && url.pathname==='/api/history-archives';
    const edition=page.locator('#replay-source-version');
    await search.fill('万家岭');
    await page.locator('.battle-option').first().click();
    let inventory;
    if(action.inventoryRetry) {
      let release, served, finished;
      const gate=new Promise(resolve=>{release=resolve;});
      const reached=new Promise(resolve=>{served=resolve;});
      const done=new Promise(resolve=>{finished=resolve;});
      await page.route(inventoryPath,async route=>{
        try {
          const reply=await route.fetch();
          served(reply.status());
          await gate;
          await route.fulfill({response:reply}).catch(()=>{});
        } catch { served(0); } finally { finished(); }
      },{times:1});
      const retry=page.getByRole('button',{name:'重新读取',exact:true});
      const battle=page.locator('#draft-battle');
      let omitted, older, waitMs;
      try {
        const since=Date.now();
        await source.click();
        assert(await reached===200,'The slow inventory did not reach the real fixed archive API');
        await page.getByRole('alert').filter({hasText:'回溯版本读取超时'}).waitFor({timeout:11000});
        waitMs=Date.now()-since;
        assert(await start.isDisabled() && !writes.length,'An unresolved list enabled launch or saved progress');
        const originalBattle=await battle.inputValue();
        await page.getByRole('button',{name:'返回选择',exact:true}).press('Enter');
        assert(await search.inputValue()==='万家岭','Returning from timeout lost the search');
        await source.press('Enter');
        assert(await battle.inputValue()===originalBattle,'The timeout changed the selected archive');

        // Return a real current inventory with one older, unrelated edition
        // marked unavailable to expose a second manual refresh action.
        await page.route(inventoryPath,async route=>{
          const response=await route.fetch();
          const data=await response.json();
          older=data.versions[1]?.version;
          omitted=data.versions.slice(2).find(v=>v.version!=='2.3.26')?.version;
          if(response.ok() && older && omitted) {
            await route.fulfill({json:{...data,versions:data.versions.filter(v=>v.version!==omitted),
              unavailable_versions:[...data.unavailable_versions,omitted]},
              headers:{'access-control-allow-origin':new URL(page.url()).origin}});
          } else await route.fulfill({response});
        },{times:1});
        await retry.press('Enter');
        await page.getByTestId('unavailable-archive-editions').waitFor();
        assert(!!older && !!omitted && !await edition.locator(`option[value="${omitted}"]`).count(),
          'The partial inventory exposed the unavailable version as readable');
        await page.waitForFunction(()=>document.activeElement?.id==='replay-source-version');
        await edition.selectOption(older);
      } finally { release(); await done; }
      assert(await edition.inputValue()===older && !await edition.locator(`option[value="${omitted}"]`).count(),
        'A late inventory response displaced the current selection');
      await page.route(inventoryPath,route=>route.abort(),{times:1});
      await retry.press('Enter');
      await page.getByRole('alert').filter({hasText:'回溯版本读取失败'}).waitFor();
      assert(await start.isDisabled() && !writes.length,'A failed refresh enabled launch or saved progress');
      await page.waitForFunction(()=>document.activeElement?.textContent?.trim()==='重新读取');
      await page.keyboard.press('Enter');
      await edition.locator(`option[value="${omitted}"]`).waitFor({state:'attached'});
      await page.waitForFunction(()=>document.activeElement?.id==='replay-source-version');
      assert(await edition.inputValue()===older,'Retry silently replaced a still-readable manual selection');
      inventory={waitMs,retryOffered:true,lateResponseIgnored:true,searchRetained:true,
        chosenVersionRetained:older,temporaryFailureRefocusedRetry:true,keyboardRetryRestored:true};
    } else await source.click();
    await edition.locator('option[value="2.3.26"]').waitFor({state:'attached'});
    await edition.selectOption('2.3.26');
    let comparison;
    if(action.archiveComparison) {
      const overview=page.getByTestId('archive-objective-overview');
      const summary=page.getByText('查看本版勘误与目标出处',{exact:true});
      const retry=overview.getByRole('button',{name:'重试核对',exact:true});
      const activeEdition=overview.getByTestId('comparison-current-edition');
      const endpoint=url=>url.origin===api && url.pathname==='/api/history-archives/comparison';
      const holdComparison=async match=>{
        let release, served, finished;
        const gate=new Promise(resolve=>{release=resolve;});
        const reached=new Promise(resolve=>{served=resolve;});
        const done=new Promise(resolve=>{finished=resolve;});
        await page.route(match,async route=>{
          try {
            const reply=await route.fetch();
            served(reply.status());
            await gate;
            await route.fulfill({response:reply}).catch(()=>{});
          } catch { served(0); } finally { finished(); }
        },{times:1});
        return {release,reached,done};
      };
      const withoutField=async field=>{
        await page.route(endpoint,async route=>{
          const reply=await route.fetch();
          const data=await reply.json();
          delete data[field];
          await route.fulfill({status:reply.status(),json:data,
            headers:{'access-control-allow-origin':new URL(page.url()).origin}});
        },{times:1});
      };
      const slow=await holdComparison(endpoint);
      try {
        const since=Date.now();
        await summary.press('Enter');
        assert(await slow.reached===200,'The slow comparison did not reach the real archive API');
        await overview.getByRole('status').filter({hasText:'核对目标资料登记超时'}).waitFor({timeout:11000});
        assert(await start.isEnabled() && !writes.length,'Optional provenance prevented archive opening or wrote a checkpoint');
        comparison={retryOffered:true,waitMs:Date.now()-since,readingStillAvailable:true};
        await withoutField('unreadable_newer_versions');
        await retry.press('Enter');
        await overview.getByRole('status').filter({hasText:'暂不能核对目标资料登记'}).waitFor();
        await page.waitForFunction(()=>document.activeElement?.textContent?.trim()==='重试核对');
        assert(!await activeEdition.count() && await start.isEnabled() && !errors.length,
          'An incomplete comparison rendered data or interrupted the reader');
        await withoutField('archive_objective_records');
        await page.keyboard.press('Enter');
        await overview.getByText('当前后端未返回逐阶段的登记状态。',{exact:true}).waitFor();
        assert(await activeEdition.innerText()==='当前档案 2.3.26','The optional legacy fallback lost the requested edition');
        await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='comparison-current-edition');
      } finally { slow.release(); await slow.done; }
      assert(await overview.getByText('当前后端未返回逐阶段的登记状态。',{exact:true}).isVisible(),
        'A late response replaced the current comparison');

      const older=await edition.locator('option').evaluateAll(options=>options.map(o=>o.value).find(v=>v && v!=='2.3.26'));
      assert(!!older,'The edition-switch case needs another real fixed version');
      const delayedVersion=await holdComparison(url=>endpoint(url) && url.searchParams.get('bound_version')===older);
      try {
        await edition.selectOption(older);
        assert(await delayedVersion.reached===200,'Could not delay the older version comparison');
        await edition.selectOption('2.3.26');
        await activeEdition.filter({hasText:'当前档案 2.3.26'}).waitFor();
      } finally { delayedVersion.release(); await delayedVersion.done; }
      assert(await activeEdition.innerText()==='当前档案 2.3.26','Late data from another edition changed the current comparison');
      Object.assign(comparison,{malformedRejected:true,legacyFallback:true,keyboardRetryRestored:true,lateResponseIgnored:true,older});
    }
    const receipt=page.waitForResponse(r=>r.url()===api+'/api/sessions/fixed-launch' && r.request().method()==='POST');
    await start.click();
    const response=await receipt;
    const first=await response.json();
    await entry(1).waitFor();
    if(comparison){
      await page.getByTestId('analysis-tab-history').press('Enter');
      await page.getByText('对照档案目标资料登记',{exact:true}).press('Enter');
      await page.getByTestId('comparison-current-edition').filter({hasText:'当前档案 2.3.26'}).waitFor();
      comparison.readerPanelMatched=true;
    }
    assert(response.ok() && frameMatches(first,0),'Wrong initial archived edition or entry');
    assert(writes.length===1 && !errors.length,'Opening wrote more than once or raised an exception');
    assert(await page.evaluate(()=>localStorage.getItem('gentactix-session'))===first.session_id,'Selection not recorded');
    return {id:first.session_id,identity:first.archive_identity,total:first.archive_progress.total,pid:health.build.pid,writes:1,inventory,comparison};
  }
  const {id,identity}=action;
  const path=api+'/api/sessions/'+id;
  if(action.phase==='reflow') {
    await page.setViewportSize({width:320,height:600});
    const measure = ()=>page.locator('.workspace-command-bar').evaluate(bar=>{
      const box=el=>{
        if (!el || !el.getClientRects().length) return null;
        const r=el.getBoundingClientRect();
        return {left:r.left,right:r.right,top:r.top,bottom:r.bottom};
      };
      const date=bar.querySelector('[data-testid="workspace-saved-date"]');
      return {width:innerWidth,visibleBar:box(bar),scrollWidth:bar.scrollWidth,
        position:box(bar.querySelector('.workspace-clock b')),
        date:box(date),dateTextFits:!!date && date.scrollWidth<=date.clientWidth+1 && date.scrollHeight<=date.clientHeight+1,
        actions:box(bar.querySelector('.workspace-quick-actions')),
        status:box(bar.querySelector('[data-testid="operation-status"]')),
        advance:box(bar.querySelector('.advance-button')),
        cancel:box(bar.querySelector('.workspace-quick-actions button:not(.advance-button)'))};
    });
    await entry(1).waitFor();
    await advance.focus();
    const initial=await measure();
    const endpoint=path+'/next';
    const control=api+'/__qa/archive-hold/'+id;
    assert((await page.request.post(control)).ok(),'Could not hold the private reader before saving');
    const receipt=page.waitForResponse(r=>r.url()===endpoint && r.request().method()==='POST');
    let busy, disconnected;
    try {
      await advance.press('Enter');
      const cancel=page.locator('.workspace-quick-actions').getByRole('button',{name:'取消',exact:true});
      await page.locator('.workspace-quick-actions button:not(.advance-button):enabled').waitFor({timeout:4200});
      await page.getByTestId('operation-status').waitFor();
      assert(await cancel.isEnabled() && (await (await page.request.get(control)).json()).reached,
        'The responsive check never reached a cancellable save');
      busy=await measure();
      await page.screenshot({path:action.screenshot});
      await page.route(path+'/progress',route=>route.abort(),{times:1});
      await page.getByTestId('operation-status-offline').waitFor({timeout:2300});
      assert(await cancel.isDisabled(),'A disconnected status presented cancellation as confirmed');
      disconnected=await measure();
    } finally { await page.request.delete(control); }
    const response=await receipt;
    const snapshot=await response.json();
    assert(response.ok() && frameMatches(snapshot,1) && identityMatches(snapshot,identity),
      'The responsive test did not reach the second entry of the same archive');
    await entry(2).waitFor();
    await page.waitForFunction(()=>document.activeElement?.classList.contains('advance-button'));
    const after=await measure();
    const within = (item,frame)=>!!item && item.left>=0 && item.right<=frame.width &&
      item.top>=frame.visibleBar.top && item.bottom<=frame.visibleBar.bottom;
    const separate = (a,b)=>a.right<=b.left || b.right<=a.left || a.bottom<=b.top || b.bottom<=a.top;
    const fits = frame=>within(frame.position,frame) && within(frame.date,frame) && frame.dateTextFits && within(frame.advance,frame) &&
      separate(frame.position,frame.date) && separate(frame.position,frame.actions) &&
      separate(frame.date,frame.actions) && frame.scrollWidth<=frame.width;
    const busyFits = frame=>fits(frame) && within(frame.cancel,frame) && within(frame.status,frame) && separate(frame.status,frame.cancel);
    const allFit=[fits(initial),busyFits(busy),busyFits(disconnected),fits(after)];
    assert(allFit.every(Boolean),'The 320 px reader header overlaps or clips a control: '+JSON.stringify({initial,busy,disconnected,after}));
    assert(writes.length===1 && writes[0].url()===endpoint && !errors.length,'Unexpected reader write or browser error');
    return {initial,busy,disconnected,after,fits:allFit,
      cancelEnabledBeforeDisconnect:true,keyboardFocusRestored:true,writes:writes.length,errors};
  }
  if(action.phase==='saved'){
    await entry(action.entry).waitFor();
    await mappedEntry(action.entry).waitFor();
    const snapshot=await(await page.request.get(path)).json();
    assert(frameMatches(snapshot,action.entry-1) && identityMatches(snapshot,identity),'Unexpected saved position');
    assert(await page.evaluate(()=>localStorage.getItem('gentactix-session'))===id &&
      !writes.length && !errors.length,'Restoring an archive wrote or changed its registration');
    return {entry:action.entry,pid:health.build.pid,writes:0,pageErrors:errors};
  }
  if(action.phase==='pages'){
    await entry(action.from).waitFor();
    const durations=[], keyboardFocus=[];
    let keyboardLastFocus;
    for(let n=action.from+1;n<=action.to;n++){
      // The clock can render before the active button is ready to accept
      // focus. Drive Enter from an enabled control rather than a snapshot.
      await page.locator('.workspace-quick-actions .advance-button:enabled').waitFor();
      const started=Date.now();
      const receipt=page.waitForResponse(r=>r.url()===path+'/next' && r.request().method()==='POST',{timeout:20000});
      const focusTarget=page.getByTestId('top-controls');
      if(n===2 || n===3){
        if(n===3) assert(await advance.evaluate(el=>document.activeElement===el),'Keyboard focus was lost after the previous entry');
        else await advance.focus();
        assert(await advance.evaluate(el=>document.activeElement===el),'Keyboard advance did not receive focus');
        await page.keyboard.press('Enter');
      }else if(n===4){
        let forwarded,release;
        const ready=new Promise(resolve=>{forwarded=resolve;});
        const held=new Promise(resolve=>{release=resolve;});
        await page.route(path+'/next',async route=>{
          try{
            const result=await route.fetch();
            forwarded(result.ok());
            await held;
            await route.fulfill({response:result});
          }catch{forwarded(false);}
        },{times:1});
        await advance.focus();
        await page.keyboard.press('Enter');
        try {
          assert(await ready,'The held advance did not reach the actual backend');
          await focusTarget.focus();
        } finally {release();}
      }else if(n===67 && action.keyboardLast) {
        await advance.focus();
        await page.keyboard.press('Enter');
      }else await advance.click();
      const response=await receipt;
      const submitted=response.request().postDataJSON();
      assert(submitted.expected_turn===n-2 && submitted.expected_archive_instance===identity.instance &&
        submitted.expected_dataset_hash===identity.dataset_hash,'Wrong saved cursor or registration at entry '+n);
      const snapshot=await response.json();
      assert(response.ok() && frameMatches(snapshot,n-1) && identityMatches(snapshot,identity),'Wrong saved result at entry '+n);
      await entry(n).waitFor();
      await mappedEntry(n).waitFor();
      if(n===67 && action.keyboardLast) keyboardLastFocus=await page.waitForFunction(
        ()=>document.activeElement?.getAttribute('data-testid')==='top-controls',null,{timeout:1800}
      ).then(()=>true,()=>false);
      durations.push({entry:n,ms:Date.now()-started});
      if(n===2 || n===3 || n===4){
        const kept=await (n===4?focusTarget:advance).evaluate(el=>document.activeElement===el);
        assert(kept,n===4?'The late response stole the new focus':'The advance lost keyboard focus');
        keyboardFocus.push(kept);
      }
    }
    assert(writes.length===action.to-action.from && writes.every(r=>r.url()===path+'/next') && !errors.length,
      'Unexpected write or page error while advancing');
    return {from:action.from,to:action.to,advances:writes.length,durations,keyboardFocus,keyboardLastFocus};
  }
  if(action.phase==='places'){
    await entry(67).waitFor();
    const history=page.getByTestId('history-replay');
    if(!await history.isVisible()) await page.getByTestId('analysis-tab-history').click();
    const search=history.getByRole('searchbox',{name:'查找史料事件'});
    if(!await search.isVisible()) await history.getByText('查找史料条目',{exact:true}).click();
    const heading=history.getByTestId('archival-preview-heading');
    const section=history.getByRole('region',{name:'文书地点',exact:true});
    const summary=[];
    const sourceShape=sources=>sources.map(({title,locator})=>({title,locator}));
    for(const [n,count] of [[4,2],[5,3],[6,1],[7,1],[49,2],[62,1],[63,1],[67,0]]){
      await search.fill(String(n));
      const button=history.getByRole('button',{name:'查看第 '+n+' 条史料',exact:true});
      const receipt=page.waitForResponse(r=>r.request().method()==='GET' &&
        r.url().split('?')[0]===path+'/history-events/'+(n-1));
      await button.click();
      const response=await receipt;
      const snapshot=await response.json();
      assert(response.ok() && snapshot.readonly===true && identityMatches(snapshot,identity) &&
        snapshot.committed_cursor===66 && snapshot.replay.cursor===n-1,'Incorrect archived preview at entry '+n);
      await heading.getByText('只读预览 · 第 '+n+' 条',{exact:true}).waitFor();
      const expected=snapshot.replay.document_places ?? [];
      assert(expected.length===count,'Unexpected place count in pinned edition at entry '+n+
        ': expected '+count+', got '+expected.length);
      if(count){
        await section.getByRole('heading',{name:'文书地点（'+count+' 处）',exact:true}).waitFor();
        assert((await section.locator('#history-document-place-scope').innerText()).includes('编号不表示移动路线'),
          'The numbered list must not imply movement');
        const locations=section.getByRole('list',{name:'文书所载地点',exact:true});
        const displayed=await locations.locator(':scope > li').evaluateAll(rows=>{
          const text=(node,selector)=>node.querySelector(selector)?.textContent?.trim();
          const citations=(node,label)=>Array.from(node.querySelectorAll(':scope > ul[aria-label="'+label+'"] > li'),source=>({
            title:text(source,':scope > .publication-link > :first-child'),
            locator:text(source,':scope > p.event-locator:last-child'),
          }));
          return rows.map(place=>({
            name:text(place,':scope > strong'),
            scope:text(place,':scope > p'),
            sources:citations(place,'地点出处'),
            subjects:Array.from(place.querySelectorAll(':scope > ul:not([aria-label="地点出处"]) > li'),unit=>({
              name:text(unit,':scope > strong'),
              scope:text(unit,':scope > p'),
              sources:citations(unit,'具名主体出处'),
            })),
          }));
        });
        const projected=expected.map(place=>({
          name:place.name,scope:place.scope,sources:sourceShape(place.sources),
          subjects:(place.unit_mentions ?? []).map(unit=>({name:unit.name,scope:unit.scope,sources:sourceShape(unit.sources)})),
        }));
        assert(JSON.stringify(displayed)===JSON.stringify(projected),'Place order, scope or citation differs at entry '+n);
      }else await section.waitFor({state:'hidden'});
      await history.getByRole('button',{name:'返回已保存位置',exact:true}).click();
      await heading.waitFor({state:'hidden'});
      await section.waitFor({state:'hidden'});
      assert(await entry(67).isVisible(),'Preview changed the saved position');
      summary.push({entry:n,places:count});
    }
    assert(!writes.length && !errors.length,'Place previews wrote to the archive or raised a page exception');
    return {width:action.width ?? 390,entries:summary,savedEntry:67,writes:0,pageErrors:errors};
  }
  let release=()=>{};
  if(action.phase==='cold'){
    const hold=new Promise(resolve=>{release=resolve;});
    await page.route(path+'/progress',async route=>{
      await hold;
      await route.continue().catch(()=>{});
    });
  }
  const completed=page.getByRole('button',{name:'固定史料已读完',exact:true});
  try{
    if(action.phase==='cold') await page.reload();
    await entry(67).waitFor();
    assert(await completed.isDisabled() && (await completed.innerText()).includes('已读完'),
      'Completed reader did not immediately show the finished state');
    // Calling click on a disabled element must not issue another write.
    await completed.evaluate(button=>button.click());
  }finally{release();}
  const final=await(await page.request.get(path)).json();
  assert(frameMatches(final,66) && identityMatches(final,identity) &&
    final.war_state?.history_replay?.status==='completed','Final entry is not durably complete');
  assert(await page.evaluate(()=>localStorage.getItem('gentactix-session'))===id &&
    !writes.length && !errors.length,'Completion or cold read changed the selected archive or wrote');
  if(action.screenshot) await page.screenshot({path:action.screenshot});
  return {entry:67,completed:true,advanceDisabled:true,pid:health.build.pid,writes:0,pageErrors:errors};
}
