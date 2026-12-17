// Real loopback reader with browser persistence fault injection, no model or simulator.
async page => {
  const api = 'http://127.0.0.1:18784', origin = 'http://127.0.0.1:15174';
  const url = origin + '/?backend=' + api;
  const baseline = page.url() === url + '&baseline=1';
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  assert(baseline || page.url() === url, 'Open the isolated archive storage QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Use an isolated fixed-source API');
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  const reads = [], writes = [], errors = [];
  page.on('request', request => {
    if (!request.url().startsWith(api + '/api/')) return;
    if (request.method() === 'GET') reads.push(request.url());
    else if (request.method() !== 'OPTIONS') writes.push(request.method() + ' ' + request.url().split('?')[0]);
  });
  page.on('pageerror', error => errors.push(error.message));
  const fixture = async version => {
    const created = await page.request.post(api + '/api/sessions',{data:{
      scenario:'课堂固定档案',battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
      product_mode:'analysis',simulation_mode:'replay',history_source_only:true,historical_source_version:version,
    }});
    assert(created.ok(), 'Cannot create archive fixture');
    const {session_id:id} = await created.json();
    const path = api + '/api/sessions/' + id;
    assert((await page.request.post(path + '/init')).ok(), 'Cannot initialize archive fixture');
    return {id,path};
  };
  const [first,second] = [await fixture('1.2.0'),await fixture('1.2.4')];
  const workbench = page.getByTestId('map-workbench');
  const start = page.getByRole('tab',{name:/已保存战局/});
  const edition = tag => page.getByTestId('archive-reader-edition').filter({hasText:tag}).waitFor({state:'attached'});
  const row = item => page.locator('[data-session-id="' + item.id + '"]');
  const open = async item => {
    await row(item).getByRole('button',{name:/打开战局/}).click();
    await workbench.waitFor();
  };
  const list = async () => {
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    await start.click();
  };
  const savedLocally = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const waitForDurable = id => page.waitForFunction(({api,id}) => new Promise(resolve => {
    const opening = indexedDB.open('gentactix-web-resume',1);
    opening.onerror = () => resolve(false);
    opening.onsuccess = () => {
      const db = opening.result;
      const request = db.transaction('active','readonly').objectStore('active').get(api);
      request.onerror = () => { db.close(); resolve(false); };
      request.onsuccess = () => {
        db.close();
        const raw = request.result;
        const value = raw && Object.hasOwn(raw,'selection') ? raw.selection : raw;
        resolve(id===null ? value===null : value?.id===id || value===id);
      };
    };
  }), {api,id});
  const blockDurableWrites = () => page.evaluate(() => {
    const transaction = IDBDatabase.prototype.transaction;
    IDBDatabase.prototype.transaction = function(stores, mode, ...params) {
      if (mode === 'readwrite') throw new DOMException('QA browser persistence unavailable','InvalidStateError');
      return transaction.call(this,stores,mode,...params);
    };
  });

  await page.reload({waitUntil:'domcontentloaded'});
  await start.click();
  await open(first);
  await waitForDurable(first.id);
  await list();
  await blockDurableWrites();
  await open(second);
  await edition('1.2.4');
  assert(await savedLocally()===second.id, 'Browser fallback did not record the user choice');
  await waitForDurable(first.id); // The fault left the first value intact in IndexedDB.
  await page.reload({waitUntil:'domcontentloaded'}); // The IDB fault is gone in the fresh document.
  await workbench.waitFor();
  if (baseline) {
    await edition('1.2.0');
    return {lostRecentChoice:await savedLocally()===first.id, restoredEdition:'1.2.0'};
  }
  await edition('1.2.4');
  assert(await savedLocally()===second.id,'A stale durable choice took over the fresh fallback value');
  await waitForDurable(second.id);

  await list();
  await blockDurableWrites();
  await page.route(second.path + '/progress', route => route.fulfill({status:200,
    json:{active:false,progress:{}}, headers:{'access-control-allow-origin':origin}}));
  await row(second).getByRole('button',{name:'删除战局 ' + second.id,exact:true}).click();
  await page.getByRole('dialog',{name:'删除已保存战局'}).getByRole('button',{name:'确认删除',exact:true}).click();
  await row(second).waitFor({state:'detached'});
  assert(await savedLocally()===null, 'Deleting the selected archive did not clear the fallback');
  await waitForDurable(second.id);
  const before = reads.length;
  await page.reload({waitUntil:'domcontentloaded'});
  await page.locator('.battle-option').first().waitFor();
  await waitForDurable(null);
  assert(!await workbench.isVisible() && !reads.slice(before).includes(second.path),
    'Old durable choice was read or reopened after it was explicitly cleared');

  await start.click();
  await page.evaluate(backend => {
    const setItem = Storage.prototype.setItem;
    Storage.prototype.setItem = function(key,value) {
      if (key === 'gentactix-session-binding:' + backend) throw new DOMException('QA mirror unavailable','QuotaExceededError');
      return setItem.call(this,key,value);
    };
  }, api);
  await open(first);
  await waitForDurable(first.id);
  assert(await savedLocally()===null, 'Test did not leave the browser mirror with the earlier state');
  await page.reload({waitUntil:'domcontentloaded'});
  await workbench.waitFor();
  await edition('1.2.0');
  assert(await savedLocally()===first.id && !errors.length && writes.length===1 && writes[0]==='DELETE ' + second.path,
    'Unexpected restore outcome, error, or backend write');
  return {lastSelectionPreserved:true, durableRepaired:true, clearPreserved:true, durableWinsOverOlderMirror:true,
    userRequestedDeletions:writes.length, uncaughtErrors:errors.length};
}
