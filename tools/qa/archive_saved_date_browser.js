// Use the isolated fixed-reader API on 18758 and the built UI on 15174.
async page => {
  const backend = 'http://127.0.0.1:18758', origin = 'http://127.0.0.1:15174';
  const url=origin + '/?backend=' + backend;
  const baseline=page.url() === url+'&dateBaseline=1';
  if (!baseline && page.url() !== url) throw Error('Use the isolated archive date QA page');
  const assert = (ok, message) => { if (!ok) throw Error(message); };
  const health=await (await page.request.get(backend+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Expected an isolated fixed reader');
  const errors = [], writes = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(backend + '/api/') && ['POST','PUT','DELETE','PATCH'].includes(request.method()))
      writes.push(request.url().slice(backend.length));
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route => route.abort());
  const created = await page.request.post(backend + '/api/sessions',{data:{scenario:'固定史料日期口径验收',
    battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',product_mode:'analysis',simulation_mode:'replay',
    historical_source_version:'1.2.4',history_source_only:true}});
  assert(created.ok(),'Could not create the isolated archive');
  const {session_id:id} = await created.json();
  const path = backend + '/api/sessions/' + id;
  assert((await page.request.post(path + '/init')).ok(),'Could not pin the archive');
  const read = async () => (await (await page.request.get(path)).json());
  const initial = await read();
  const archive = initial.war_state.history_replay;
  const last = archive.total;
  assert(last === 8 && !archive.event.archive_entry_id && archive.source_snapshot.events[last-1].archive_entry_id,
    'Expected an event first and a documentary item last');
  const top = page.getByTestId('workspace-saved-date');
  const entry = n => page.locator('.workspace-clock b').getByText('史料事件 ' + n,{exact:true});
  const title = () => top.getAttribute('title');
  const layouts=[];
  async function measureDate(label,date) {
    for(const width of [320,390,480,1440]) {
      await page.setViewportSize({width,height:844});
      await top.getByText(label+' · '+date,{exact:true}).waitFor();
      const layout=await top.evaluate(el=>{
        const frame=el.closest('.workspace-command-bar').getBoundingClientRect();
        const controls=el.closest('.workspace-command-bar').querySelector('.workspace-quick-actions').getBoundingClientRect();
        const relevant=document.createRange();
        relevant.selectNodeContents(el);
        const rects=[...relevant.getClientRects()];
        const inside=rects.length>0 && rects.every(r=>r.left>=frame.left-1 && r.right<=frame.right+1 &&
          r.top>=frame.top-1 && r.bottom<=frame.bottom+1);
        const separated=rects.every(r=>r.right<=controls.left+1 || r.left>=controls.right-1 ||
          r.bottom<=controls.top+1 || r.top>=controls.bottom-1);
        return {width:innerWidth,clipPixels:Math.max(0,el.scrollWidth-el.clientWidth),
          fits:inside && separated && el.scrollWidth<=el.clientWidth+1 && el.scrollHeight<=el.clientHeight+1};
      });
      if(!baseline) assert(layout.fits,'Archived date clipped or covered at '+width+'px: '+label+' '+date);
      layouts.push({label,date,...layout});
    }
  }

  await page.setViewportSize({width:1440,height:900});
  await page.evaluate(sid => localStorage.setItem('gentactix-session',sid),id);
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(1).waitFor();
  await top.getByText('史料日期 · '+archive.event.date_label,{exact:true}).waitFor();
  await measureDate('史料日期',archive.event.date_label);
  const originalTitle = await title();
  await page.getByTestId('analysis-tab-history').click();
  const history = page.getByTestId('history-replay');
  await history.getByText('查找史料条目',{exact:true}).click();
  await history.getByRole('button',{name:'查看第 ' + last + ' 条史料',exact:true}).click();
  await history.getByTestId('archival-preview-heading').filter({hasText:'第 ' + last + ' 条'}).waitFor();
  assert(await title() === originalTitle && await entry(1).isVisible() && (await read()).turn_count === 0,
    'Read-only documentary preview changed the saved date or position');
  await history.getByRole('button',{name:'返回已保存位置',exact:true}).click();
  await history.getByTestId('archival-preview-heading').waitFor({state:'hidden'});

  for (let turn = 0; turn < 3; turn++)
    assert((await page.request.post(path + '/next',{data:{expected_turn:turn}})).ok(),'Could not reach the date-range entry');
  const interval=await read();
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(4).waitFor();
  assert(interval.war_state.history_replay.event.date_label.includes('至'),'Expected an actual archive time range');
  await measureDate('史料日期',interval.war_state.history_replay.event.date_label);

  for (let turn = 3; turn < last - 1; turn++)
    assert((await page.request.post(path + '/next',{data:{expected_turn:turn}})).ok(),'Could not reach the documentary entry');
  const completed = await read();
  const documentaryDate = completed.war_state.history_replay.event.date_label;
  await page.reload({waitUntil:'domcontentloaded'});
  await entry(last).waitFor();
  await top.getByText('文书日期 · ' + documentaryDate,{exact:true}).waitFor();
  assert(await title() === '文书条目日期 · ' + documentaryDate,'The full date is missing its role');
  await measureDate('文书日期',documentaryDate);
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'档案资料',exact:true}).click();
  const details = page.getByTestId('archive-reader-details');
  await details.getByText('文书条目日期',{exact:true}).waitFor();
  await page.getByTestId('archive-reader-date').getByText(documentaryDate,{exact:true}).waitFor();
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Archive date overflows on mobile');
  const after = await read();
  assert(JSON.stringify(completed) === JSON.stringify(after) && writes.length === 0 && errors.length === 0,
    'Reading the header or the date detail changed saved state or caused a browser error');
  return {checks:[{check:'saved event date survives a read-only documentary preview',width:1440},
    {check:'completed documentary keeps its original date and identifies it by role',width:390,entry:last,date:documentaryDate}],
    layouts,checkpointUnchanged:true,browserWrites:writes.length,uncaughtErrors:errors.length};
}
