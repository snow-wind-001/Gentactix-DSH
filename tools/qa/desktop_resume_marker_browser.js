async (page,{api,previous,selected,phase,shot})=>{
  const assert = (passed,message) => { if (!passed) throw Error(message); };
  assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(api) && page.url().startsWith('file://') &&
    await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the isolated desktop reader');
  const writes=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method()))
      writes.push(request.method()+' '+request.url());
  });
  const workspace = page.getByTestId('map-workbench');
  const message = page.getByTestId('resume-selection-unreadable');
  const marker = () => page.evaluate(()=>window.gentactix.readResumeId());
  if (phase==='blocked') {
    await page.waitForFunction(()=>document.querySelector('[data-testid=resume-selection-unreadable], [data-testid=map-workbench]'));
    assert(await message.isVisible() && !await workspace.isVisible(),
      'A damaged desktop marker silently reopened the old browser selection');
    assert(await marker()==='unreadable','The desktop did not distinguish damaged and absent markers');
    assert(await page.evaluate(()=>localStorage.getItem('gentactix-session'))===previous,
      'Cold boot removed or modified the old mirror before the user chose');
    if (shot) await page.screenshot({path:shot});
  } else if (phase==='cleared') {
    await page.waitForFunction(()=>localStorage.getItem('gentactix-session')===null);
    assert(await marker()===null && !await workspace.isVisible() && !await message.count(),
      'An explicit clear should not open the old mirror or show a damaged-marker warning');
  } else {
    if (phase==='choose') {
      await message.getByRole('button',{name:'查看已保存战局',exact:true}).press('Enter');
      const tab=page.getByRole('tab',{name:/已保存战局/});
      assert(await tab.evaluate(element=>document.activeElement===element),'Saved archive tab did not receive keyboard focus');
      await page.locator('[data-session-id="'+selected+'"]').getByRole('button',{name:/打开战局/}).click();
    }
    await workspace.waitFor();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    assert((await marker())?.id===selected&&!await message.count(),
      'Reading did not follow the explicitly selected archive');
  }
  assert(!writes.length && !errors.length,'Read-only recovery changed an archive or threw a page error');
  return {phase,writes,pageErrors:errors};
}
