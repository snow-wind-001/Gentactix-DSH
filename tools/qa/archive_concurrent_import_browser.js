// Two fixed-source reader imports against an isolated local backend, no model calls.
async page => {
  const api = 'http://127.0.0.1:18766';
  const ui = 'http://127.0.0.1:15174/?backend=' + api;
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  assert(await page.evaluate(() => location.href) === ui, 'Open the isolated reader URL on port 18766');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.session_count === 0 && !health.harness_started && health.runtime?.enabled === false,
    'Use a fresh reader backend with native runtime disabled');
  const fixtures = [];
  for (const [i, title] of ['课堂讲义甲', '课堂讲义乙'].entries()) {
    const created = await page.request.post(api + '/api/sessions', {data:{
      scenario:title, battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:'1.2.4',
    }});
    assert(created.ok(), 'Could not create isolated archive');
    const id = (await created.json()).session_id;
    const path = api + '/api/sessions/' + id;
    assert((await page.request.post(path + '/init')).ok(), 'Could not open fixture');
    if (i === 1) assert((await page.request.post(path + '/next', {data:{expected_turn:0}})).ok(), 'Cannot advance fixture');
    const download = await page.request.get(path + '/export?compact=true');
    assert(download.ok(), 'Could not export fixture');
    const raw = await download.text();
    assert((await page.request.delete(path)).ok(), 'Could not make the exported ID available');
    fixtures.push({id,title,raw,entry:i+1});
  }

  const context = page.context();
  const errors = [];
  const other = await context.newPage();
  const duplicate = await context.newPage();
  const tabs = [page, other];
  const importUrl = api + '/api/sessions/import';
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const ready = [];
  const watches = [page, other, duplicate];
  await context.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  for (const tab of watches) tab.on('pageerror', error => errors.push(error.message));

  const confirm = (dialog) => dialog.getByRole('button', {name:'确认导入并打开',exact:true});
  async function choose(tab, fixture) {
    await tab.bringToFront();
    await tab.getByRole('button',{name:'导入战局',exact:true}).click();
    const dialog = tab.getByRole('dialog',{name:'导入已保存战局'});
    await dialog.getByLabel('战局 JSON 文件').evaluate((el, value) => {
      const selection = new DataTransfer();
      selection.items.add(new File([value.raw], value.title + '.json', {type:'application/json'}));
      el.files = selection.files;
      el.dispatchEvent(new Event('change', {bubbles:true}));
    }, fixture);
    await dialog.getByTestId('import-replay-details').filter({hasText:'第 ' + fixture.entry + ' 条'}).waitFor();
    return dialog;
  }

  try {
    await Promise.all([other.goto(ui), duplicate.goto(ui)]);
    const dialogs = [await choose(page, fixtures[0]), await choose(other, fixtures[1])];
    for (const tab of tabs) {
      await tab.route(importUrl, async route => {
        if (route.request().method() !== 'POST') { await route.continue(); return; }
        ready.push(route.request().postDataJSON().import_request_id);
        if (ready.length === 2) release();
        await gate;
        await route.continue();
      });
    }
    const confirms = tabs.map(tab => tab.waitForResponse(r => r.url() === importUrl && r.request().method() === 'POST'));
    for (const [i, tab] of tabs.entries()) {
      await tab.bringToFront();
      await confirm(dialogs[i]).click();
    }
    const replies = await Promise.all(confirms);
    assert(ready.length === 2 && new Set(ready).size === 2 && replies.every(r => r.status() === 200),
      'Two independent confirmations did not both succeed');
    for (const [i, tab] of tabs.entries()) {
      const fixture = fixtures[i];
      assert((await replies[i].json()).session_id === fixture.id, 'Import opened the wrong archive');
      await tab.locator('.workspace-clock').getByText('史料事件 ' + fixture.entry, {exact:true}).waitFor();
    }
    const conflict = await choose(duplicate, fixtures[0]);
    await conflict.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
    assert(await confirm(conflict).isDisabled(), 'Duplicate is not blocked at preview');
    const saved = (await (await page.request.get(api + '/api/sessions')).json()).sessions;
    assert(saved.length === 2 && fixtures.every(item => saved.some(row =>
      row.session_id === item.id && row.turn_count === item.entry - 1)), 'Stored archives differ from the two confirmed files');
    assert(!(await (await page.request.get(api + '/api/health')).json()).harness_started && errors.length === 0,
      'Unexpected model activity or page exception');
    return {simultaneous:ready.length, statuses:replies.map(r => r.status()),
      entries:fixtures.map(f => f.entry), duplicateBlocked:true, saved:saved.length, pageErrors:errors};
  } finally {
    release();
    await other.close();
    await duplicate.close();
  }
}
