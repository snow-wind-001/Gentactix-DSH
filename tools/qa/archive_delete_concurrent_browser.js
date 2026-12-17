// Local fixture: an owned reader is held just before its checkpoint on port 18734.
async page => {
  const api = 'http://127.0.0.1:18734';
  const ui = 'http://127.0.0.1:15174/?backend=' + api;
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  assert(page.url() === ui, 'Open the isolated reader URL');
  const initial = await (await page.request.get(api + '/api/health')).json();
  assert(initial.session_count === 0 && initial.runtime?.enabled === false && !initial.harness_started,
    'Use an empty checkpoint store with native runtime disabled');
  const errors = [];
  const context = page.context();
  const reader = await context.newPage();
  for (const tab of [page, reader]) tab.on('pageerror', err => errors.push(err.message));
  const tile = /(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/;
  await context.route(tile, route => route.abort());
  const fixtures = [];
  let hold;
  try {
    for (const name of ['正在读取的讲义', '准备移除的讲义']) {
      const created = await page.request.post(api + '/api/sessions', {data:{
        scenario:name, battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
        product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:'1.2.4',
      }});
      assert(created.ok(), 'Could not create reader fixture');
      const id = (await created.json()).session_id;
      const path = api + '/api/sessions/' + id;
      assert((await page.request.post(path + '/init')).ok(), 'Could not initialize reader fixture');
      fixtures.push({id,path});
    }
    const [active, idle] = fixtures;
    hold = api + '/__qa/archive-hold/' + active.id;
    await Promise.all([page.reload(), reader.goto(ui)]);
    const saved = tab => tab.getByRole('tab',{name:/已保存战局/});
    const removeButton = (tab, id) => tab.getByRole('button',{name:'删除战局 ' + id,exact:true});
    const row = (tab, id) => tab.locator('.saved-battle').filter({has:removeButton(tab,id)});
    await reader.bringToFront();
    await saved(reader).click();
    await row(reader,active.id).getByRole('button',{name:/打开战局/}).click();
    await reader.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    assert((await page.request.post(hold)).ok(), 'Could not hold the fixed checkpoint');
    const flip = reader.waitForResponse(r => r.url() === active.path + '/next' && r.request().method() === 'POST');
    await reader.getByRole('button',{name:'推进下一史料事件',exact:true}).click();
    await reader.waitForFunction(async url => (await (await fetch(url)).json()).reached === true, hold, {timeout:8000});

    await page.bringToFront();
    await saved(page).click();
    const dialog = page.getByRole('dialog',{name:'删除已保存战局'});
    const confirm = dialog.getByRole('button',{name:'确认删除',exact:true});
    async function remove(item) {
      await removeButton(page,item.id).click();
      const [reply] = await Promise.all([
        page.waitForResponse(r => r.url().split('?')[0] === item.path && r.request().method() === 'DELETE'),
        confirm.click(),
      ]);
      return reply;
    }
    const blocked = await remove(active);
    assert(blocked.status() === 409, 'Deletion did not refuse the active archive');
    await dialog.getByRole('alert').filter({hasText:'此史料存档正在处理'}).waitFor();
    await dialog.getByRole('button',{name:'取消',exact:true}).click();
    assert(await row(page,active.id).isVisible(), 'Active archive disappeared after rejection');
    const deleted = await remove(idle);
    assert(deleted.ok(), 'Another archive blocked an independent deletion');
    await row(page,idle.id).waitFor({state:'detached'});
    assert((await page.request.get(idle.path)).status() === 404, 'Deleted archive is still registered');

    assert((await page.request.delete(hold)).ok(), 'Could not release the fixed checkpoint');
    assert((await flip).ok(), 'The surviving reader did not finish its own advance');
    await reader.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    const final = (await (await page.request.get(api + '/api/sessions')).json()).sessions;
    assert(final.length === 1 && final[0].session_id === active.id && final[0].turn_count === 1,
      'Final list does not contain exactly the advanced survivor');
    assert(!errors.length, errors.join(', '));
    return {activeDelete:blocked.status(), independentDelete:deleted.status(), survivor:active.id, removed:idle.id,
      survivorEntry:2, rows:final.length, pageErrors:errors};
  } finally {
    if (hold) await page.request.delete(hold);
    await reader.close();
  }
}
