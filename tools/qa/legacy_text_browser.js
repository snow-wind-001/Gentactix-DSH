async (page,{origin,titles}) => {
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) throw Error('local fixture required');
  const errors=[], checks={};
  page.on('pageerror',e=>errors.push(e.name));
  await page.route('**/*', r=>r.request().url().startsWith(origin+'/') ? r.continue() : r.abort());
  for (const [name,title] of Object.entries(titles)) {
    await page.goto(origin+'/'+name+'.html');
    const label = page.locator('.unit-name');
    const popup = page.locator('.leaflet-popup-content');
    const markerFound = (await label.count())===1;
    if (markerFound) await page.locator('.leaflet-marker-icon').click({timeout:3000});
    const text = await popup.count() ? await popup.textContent() : '';
    checks[name] = {label:markerFound && (await label.textContent()).includes(title),
      title:text.includes(title), type:text.includes('资料 <目录>'), literal:text.includes('<vol> & 复印')};
  }
  return {passed:!errors.length && Object.values(checks).every(row=>Object.values(row).every(Boolean)),checks,pageErrors:errors};
}
