// Open 15174 with the reader API on 18802. The second backend listens on 18803.
async page => {
  const api = 'http://127.0.0.1:18802', other = 'http://127.0.0.1:18803', origin = 'http://127.0.0.1:15174';
  const ui = origin+'/?backend='+api;
  const assert = (ok,message) => { if (!ok) throw Error(message); };
  assert(page.url()===ui,'Use the dedicated shared archive QA page');
  const read = async address => {
    const result=await page.request.get(address);
    assert(result.ok(),'Read failed: '+result.status());
    return result.json();
  };
  for (const server of [api,other]) {
    const health=await read(server+'/api/health');
    assert(health.runtime?.enabled===false && !health.harness_started,'Use the isolated fixed readers');
  }
  const listing=await read(api+'/api/sessions');
  assert(listing.sessions.length===1 && listing.sessions[0].turn_count===0,'Use a single initialized fixture');
  const target=listing.sessions[0], id=target.session_id, path='/api/sessions/'+id;
  assert((await read(other+path)).archive_identity.instance===target.archive_identity.instance,
    'Both backends must serve the same fixed registration');
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
  const errors = [], writes = [];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="'+id+'"]').getByRole('button',{name:/打开战局/}).click();
  const entry=n=>page.locator('.workspace-clock b').getByText('史料事件 '+n,{exact:true});
  const next=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  await entry(1).waitFor();
  await page.waitForFunction(()=>!!document.querySelector('.workspace-quick-actions .advance-button:not(:disabled)'));
  for (let cursor=0;cursor<2;cursor++) {
    const result=await page.request.post(other+path+'/next',{data:{expected_turn:cursor,
      expected_archive_instance:target.archive_identity.instance,expected_dataset_hash:target.archive_identity.dataset_hash}});
    assert(result.ok(),'The other backend did not move the archive');
  }
  assert(await entry(1).isVisible(),'Expected to exercise the original window before explicit synchronization');
  const advance=()=>Promise.all([page.waitForResponse(r=>r.url()===api+path+'/next' && r.request().method()==='POST'),next.click()]);
  const [stale]=await advance();
  assert(stale.status()===409 && (await stale.json()).detail.code==='archive_cursor_changed','The browser replayed an obsolete position');
  await entry(3).waitFor();
  await page.getByRole('alert').filter({hasText:'本次没有推进'}).waitFor();
  assert(writes.length===1 && (await read(other+path)).turn_count===2,'Synchronization wrote another entry');
  const [fresh]=await advance();
  assert(fresh.ok() && fresh.request().postDataJSON().expected_turn===2,'Explicit advance did not use the synchronized cursor');
  await entry(4).waitFor();
  assert((await read(other+path)).turn_count===3 && writes.length===2 && !errors.length,
    'Both backends did not converge to exactly one new entry');
  return {width:390,staleAttempt:409,entryAfterReadOnlySync:3,afterExplicitAdvance:4,browserPosts:writes.length,pageErrors:errors};
}
