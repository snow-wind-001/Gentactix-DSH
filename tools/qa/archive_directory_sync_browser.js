// Open an isolated reader that uses archive_directory_sync_fixture.
async (page, {api,ui,sid,width=390})=>{
  for(const url of [api,ui]){
    if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw Error('Use the isolated loopback services');
  }
  const assert=(value,message)=>{if(!value)throw Error(message);};
  const path=api+'/api/sessions/'+sid;
  const writes=[],errors=[];
  const actual=async url=>await(await page.request.get(url)).json();
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.url());
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
  await page.setViewportSize({width,height:844});
  await page.addInitScript(id=>localStorage.setItem('gentactix-session',id),sid);
  await page.goto(ui+'/?backend='+api,{waitUntil:'domcontentloaded'});
  const entry=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const warning=page.getByTestId('archive-directory-sync-notice');
  const next=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  await entry(1).waitFor();
  const armed=await page.request.post(api+'/__qa/archive-directory-sync-failure');
  assert(armed.ok(),'Could not arm the fixture');
  const advance=async n=>{
    const response=page.waitForResponse(r=>r.url()===path+'/next' && r.request().method()==='POST');
    await next.focus();
    await page.keyboard.press('Enter');
    assert((await response).ok(),'The saved entry was reported as a failure');
    await entry(n).waitFor();
  };
  await advance(2);
  await warning.getByText('本条进度已写入，但存储未能确认最后一步同步。可先导出备份。',{exact:true}).waitFor();
  const saved=await actual(path);
  assert(saved.turn_count===1 && saved.archive_progress.directory_sync_unconfirmed===true,
    'Sync failure lost the committed position or was not reported');
  const portable=await actual(path+'/export?compact=true');
  assert(portable.session.turn_count===1 && !('_local_archive_directory_unconfirmed' in portable.session),
    'Runtime notice was persisted in the portable file');
  await advance(3);
  await warning.waitFor({state:'hidden'});
  assert((await actual(path)).turn_count===2 && writes.length===2 && writes.every(url=>url===path+'/next') && !errors.length,
    'Recovery skipped an entry, sent unexpected writes or raised a page error');
  return {width,warningAtEntry:2,clearedAtEntry:3,exportPreservedPosition:true,writes:writes.length,pageErrors:errors};
}
