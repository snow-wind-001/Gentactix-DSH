// Run on the isolated fixed-reader API at port 18758.
async page => {
  const backend = 'http://127.0.0.1:18758', origin = 'http://127.0.0.1:15174';
  if (page.url() !== origin + '/?backend=' + backend) throw Error('Use the isolated saved-list QA page');
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  const api = backend + '/api/sessions', errors = [], browserWrites = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(backend + '/api/') && ['POST','PUT','DELETE','PATCH'].includes(request.method()))
      browserWrites.push(request.url().slice(backend.length));
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,route => route.abort());
  async function createFromOtherClient(scenario) {
    const response = await page.request.post(api,{data:{scenario,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',product_mode:'analysis',simulation_mode:'replay',
      historical_source_version:'1.2.4',history_source_only:true}});
    assert(response.ok(),'Unable to create isolated saved archive');
    const {session_id:id} = await response.json();
    assert((await page.request.post(api + '/' + id + '/init')).ok(),'Unable to initialize isolated saved archive');
    return id;
  }
  const tab = page.getByRole('tab',{name:/已保存战局/});
  const refresh = page.getByRole('button',{name:'刷新存档列表',exact:true});
  const row = id => page.locator('[data-session-id="' + id + '"]');
  const listing = () => page.waitForResponse(r => r.url() === api && r.request().method() === 'GET');
  const pointer = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const a = await createFromOtherClient('多窗口回归 · 原存档');
  await page.evaluate(() => localStorage.removeItem('gentactix-session'));
  await page.reload({waitUntil:'domcontentloaded'});
  await tab.click();
  await row(a).getByRole('button',{name:/打开战局/}).click();
  await page.locator('.workspace-clock b').getByText('史料事件 1',{exact:true}).waitFor();
  const b = await createFromOtherClient('多窗口回归 · 新建后返回');
  await page.getByTestId('top-controls').click();
  const [automatic] = await Promise.all([listing(),
    page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click()]);
  assert(automatic.ok(),'Returning to the manager could not read the current list');
  await tab.click();
  await row(b).waitFor();
  assert(await row(a).isVisible() && await pointer() === a,'Automatic refresh switched or lost the saved workspace');

  const c = await createFromOtherClient('多窗口回归 · 停留在列表时新建');
  assert((await page.request.delete(api + '/' + b)).ok(),'Unable to delete isolated second-client archive');
  assert(await row(b).isVisible() && await row(c).count() === 0,'Expected the pre-refresh list snapshot');
  await refresh.focus();
  const [manual] = await Promise.all([listing(),refresh.press('Enter')]);
  assert(manual.ok(),'Keyboard refresh did not read the current list');
  await row(c).waitFor();
  await row(b).waitFor({state:'detached'});
  assert(await row(a).isVisible() && await pointer() === a && await page.getByTestId('map-workbench').count() === 0,
    'Manual refresh opened a different archive or changed the current screen');
  assert(browserWrites.length === 0 && errors.length === 0,'Reading either list mutated state or produced an uncaught error');
  return {checks:[{check:'return to manager sees archive added by another client'},
    {check:'keyboard refresh sees another add and deletion without opening or writing'}],uncaughtErrors:errors.length};
}
