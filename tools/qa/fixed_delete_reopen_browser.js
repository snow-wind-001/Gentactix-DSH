// Verify a held deletion against isolated fixed-reader registrations only.
async (page, desktopStage) => {
  const flags=await page.evaluate(()=>({...Object.fromEntries(new URLSearchParams(location.search)),
    desktop:window.gentactix?.backendUrl}));
  const api=flags.desktop || flags.backend;
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  assert(flags.desktop ? page.url().startsWith('file://') && /^http:\/\/127\.0\.0\.1:\d+$/.test(api || '') :
    api==='http://127.0.0.1:18807','Use the isolated reader');
  const health=await(await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Use the isolated reader');
  if(!flags.desktop) await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const writes=[],errors=[];
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/sessions') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  page.on('pageerror',e=>errors.push(e.message));
  const row=id=>page.locator('[data-session-id="'+id+'"]');
  const recent=page.getByRole('tab',{name:/已保存战局/});
  const archive=page.getByTestId('map-workbench');
  const dialog=page.getByRole('dialog',{name:'删除已保存战局'});
  const confirm=dialog.getByRole('button',{name:'确认删除',exact:true});
  const check=dialog.getByRole('button',{name:'核对删除结果',exact:true});
  const menu=page.getByRole('navigation',{name:'工作台菜单'});
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const seed=async()=>{
    const token=await page.evaluate(()=>crypto.randomUUID().replaceAll('-',''));
    const res=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:token,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
    assert(res.ok(),'Could not prepare archival fixture');
    return (await res.json()).session_id;
  };
  const openList=async()=>{
    await page.getByTestId('top-controls').click();
    await menu.getByRole('button',{name:'想定管理',exact:true}).click();
    await recent.click();
  };
  const pending=page.getByTestId('pending-fixed-deletions');
  if(desktopStage?.phase==='restore'){
    const {id,survivor}=desktopStage;
    await archive.waitFor();
    assert(await pointer()===survivor,'Cold start selected the deleted archive');
    await openList();
    const reply=page.waitForResponse(r=>r.url()===api+'/api/sessions/'+id+'/progress?check=deletion'&&r.request().method()==='GET');
    await pending.getByRole('button',{name:new RegExp(id)}).click();
    assert(await confirm.isDisabled(),'An old deletion became actionable');
    await check.click();
    assert((await reply).status()===404,'A cold read could not confirm the original is gone');
    await dialog.waitFor({state:'hidden'});
    await pending.waitFor({state:'hidden'});
    assert(!await row(id).isVisible() && await pointer()===survivor && !writes.length && !errors.length,
      'Cold confirmation cleared the wrong archive or wrote');
    return {id,survivor,lookupOnly:true,writes:0,pageErrors:errors};
  }
  const id=await seed(), path=api+'/api/sessions/'+id;
  const portable=flags.replacement==='1' ? await(await page.request.get(path+'/export?compact=true')).text() : '';
  let survivor;
  if(flags.desktop){
    await archive.waitFor();
    survivor=await pointer();
    assert(survivor,'No previously selected archive to preserve');
  }else{
    survivor=await seed();
    await recent.click();
    await page.getByRole('button',{name:'刷新存档列表',exact:true}).click();
    await row(survivor).getByRole('button',{name:/打开战局/}).click();
    await archive.waitFor();
  }
  await openList();
  if(desktopStage?.denyBrowserStorage){
    assert(flags.desktop,'The native-marker probe needs a private desktop');
    await page.evaluate(()=>{
      const setItem=Storage.prototype.setItem;
      Storage.prototype.setItem=function(key,value){
        if(this===sessionStorage && key.startsWith('gentactix-fixed-deletions:'))
          throw new DOMException('QA tab persistence disabled','SecurityError');
        return setItem.call(this,key,value);
      };
      history.replaceState=()=>{throw new DOMException('QA history persistence disabled','SecurityError');};
    });
  }
  let notify,release;
  const request=new Promise(resolve=>{notify=resolve;});
  const held=new Promise(resolve=>{release=resolve;});
  await page.route(u=>String(u).startsWith(path+'?'), async route=>{
    if(route.request().method()!=='DELETE')return route.continue();
    try{
      const sent=flags.missing==='1' ? null : await route.fetch();
      notify(sent?.status() ?? 0);
      await held;
      await route.abort();
    }catch{notify(-1);}
  },{times:1});
  try{
    await row(id).getByRole('button',{name:'删除战局 '+id,exact:true}).click();
    await confirm.click();
    assert(await request===(flags.missing==='1'?0:200),'Unexpected deletion status');
    if(desktopStage?.phase==='prepare'){
      const prepared={id,survivor,held:true,writes:writes.length};
      if(desktopStage.denyBrowserStorage){
        prepared.nativeOnlyMarker=await page.evaluate(backend=>!sessionStorage.getItem('gentactix-fixed-deletions:'+backend) &&
            !location.hash.includes('gentactix-delete=') &&
            !Object.keys(localStorage).some(key=>key.startsWith('gentactix-archive-delete-fallback:')),api);
      }
      return prepared;
    }
    if(flags.replacement==='1'){
      assert((await page.request.post(api+'/api/sessions/import',{data:{document_json:portable}})).ok(),'Could not replace archive fixture');
    }
    await page.reload();
    await archive.waitFor();
    assert(await pointer()===survivor,'The other selection was disturbed');
    await openList();
    if(flags.baseline==='1'){
      assert(!await pending.isVisible() && !await row(id).isVisible(),'Expected old frontend to lose the deletion check');
      return {id,committed:true,recoveryAvailable:false,deleteRequests:writes.length};
    }
    await pending.waitFor();
    assert(await pending.evaluate(panel=>panel.scrollWidth<=panel.clientWidth+1),'Pending list overflowed the narrow viewport');
    if(flags.capture==='1')
      await page.screenshot({path:'.cache/qa/commercial-2026-12-09/fixed-delete-window-reopen/pending-390.png'});
    await pending.getByRole('button',{name:new RegExp(id)}).click();
    await check.waitFor();
    assert(await confirm.isDisabled(),'Pending deletion was immediately enabled again');
    const reply=page.waitForResponse(r=>r.url()===path+'/progress?check=deletion'&&r.request().method()==='GET');
    await check.click();
    const response=await reply;
    if(flags.replacement==='1'){
      await dialog.getByRole('alert').getByText(/此存档已替换/).waitFor();
      assert(await confirm.isDisabled() && await row(id).isVisible(),'Old receipt offered deletion of replacement');
    }else if(flags.missing==='1'){
      await dialog.getByText(/原存档目前仍在/).waitFor();
      assert(response.ok() && await confirm.isEnabled(),'Explicit confirmation was not restored for the same registration');
    }else{
      assert(response.status()===404 && (await response.json()).detail.code==='saved_session_missing',
        'Expected the real missing registration');
      await dialog.waitFor({state:'hidden'});
      assert(!await row(id).isVisible(),'Confirmed deletion still offered the old row');
    }
    await pending.waitFor({state:'hidden'});
    assert(writes.length===1 && writes[0].method()==='DELETE' && await pointer()===survivor && !errors.length,
      'Reconciliation issued a write, changed selection, or threw');
    return {id,lookupOnly:true,replacementBlocked:flags.replacement==='1',
      explicitConfirmationRestored:flags.missing==='1',deleteRequests:writes.length,pageErrors:errors};
  }finally{if(desktopStage?.phase!=='prepare')release();}
}
