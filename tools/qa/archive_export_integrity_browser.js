// Loopback fixed-archive export integrity checks. Add &baseline=1 to measure the old behavior.
async page => {
  const origin = 'http://127.0.0.1:15174', api = 'http://127.0.0.1:18790';
  const url = origin + '/?backend=' + api;
  const baseline = page.url() === url + '&baseline=1';
  const assert = (ok, detail) => { if (!ok) throw Error(detail); };
  assert(baseline || page.url() === url, 'Open the isolated export integrity QA URL');
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.runtime?.enabled === false && !health.harness_started, 'Use an isolated fixed archive');
  const created = await page.request.post(api + '/api/sessions',{data:{
    scenario:'课堂档案导出',battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09', product_mode:'analysis',
    simulation_mode:'replay',historical_source_version:'1.2.4',history_source_only:true,
  }});
  assert(created.ok(), 'Cannot create the archive fixture');
  const {session_id:id} = await created.json();
  const path = api + '/api/sessions/' + id;
  assert((await page.request.post(path + '/init')).ok(), 'Cannot initialize the fixture');
  const healthHeader = 'x-gentactix-archive-sha256';
  const isExport = value => String(value).startsWith(path + '/export?compact=true&');
  const errors = [], downloads = [], writes = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('download', file => downloads.push(file.suggestedFilename()));
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/, route => route.abort());
  await page.reload({waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="' + id + '"]').getByRole('button',{name:/打开战局/}).click();
  await page.getByTestId('map-workbench').waitFor();
  await page.getByTestId('top-controls').click();
  const action = page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导出紧凑史料存档',exact:true});
  const feedback = page.getByTestId('archive-export-feedback');
  const malformed = '{"format":"gentactix-session-v2","session":{"id":,' + JSON.stringify(id) + '}}';
  const inject = async (raw, hash) => {
    await page.route(isExport, route => route.fulfill({status:200,contentType:'application/json',body:raw,
      headers:{'access-control-allow-origin':origin,
        ...(hash===undefined ? {} : {[healthHeader]:hash,'access-control-expose-headers':healthHeader})},
    }),{times:1});
  };
  await inject(malformed);
  if (baseline) {
    const [saved] = await Promise.all([page.waitForEvent('download'), action.click()]);
    assert(!await saved.failure(), 'Baseline did not complete the invalid download');
    return {acceptedMalformedPortableEnvelope:true, downloads:downloads.length, bytesSavedWithoutError:true};
  }
  const invalid = '服务器没有返回可识别的便携存档。';
  const badHash = '导出存档完整性校验失败';
  await action.click();
  await feedback.filter({hasText:invalid}).waitFor();
  assert(!downloads.length && await action.isEnabled(), 'Malformed JSON downloaded or disabled retry');
  await inject(JSON.stringify({format:'gentactix-session-v2',session:{id}}));
  await action.click();
  await feedback.filter({hasText:invalid}).waitFor();
  assert(!downloads.length, 'An incomplete compact archive was downloaded');

  const real = await page.request.get(path + '/export?compact=true');
  assert(real.ok() && /^[0-9a-f]{64}$/.test(real.headers()[healthHeader]), 'Server did not return an archive digest');
  const raw = await real.text();
  await inject(raw + ' ', real.headers()[healthHeader]); // Changes bytes while preserving valid JSON.
  await action.click();
  await feedback.filter({hasText:badHash}).waitFor();
  assert(!downloads.length && await action.isEnabled(), 'Changed bytes passed digest verification');
  await inject(raw, 'invalid-digest');
  await action.click();
  await feedback.filter({hasText:badHash}).waitFor();
  assert(!downloads.length, 'A malformed digest was treated as verified');

  await inject(raw); // Older backend without export digest.
  const [legacy] = await Promise.all([page.waitForEvent('download'), action.click()]);
  assert(!await legacy.failure(), 'Valid legacy archive without a digest could not download');
  const [response, current] = await Promise.all([page.waitForResponse(r => isExport(r.url())),
    page.waitForEvent('download'), action.click()]);
  assert(response.ok() && !await current.failure() && downloads.length===2 &&
    await response.headerValue(healthHeader)===real.headers()[healthHeader], 'Verified export could not download');
  await page.evaluate(() => Object.defineProperty(crypto,'subtle',{value:undefined,configurable:true}));
  const [noCrypto] = await Promise.all([page.waitForEvent('download'), action.click()]);
  assert(!await noCrypto.failure() && downloads.length===3, 'Renderer without SubtleCrypto could not use the JSON fallback');
  assert(!writes.length && !errors.length && (await (await page.request.get(path)).json()).turn_count===0,
    'Verification changed the checkpoint or caused an uncaught browser error');
  return {malformedBlocked:true,incompleteBlocked:true,wrongDigestBlocked:true,invalidDigestBlocked:true,
    validLegacyDownloaded:true,verifiedDownloaded:true,validWithoutSubtleCrypto:true,
    downloads:downloads.length,writes:writes.length,uncaughtErrors:errors.length};
}
