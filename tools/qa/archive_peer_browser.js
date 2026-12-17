async (page,{front,api,peer,path,backup,image}) => {
  if (![api,peer,front].every(u=>/^http:\/\/127\.0\.0\.1:\d+$/.test(u)) || !/^\/api\/sessions\/[a-f0-9]{12}$/.test(path))
    throw Error('Isolated local reader required');
  const errors=[], writes=[], previews=[];
  const url = api+'/api/sessions/import';
  page.on('pageerror',e=>errors.push(e.name));
  page.on('response',r=>{
    if (r.request().method()!=='POST') return;
    if (r.url()===url+'/preview') previews.push(r.status());
    else if (r.url().startsWith(api+'/api/')) writes.push(r.status());
  });
  await page.route('**/*',r=>[front,api].some(origin=>r.request().url().startsWith(origin+'/')) ? r.continue() : r.abort());
  await page.goto(front+'/?backend='+api);
  const dialog = page.getByRole('dialog',{name:'导入已保存战局'});
  const file = dialog.getByLabel('战局 JSON 文件',{exact:true});
  const confirm = dialog.getByTestId('import-confirm');
  const retry = dialog.getByTestId('import-preview-retry');
  const waitPost = u=>page.waitForResponse(r=>r.url()===u && r.request().method()==='POST');
  await page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'导入战局'}).click();
  const [first] = await Promise.all([waitPost(url+'/preview'),file.setInputFiles(backup)]);
  const payload = first.request().postDataJSON();
  await dialog.getByRole('alert').waitFor();
  const locked = await confirm.isDisabled();
  const visibleInside = async locator=>locator.evaluate(el=>{
    const box = el.getBoundingClientRect(), frame = el.closest('.import-content').getBoundingClientRect();
    return box.top>=Math.max(0,frame.top) && box.bottom<=Math.min(innerHeight,frame.bottom) &&
      box.left>=0 && box.right<=innerWidth;
  });
  const alert = dialog.getByRole('alert');
  await page.screenshot({path:image});
  const canRecheck = await retry.isVisible();
  if (!locked || !canRecheck) return {passed:false,locked,canRecheck,previews,writes,pageErrors:errors};
  const desktopVisible = await visibleInside(alert) && await visibleInside(retry);
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:image.replace('.png','-narrow.png')});
  const narrowVisible = await visibleInside(alert) && await visibleInside(retry);
  if (!desktopVisible || !narrowVisible)
    return {passed:false,desktopVisible,narrowVisible,previews,writes,pageErrors:errors};
  await page.setViewportSize({width:1280,height:720});
  // Rechecking while the file still exists must not enable confirmation.
  const recheck = async () => {
    await retry.focus();
    const [response] = await Promise.all([waitPost(url+'/preview'),retry.press('Enter')]);
    return response.json();
  };
  const stillPresent = await recheck();
  await retry.waitFor();
  const preserved = stillPresent.conflict && await confirm.isDisabled() && !writes.length;
  const remove = async () => {
    if (!(await page.request.delete(peer+path)).ok()) throw Error('Peer could not delete its fixture');
  };
  await remove();
  const free = await recheck();
  await page.waitForFunction(()=>!document.querySelector('[data-testid=import-confirm]').disabled);
  const sameFile = await file.evaluate(e=>e.files.length===1 && e.files[0].name==='backup.json');
  // While the dialog awaits confirmation another reader imports the same backup.
  const foreign = await page.request.post(peer+'/api/sessions/import',{data:{document_json:payload.document_json}});
  if (!foreign.ok()) throw Error('Peer restore failed');
  const before = (await foreign.json()).archive_identity;
  const [conflict] = await Promise.all([waitPost(url),confirm.click()]);
  await retry.waitFor();
  const other = await (await page.request.get(peer+path)).json();
  const protectedPeer = conflict.status()===409 && await confirm.isDisabled() &&
    other.archive_identity.instance===before.instance;
  await remove();
  const clear = await recheck();
  const [success] = await Promise.all([waitPost(url),confirm.click()]);
  await dialog.waitFor({state:'hidden'});
  await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
  const reopened = (await success.json()).archive_identity.instance!==before.instance;
  const passed = preserved && !free.conflict && sameFile && protectedPeer && !clear.conflict && reopened &&
    writes.join() === '409,200' && previews.join()==='200,200,200,200' && !errors.length;
  return {passed,locked,canRecheck,sameFile,preserved,protectedPeer,reopened,desktopVisible,narrowVisible,previews,writes,pageErrors:errors};
}
