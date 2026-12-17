// Work with a fresh, isolated fixed-reader API on 18768 and frontend preview on 15174.
async page => {
  const api = 'http://127.0.0.1:18768';
  const ui = 'http://127.0.0.1:15174/?backend=' + api;
  const baseline = page.url() === ui + '&baseline=1';
  const narrow = page.url() === ui + '&narrow=1';
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  assert(page.url() === ui || baseline || narrow, 'Open the isolated reader URL');
  const initial = await (await page.request.get(api+'/api/health')).json();
  assert(initial.session_count === 0 && initial.runtime?.enabled === false && !initial.harness_started,
    'Use an empty checkpoint store with native runtime disabled');
  const context = page.context();
  const other = await context.newPage();
  if (narrow) {
    await page.setViewportSize({width:390,height:844});
    await other.setViewportSize({width:390,height:844});
  }
  const errors = [];
  for (const tab of [page, other]) tab.on('pageerror', err => errors.push(err.message));
  await context.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  try {
    const fixtures = [];
    for (const name of ['将在另一窗口移除的讲义', '另一窗口后打开的讲义']) {
      const made = await page.request.post(api+'/api/sessions', {data:{
        scenario:name, battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
        product_mode:'analysis', simulation_mode:'replay', history_source_only:true, historical_source_version:'1.2.4',
      }});
      assert(made.ok(), 'Could not create fixture');
      const id = (await made.json()).session_id;
      const path = api + '/api/sessions/' + id;
      assert((await page.request.post(path+'/init')).ok(), 'Could not initialize fixture');
      fixtures.push({id,path,name});
    }
    const [removed, survivor] = fixtures;
    await Promise.all([page.reload(), other.goto(ui)]);
    const list = tab => tab.getByRole('tab',{name:/已保存战局/});
    const deletedButton = (tab,id) => tab.getByRole('button',{name:'删除战局 '+id,exact:true});
    const row = (tab,id) => tab.locator('.saved-battle').filter({has:deletedButton(tab,id)});
    const workspace = tab => tab.getByTestId('map-workbench');
    const advance = tab => tab.getByRole('button',{name:'推进下一史料事件',exact:true});
    async function open(tab, item) {
      await tab.bringToFront();
      await list(tab).click();
      await row(tab,item.id).getByRole('button',{name:/打开战局/}).click();
      await workspace(tab).waitFor();
    }
    await open(page, removed);
    const progressUrl = removed.path+'/progress';
    await page.route(progressUrl, route => route.fulfill({status:404,contentType:'text/plain',body:'QA: proxy route missing',
      headers:{'Access-Control-Allow-Origin':'http://127.0.0.1:15174'}}), {times:1});
    await page.waitForResponse(r => r.url()===progressUrl && r.status()===404);
    assert(await workspace(page).isVisible(), 'An unclassified proxy 404 discarded a valid archive');
    const archiveMissingNotice = page.getByTestId('archive-no-longer-saved');
    assert(!await archiveMissingNotice.isVisible(), 'An unclassified proxy 404 was mistaken for deletion');

    await open(other, survivor);
    const before = await other.evaluate(() => localStorage.getItem('gentactix-session'));
    assert(before === survivor.id, 'The later choice was not recorded');
    await other.getByTestId('top-controls').click();
    await other.getByRole('button',{name:'想定管理',exact:true}).click();
    await list(other).click();
    await deletedButton(other,removed.id).click();
    const status = page.waitForResponse(r => r.url()===progressUrl && r.status()===404);
    const deletion = await Promise.all([
      other.waitForResponse(r => r.url().split('?')[0]===removed.path && r.request().method()==='DELETE'),
      other.getByRole('dialog',{name:'删除已保存战局'}).getByRole('button',{name:'确认删除',exact:true}).click(),
    ]);
    assert(deletion[0].ok(), 'The other window did not delete the archive');
    await status;
    if (baseline) {
      assert(await workspace(page).isVisible() && await advance(page).isEnabled(),
        'Baseline no longer shows the stale actionable workspace');
      return {baseline:true,deleted:removed.id,workspaceStillVisible:true,advanceStillEnabled:true};
    }
    await archiveMissingNotice.waitFor();
    assert(!await workspace(page).isVisible() && !await advance(page).isVisible(),
      'Deleted archive still exposes an advance action');
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      'The deletion notice overflows the viewport');
    assert(await page.evaluate(() => localStorage.getItem('gentactix-session')) === survivor.id,
      'The stale window cleared the other window’s newer selection');
    let repeated = 0;
    const watch = req => { if (req.url() === progressUrl) repeated++; };
    page.on('request', watch);
    await page.waitForTimeout(3400); // longer than one idle polling interval
    page.off('request', watch);
    assert(repeated === 0, 'The removed archive is still being polled');
    await page.bringToFront();
    assert(await archiveMissingNotice.evaluate(el => el === document.activeElement),
      'Keyboard focus was not restored to the notice');
    await page.reload();
    await workspace(page).waitFor();
    const selected = await page.evaluate(() => localStorage.getItem('gentactix-session'));
    assert(selected === survivor.id, 'Cold page restore did not retain the newer archive');
    // Delete the now-current archive directly, without letting another tab
    // clear the browser pointer first. The stale reader must clear its own.
    assert((await page.request.delete(survivor.path)).ok(), 'Could not remove the last fixture');
    await archiveMissingNotice.waitFor();
    assert(await page.evaluate(() => localStorage.getItem('gentactix-session')) === null,
      'The removed active archive is still selected');
    await page.waitForFunction(backend => new Promise(resolve => {
      const opening = indexedDB.open('gentactix-web-resume');
      opening.onerror = () => resolve(false);
      opening.onsuccess = () => {
        const db = opening.result;
        const read = db.transaction('active').objectStore('active').get(backend);
        read.onsuccess = () => {
          db.close();
          const saved = read.result;
          resolve(saved === null || (saved && Object.hasOwn(saved,'selection') && saved.selection === null));
        };
        read.onerror = () => { db.close(); resolve(false); };
      };
    }), api);
    await page.evaluate(id => localStorage.setItem('gentactix-session',id), survivor.id);
    let restoredDeleted = false;
    page.on('request', request => { if (request.url() === survivor.path) restoredDeleted = true; });
    await page.reload();
    await page.getByRole('heading',{name:'创建推演想定',exact:true}).waitFor();
    await page.waitForFunction(() => localStorage.getItem('gentactix-session') === null);
    await page.locator('.battle-option').first().waitFor();
    assert(!restoredDeleted, 'A stale browser mirror reopened the deleted archive');
    assert(!await workspace(page).isVisible(), 'The deleted active pointer was revived');
    assert(!errors.length, errors.join(', '));
    return {proxy404Preserved:true,confirmedRemovalExited:true,retiredPolls:repeated,
      otherSelectionRetained:true,restored:survivor.id,removed:removed.id,lastSelectionCleared:true,
      keyboardFocusRestored:true,viewport:narrow?390:'desktop',pageErrors:errors};
  } finally {
    await other.close();
  }
}
