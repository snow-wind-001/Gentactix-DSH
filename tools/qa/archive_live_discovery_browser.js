// A running Linux backend discovers validated fixed archives created by another backend.
async page => {
  const reader='http://127.0.0.1:18802', writer='http://127.0.0.1:18803';
  const ui='http://127.0.0.1:15174/?backend='+reader;
  const assert=(ok,message)=>{if (!ok) throw Error(message);};
  assert(page.url()===ui,'Use the dedicated shared archive QA page');
  const read=async address=>{
    const result=await page.request.get(address);
    assert(result.ok(),'Read failed: '+result.status());
    return result.json();
  };
  const seed=async edition=>{
    const ticket=await page.evaluate(()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),
      b=>b.toString(16).padStart(2,'0')).join(''));
    const made=await page.request.post(writer+'/api/sessions/fixed-launch',{data:{launch_id:ticket,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:edition}});
    assert(made.ok(),'The publishing backend could not open fixed history');
    const archived=await made.json();
    assert(archived.settings.history_source_only===true,'The fixture is not a fixed reader');
    return archived.session_id;
  };
  for (const api of [reader,writer]) {
    const health=await read(api+'/api/health');
    assert(!health.harness_started && health.runtime?.enabled===false,'Use isolated fixed-reader backends');
    assert(!(await read(api+'/api/sessions')).sessions.length,'Use an empty shared store');
  }
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
  const errors=[], writes=[];
  let navigations=0;
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(r.url().startsWith(reader+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);});
  page.on('framenavigated',f=>{if(f===page.mainFrame()) navigations++;});
  const recent=page.getByRole('tab',{name:/已保存战局/});
  const row=id=>page.locator('[data-session-id="'+id+'"]');
  const saved=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const entry=n=>page.locator('.workspace-clock b').getByText('史料事件 '+n,{exact:true});
  const management=async()=>{
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    await recent.click();
  };
  await recent.click();
  await page.getByText(/暂无已保存战局/).waitFor();
  const fresh=await seed('1.2.4');
  const moved=await page.request.post(writer+'/api/sessions/'+fresh+'/next',{data:{expected_turn:0}});
  assert(moved.ok(),'Publishing backend could not save entry two');
  const [list]=await Promise.all([
    page.waitForResponse(r=>r.url()===reader+'/api/sessions' && r.request().method()==='GET'),
    page.getByRole('button',{name:'刷新存档列表',exact:true}).click(),
  ]);
  assert(list.ok() && (await list.json()).sessions.find(s=>s.session_id===fresh)?.turn_count===1,
    'The live list did not discover the newly saved checkpoint');
  await row(fresh).getByRole('button',{name:/打开战局/}).click();
  await entry(2).waitFor();

  const migrated=await seed('1.2.0'), path='/api/sessions/'+migrated;
  const portable=await read(writer+path+'/export?compact=true');
  assert((await page.request.delete(writer+path)).ok(),'Could not isolate the portable fixture');
  const imported=await page.request.post(writer+'/api/sessions/import',{data:{export:portable}});
  assert(imported.ok() && (await imported.json()).session_id===migrated,'The other backend did not import the archive');
  assert(await saved()===fresh,'External import unsolicitedly changed the browser selection');
  await management();
  await row(migrated).getByRole('button',{name:/打开战局/}).click();
  await entry(1).waitFor();
  assert(await saved()===migrated && !navigations && !writes.length && !errors.length,
    'Discovering another archive reloaded the browser, modified it, or sent writes');
  return {width:390,newlyCreatedOpened:true,importedOpened:true,selectionStayedUntilChoice:true,
    entryAfterCreation:2,entryAfterImport:1,browserPosts:0,pageNavigations:0,pageErrors:errors};
}
