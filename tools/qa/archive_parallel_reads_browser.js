// Run with the isolated fixed-reader backend from archive_parallel_reads.
async (page, {api, ui, target, other, workers}) => {
  for(const url of [api,ui]){
    if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw Error('Expected isolated loopback services');
  }
  const browser=page.context().browser();
  if(!browser) throw Error('Independent browser windows are unavailable');
  const contexts=[];
  const windows=[];
  try {
    for(const id of [...Array(workers).fill(target),other]){
      const context=await browser.newContext({viewport:{width:390,height:844}});
      contexts.push(context);
      await context.addInitScript(id=>localStorage.setItem('gentactix-session',id),id);
      await context.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route=>route.abort());
      windows.push([id,await context.newPage()]);
    }
    return await Promise.all(windows.map(async ([id,w])=>{
      const writes=[],errors=[];
      w.on('pageerror',e=>errors.push(e.message));
      w.on('request',r=>{if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.method());});
      const reply=w.waitForResponse(r=>r.request().method()==='GET' &&
        r.url().split('?')[0]===api+'/api/sessions/'+id,{timeout:35000});
      const started=Date.now();
      await w.goto(ui+'/?backend='+api,{waitUntil:'domcontentloaded'});
      const response=await reply;
      const snapshot=await response.json();
      await w.getByRole('button',{name:'固定史料已读完',exact:true}).waitFor({timeout:35000});
      if(!response.ok() || snapshot.session_id!==id || snapshot.archive_progress?.entry!==67 ||
        writes.length || errors.length || await w.evaluate(()=>localStorage.getItem('gentactix-session'))!==id){
        throw Error('Wrong saved position, unexpected writes, or page exception');
      }
      return {archive:id===target?'same':'other',ms:Date.now()-started,entry:67,writes:writes.length,pageErrors:errors};
    }));
  } finally {
    await Promise.all(contexts.map(w=>w.close()));
  }
}
