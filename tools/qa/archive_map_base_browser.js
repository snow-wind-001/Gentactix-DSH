// Use an isolated reader API on 18742. Tile providers are intercepted and
// never contacted. The fixed archives and their transitions use the real API.
async page => {
  const api = 'http://127.0.0.1:18742';
  const ui = 'http://127.0.0.1:15174/?backend=' + api;
  const width = Number(await page.evaluate(() => new URLSearchParams(location.search).get('width'))) || 1440;
  await page.setViewportSize({width,height:900});
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.name));
  const obtain = async path => {
    const response = await page.request.get(api + path);
    if (!response.ok()) throw Error('Isolated archive API returned HTTP ' + response.status());
    return response.json();
  };
  const health = await obtain('/api/health');
  if (health.harness_started || health.runtime?.enabled !== false) throw Error('Use the isolated reader API');
  const seed = async (battle, version) => {
    const made = await page.request.post(api + '/api/sessions', {data:{
      scenario:'固定档案地图测试',battle,product_mode:'analysis',simulation_mode:'replay',
      history_source_only:true,historical_source_version:version,
    }});
    if (!made.ok()) throw Error('Could not create the map fixture');
    const {session_id:id} = await made.json();
    const path = '/api/sessions/' + id;
    if (!(await page.request.post(api + path + '/init')).ok()) throw Error('Could not read the first archived source');
    return {id,path,data:await obtain(path)};
  };
  const located = await seed('抗日战争-第二次长沙会战-1941.09.07至1941.10.09','1.2.4');
  const unlocated = await seed('长平之战','1.0.0');
  if (!located.data.war_state.history_replay.geo_references.length ||
      unlocated.data.war_state.history_replay.geo_references.length) throw Error('Incorrect map fixture provenance');
  const exported = await page.request.get(api + unlocated.path + '/export?compact=true');
  const raw = await exported.text();
  if (!exported.ok() || !(await page.request.delete(api + unlocated.path)).ok())
    throw Error('Cannot stage a real unlocated archive import');
  const tileCalls = [];
  let mode = 'stall';
  let release, seen;
  const held = new Promise(resolve => { release = resolve; });
  const asked = new Promise(resolve => { seen = resolve; });
  const tile = '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#416578"/></svg>';
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, async route => {
    const url = route.request().url();
    tileCalls.push(url);
    if (mode === 'stall') {
      seen();
      await held;
      try { await route.abort(); } catch { /* the map already removed this layer */ }
    } else if (mode === 'failure') {
      await route.abort();
    } else {
      await route.fulfill({contentType:'image/svg+xml',body:tile});
    }
  });
  const scope = page.getByTestId('map-workbench');
  const map = scope.getByRole('region', {name:'战场态势地图',exact:true});
  const status = scope.getByTestId('map-base-status');
  const markerNotice = scope.getByTestId('history-deployment-gap');
  const workspaceLayerButton = page.getByTestId('top-layers');
  const offlineControl = page.getByTestId('top-panel').getByRole('button', {name:'离线轮廓',exact:true});
  const leafletToggle = map.locator('.leaflet-control-layers-toggle');
  const controlRows = map.locator('.leaflet-control-layers-base label');
  const selectedLabel = () => controlRows.evaluateAll(controls =>
    controls.find(label => label.querySelector('input').checked)?.textContent.trim() ?? '');
  const selectLayer = name => controlRows.filter({hasText:name}).locator('input').evaluate(input => input.click());
  const inView = entry => page.locator('.workspace-clock').getByText('史料事件 ' + entry, {exact:true});
  const doubleFrame = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  await page.goto(ui, {waitUntil:'domcontentloaded'});
  await page.evaluate(id => {
    localStorage.setItem('gentactix-session', id);
    localStorage.removeItem('gentactix-map-base-v1');
  }, located.id);
  await page.reload({waitUntil:'domcontentloaded'});
  try {
    await map.waitFor();
    await asked;
    await leafletToggle.press('Enter');
    await controlRows.filter({hasText:'离线地理轮廓'}).waitFor();
    await workspaceLayerButton.click();
    await offlineControl.click();
    await status.getByText(/无道路与高程/).waitFor();
  } finally {
    mode = 'failure';
    release();
  }
  await doubleFrame();
  const noticeBox = await markerNotice.boundingBox();
  const baseBox = await status.boundingBox();
  const attribution = await map.locator('.leaflet-control-attribution').boundingBox();
  if (!noticeBox || !baseBox || (noticeBox.x < baseBox.x + baseBox.width &&
      baseBox.x < noticeBox.x + noticeBox.width && noticeBox.y < baseBox.y + baseBox.height &&
      baseBox.y < noticeBox.y + noticeBox.height)) throw Error('Base and source notices overlap');
  if (!attribution || baseBox.y + baseBox.height + 4 > attribution.y)
    throw Error('Attribution does not have clearance below the offline control');
  const totalBeforeReload = tileCalls.length;
  await page.reload({waitUntil:'domcontentloaded'});
  await map.waitFor();
  await status.getByText(/无道路与高程/).waitFor();
  await doubleFrame();
  if (tileCalls.length !== totalBeforeReload) throw Error('Offline preference did not survive reload without a tile request');
  await selectLayer('海洋底图');
  await status.getByText(/在线底图不可用.*已临时显示离线/).waitFor();
  if (!(await selectedLabel()).includes('离线地理轮廓')) throw Error('The failed layer did not switch to the local outline');
  mode = 'online';
  const [ocean] = await Promise.all([
    page.waitForRequest(request => request.url().includes('/World_Ocean_Base/')),
    status.getByRole('button', {name:'恢复在线底图'}).click(),
  ]);
  if (!ocean.url().includes('/World_Ocean_Base/') || !(await selectedLabel()).includes('海洋底图'))
    throw Error('Restore switched to a different online provider');
  await status.waitFor({state:'hidden'});
  const terrainTiles = map.locator('.leaflet-tile-pane img.leaflet-tile-loaded[src*="World_Topo_Map"]');
  const loadedZoom = () => terrainTiles.evaluateAll(images =>
    Math.max(-1,...images.map(image => Number(image.src.match(/\/tile\/(\d+)\//)?.[1] ?? -1))));
  await selectLayer('战术地形图');
  await terrainTiles.first().waitFor();
  const startZoom = await loadedZoom();
  if (startZoom <= 4) throw Error('The located archive never focused its cited places');
  await map.locator('.leaflet-control-zoom-in').press('Enter');
  await page.waitForFunction(target => [...document.querySelectorAll('.map-workbench img.leaflet-tile-loaded[src*="World_Topo_Map"]')]
    .some(image => Number(image.src.match(/\/tile\/(\d+)\//)?.[1]) === target), startZoom + 1);
  const userZoom = await loadedZoom();
  await page.getByRole('button', {name:'推进下一史料事件'}).click();
  await inView(2).waitFor();
  await doubleFrame();
  if (await loadedZoom() !== userZoom) throw Error('Turning the source page reset the map zoom');
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation', {name:'工作台菜单'}).getByRole('button', {name:'导入战局',exact:true}).click();
  const importer = page.getByRole('dialog', {name:'导入已保存战局'});
  await importer.getByLabel('战局 JSON 文件',{exact:true}).evaluate((element, source) => {
    const files = new DataTransfer();
    files.items.add(new File([source], 'unlocated-archive.json', {type:'application/json'}));
    element.files = files.files;
    element.dispatchEvent(new Event('change', {bubbles:true}));
  }, raw);
  await importer.getByRole('button', {name:'确认导入并打开'}).click();
  await inView(1).waitFor();
  await markerNotice.getByText(/没有可标注的地名坐标/).waitFor();
  await terrainTiles.filter({visible:true}).first().waitFor();
  await page.waitForFunction(() => [...document.querySelectorAll('.map-workbench img.leaflet-tile-loaded[src*="World_Topo_Map"]')]
    .some(image => image.src.includes('/tile/4/')));
  await page.waitForFunction(() => !document.querySelector('.map-workbench .leaflet-overlay-pane path'));
  if (pageErrors.length || (await obtain(unlocated.path)).turn_count !== 0)
    throw Error('Changing the archive mutated its reading state or generated a browser exception');
  return {width,chosenOfflineBeforeTileFailure:true,offlineSurvivedReloadWithoutRequests:true,
    onlineOceanRestored:true,nonOverlappingNotices:true,attributionClearance:true,sameArchiveKeptZoom:true,
    unlocatedArchiveResetOldViewport:true,unlocatedEntryNotAdvanced:true,pageErrors};
}
