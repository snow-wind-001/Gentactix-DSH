async (page, { front, api, sid, image, restart }) => {
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(front) || !/^http:\/\/\[::1\]:\d+$/.test(api) ||
      !/^[a-f0-9]{12}$/.test(sid)) throw Error('Use an isolated loopback fixture');
  const ctx = page.context(), errors = [], writes = [], other = [], responses = [];
  const target = api + '/workbench/';
  const path = '/api/sessions/' + sid;
  const ensure = (value, message) => { if (!value) throw Error(message); };
  const instrument = p => {
    p.setDefaultTimeout(12000);
    p.on('pageerror', e => errors.push(e.name));
  };
  instrument(page);
  ctx.on('page', instrument);
  ctx.on('response', r => {
    if (r.url().startsWith(target) && !r.ok()) responses.push([r.status(),r.url().slice(target.length).split('?')[0]]);
  });
  await ctx.route('**/*', route => {
    const req = route.request();
    const [,origin,pathname] = /^(https?:\/\/[^/]+)(\/[^?#]*)/.exec(req.url()) || [];
    if (pathname?.startsWith('/api/')) {
      if (origin !== api) other.push(origin);
      if (!['GET','OPTIONS'].includes(req.method())) writes.push([req.method(),pathname]);
    }
    return [api,front].includes(origin) ? route.continue() : route.abort();
  });
  const entry = (tab,n) => tab.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const ready = tab => tab.locator('.workspace-quick-actions .advance-button:not(:disabled)').waitFor();
  const oneNext = () => JSON.stringify(writes) === JSON.stringify([['POST',path+'/next']]);
  if (restart) {
    await page.goto(target+'?backend='+encodeURIComponent(front));
    await entry(page,3).waitFor();
    await ready(page);
    const selection = await page.evaluate(key=>JSON.parse(localStorage.getItem(key)),
      'gentactix-session-binding:'+api);
    const sameId = (selection?.selection ?? selection)?.id === sid;
    await page.screenshot({path:image+'-reopened.png'});
    const recoveryWrites = writes.length;
    await page.getByRole('button',{name:'推进下一史料事件',exact:true}).press('Enter');
    await entry(page,4).waitFor();
    await ready(page);
    return {sameId,restored:3,recoveryWrites,continued:4,writes,other,responses,pageErrors:errors,
      passed:sameId && !recoveryWrites && oneNext() && !other.length && !responses.length && !errors.length};
  }
  await page.setViewportSize({width:390,height:844});
  const old = front+'/?backend='+encodeURIComponent(api+'/old?ignore=1')+'#keep-original';
  await page.goto(old);
  const notice = page.locator('#ipv6-connection-warning');
  const link = notice.getByRole('link',{name:/打开同源工作台/});
  await link.waitFor({state:'visible'});
  const safeLink = await link.evaluate(a=>{
    const rect = a.getBoundingClientRect();
    return a.relList.contains('noopener') && a.relList.contains('noreferrer') &&
      rect.left>=0 && rect.right<=innerWidth && rect.top>=0 && rect.bottom<=innerHeight;
  });
  ensure(safeLink && await link.getAttribute('href') === target,'Incorrect destination or clipped recovery link');
  await page.screenshot({path:image+'-notice.png'});
  const [tab] = await Promise.all([ctx.waitForEvent('page',{timeout:12000}),link.click()]);
  const saved = tab.getByRole('tab',{name:/已保存战局/});
  await saved.click();
  ensure(await tab.evaluate(()=>window.opener===null && !document.referrer),'Opener or referrer leaked');
  await tab.locator('[data-session-id="'+sid+'"] .open-battle').click();
  await entry(tab,2).waitFor();
  await tab.getByRole('button',{name:'推进下一史料事件',exact:true}).click();
  await entry(tab,3).waitFor();
  await tab.reload({waitUntil:'domcontentloaded'});
  await entry(tab,3).waitFor();
  await ready(tab);
  ensure(page.url()===old && await notice.isVisible(),'Original tab changed');
  await notice.getByRole('button',{name:'知道了'}).click();
  ensure(!await notice.isVisible(),'Notice cannot be dismissed');
  const onlyNext = oneNext();
  return {safeLink,originalRetained:true,restored:3,writes,onlyNext,other,responses,pageErrors:errors,
    passed:onlyNext && !other.length && !responses.length && !errors.length};
}
