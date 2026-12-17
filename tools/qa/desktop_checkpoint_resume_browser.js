async (page,{api,phase,selected})=>{
  const assert = (value, message) => { if (!value) throw Error(message); };
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api) && page.url().startsWith('file://') &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the isolated desktop reader');
  const writes=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method()))
      writes.push(request.method()+' '+request.url());
  });
  const active = () => page.evaluate(()=>window.gentactix.readResumeId());
  const workspace = page.getByTestId('map-workbench');
  const unreadable = page.getByTestId('archive-resume-unreadable');
  const missing = page.getByTestId('archive-no-longer-saved');
  const entry = n => page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  if (phase==='unreadable') {
    await unreadable.getByRole('status').filter({hasText:'原文件和上次选择均已保留'}).waitFor();
    assert((await active())?.id===selected && !await workspace.count() && !await missing.count(),
      'Unreadable checkpoint was treated as a missing or open archive');
  } else if (phase==='resume') {
    await unreadable.getByRole('button',{name:'重试打开上次存档',exact:true}).press('Enter');
    await entry(2).waitFor();
    assert((await active())?.id===selected,'Retry chose a different archive');
  } else {
    await missing.getByRole('status').filter({hasText:'此存档已不存在'}).waitFor();
    await page.waitForFunction(async()=>await window.gentactix.readResumeId()===null);
    assert(!await workspace.count() && !await unreadable.count(),'Missing archive opened or was treated as unreadable');
    await missing.getByRole('button',{name:'查看已保存战局',exact:true}).press('Enter');
    const tab = page.getByRole('tab',{name:/已保存战局/});
    assert(await tab.evaluate(element=>element===document.activeElement),'Missing archive did not lead to focused saved list');
    await page.locator('[data-session-id="'+selected+'"]').getByRole('button',{name:/打开战局/}).click();
    await entry(1).waitFor();
    assert((await active())?.id===selected,'The saved list did not open the alternate archive');
  }
  assert(!writes.length && !errors.length,'Recovery sent a write or triggered a page exception');
  return {phase,rendererWrites:writes.length,pageErrors:errors};
}
