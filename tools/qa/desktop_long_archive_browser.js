// Desktop-only fault and export checks for the isolated completed archive.
async (page,action)=>{
  const api=await page.evaluate(()=>window.gentactix?.backendUrl);
  const assert=(condition,message)=>{if(!condition)throw Error(message);};
  assert(page.url().startsWith('file://') && /^http:\/\/127\.0\.0\.1:\d+$/.test(api || ''),
    'Use the isolated desktop, not a browser or remote app');
  const path=api+'/api/sessions/'+action.id;
  const entry=page.locator('.workspace-clock').getByText('史料事件 '+action.entry,{exact:true});
  const advance=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const errors=[],writes=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  await entry.waitFor();
  if(action.phase==='pending'){
    const sent=page.waitForRequest(r=>r.url()===path+'/next' && r.method()==='POST',{timeout:10000});
    await advance.click();
    const request=await sent;
    assert(request.postDataJSON().expected_turn===action.entry-1 && writes.length===1 && !errors.length,
      'The intended next-entry request was not in flight');
    return {entry:action.entry,requestSent:true};
  }
  if(action.phase==='recover'){
    const panel=page.getByTestId('desktop-backend-recovery');
    await panel.waitFor();
    assert(await entry.isVisible() && await advance.isDisabled(),'The offline window lost the previous entry or enabled advance');
    await panel.getByRole('button',{name:'重启本机后端',exact:true}).click();
    await panel.waitFor({state:'hidden',timeout:25000});
    const health=await(await page.request.get(api+'/api/health')).json();
    const receipt=page.getByTestId('archive-receipt-check');
    const offer=page.getByTestId('archive-receipt-stop');
    if(await offer.isVisible()) await offer.click();
    const checkedReceipt=await receipt.isVisible();
    if(checkedReceipt) await receipt.click();
    await page.waitForFunction(()=>!document.querySelector('.advance-button')?.disabled);
    const snapshot=await(await page.request.get(path)).json();
    assert(health.runtime?.enabled===false && !health.harness_started && health.build.pid!==action.oldPid,
      'Recovery did not start a new isolated backend');
    assert(snapshot.turn_count===action.entry-1 && snapshot.archive_identity?.instance===action.identity.instance &&
      snapshot.archive_identity?.dataset_hash===action.identity.dataset_hash && await entry.isVisible(),
      'Recovery changed the saved position or archive registration');
    assert(!writes.length && !errors.length,'Recovery repeated a request or raised a page exception');
    return {entry:action.entry,pid:health.build.pid,launch:health.build.launch_id,
      checkedReceipt,writes:0,pageErrors:errors};
  }
  if(action.phase!=='export') throw Error('Unknown desktop fault-probe action');
  const completed=page.getByRole('button',{name:'固定史料已读完',exact:true});
  await completed.waitFor();
  assert(await completed.isDisabled(),'The final archive entry can still advance');
  await page.evaluate(()=>{
    const recorded=new Map();
    const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
    window.__qaLongExport=new Promise((resolve,reject)=>{
      URL.createObjectURL=function(blob){
        const url=create.call(this,blob);
        recorded.set(url,blob);
        return url;
      };
      HTMLAnchorElement.prototype.click=function(){
        const blob=recorded.get(this.href);
        if(!blob || !this.download) return click.call(this);
        URL.createObjectURL=create;
        HTMLAnchorElement.prototype.click=click;
        blob.arrayBuffer().then(bytes=>crypto.subtle.digest('SHA-256',bytes)).then(hash=>{
          const hex=Array.from(new Uint8Array(hash),byte=>byte.toString(16).padStart(2,'0')).join('');
          resolve({name:this.download,hex,bytes:blob.size});
        },reject);
      };
    });
  });
  const received=page.waitForResponse(r=>r.request().method()==='GET' &&
    r.url().startsWith(path+'/export?compact=true&'),{timeout:20000});
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导出紧凑史料存档',exact:true}).click();
  const response=await received;
  const supplied=await response.headerValue('x-gentactix-archive-sha256');
  await page.getByTestId('archive-export-progress').waitFor({state:'hidden',timeout:30000});
  const feedback=page.getByTestId('archive-export-feedback');
  assert(!await feedback.filter({hasText:'导出失败'}).isVisible(),
    'Renderer could not finish the export: '+(await feedback.allTextContents()).join(' '));
  const downloaded=await page.evaluate(()=>window.__qaLongExport);
  assert(response.ok() && downloaded.name.endsWith('_compact.json') && downloaded.bytes>20*1024*1024 &&
    /^[0-9a-f]{64}$/.test(supplied || '') && supplied===downloaded.hex,'Export did not hand off the verified file');
  assert(!writes.length && !errors.length,'Export wrote to the archive or raised a page exception');
  return {...downloaded,nativeDialogNotExercised:true,entry:action.entry,writes:0,pageErrors:errors};
}
