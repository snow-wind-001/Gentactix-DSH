// Follow the user guide against a real nginx gateway whose upstream is not yet listening.
import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname,join} from 'node:path';

const [dependency, engine, origin, gate, phase] = process.argv.slice(2);
assert(/^http:\/\/localhost:[1-9][0-9]{0,4}$/.test(origin));
const browser = await createRequire(import.meta.url)(dependency)[engine].launch();
const bookmark = '/reader/classroom/?qa=bookmark#classroom';
const browserState = join(dirname(gate),'browser-state.json');

try {
  const context = await browser.newContext({viewport:{width:1280,height:820},
    storageState:phase==='cold' ? browserState : undefined});
  await context.route(url => url.origin !== origin, route => route.abort());
  const page = await context.newPage();
  context.setDefaultTimeout(20000);
  const writes = [];
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    const {origin: source, pathname} = new URL(request.url());
    if (source === origin && pathname.startsWith('/api/') && !['GET','OPTIONS'].includes(request.method())) {
      writes.push([request.method(),pathname]);
    }
  });

  async function open(path, navigate=()=>page.goto(origin+path)) {
    const [module,styles,helper,response] = await Promise.all([
      page.waitForResponse(item => /\/assets\/index-[^/]+\.js$/.test(new URL(item.url()).pathname)),
      page.waitForResponse(item => /\/assets\/index-[^/]+\.css$/.test(new URL(item.url()).pathname)),
      page.waitForResponse(item => item.url()===origin+'/startup-reload.js'),
      page.waitForResponse(item => item.request().isNavigationRequest() && item.url()===(origin+path).split('#')[0]),
      navigate(),
    ]);
    assert.equal(response.status(),200);
    assert.equal(page.url(),origin+path);
    assert.match(response.headers()['cache-control'],/no-store/);
    assert.equal(helper.status(),200);
    assert.match(helper.headers()['content-type'],/^(?:application|text)\/(?:x-)?javascript/);
    assert.match(helper.headers()['cache-control'],/no-store/);
    for (const [asset,type] of [[module,/^(?:application|text)\/(?:x-)?javascript/],[styles,/^text\/css/]]) {
      assert.equal(asset.status(),200);
      assert.match(new URL(asset.url()).pathname,/^\/assets\//);
      assert.match(asset.headers()['content-type'],type);
    }
    assert.equal(await page.evaluate(() => window.gentactix?.backendUrl),origin);
    const favicon = await page.locator('link[rel=icon]').getAttribute('href');
    assert.equal(new URL(favicon,page.url()).href,origin+'/icons/gentactix.png');
  }

  const entry = index => page.locator('.workspace-clock').getByText(`史料事件 ${index}`,{exact:true});
  async function productIcon() {
    await page.waitForFunction(() => [...document.querySelectorAll('.product-mark img')]
      .some(icon => icon.naturalWidth > 0 && new URL(icon.currentSrc).pathname === '/icons/gentactix.png'));
  }

  async function checkColdReopen() {
    for (const [path,reload] of [[bookmark,false],[bookmark,true],['/reader/',false],['/course/reader',false],['/',false]]) {
      await open(path,reload ? ()=>page.reload() : undefined);
      await entry(2).waitFor();
      await productIcon();
      await page.getByRole('button',{name:'推进下一史料事件',exact:true}).and(page.locator(':enabled')).waitFor();
      // Wait for one actual response rather than whole-page network idleness.
      const poll = await page.waitForEvent('requestfinished',request => request.method()==='GET' &&
        /^\/api\/sessions\/[a-f0-9]{12}\/progress$/.test(new URL(request.url()).pathname));
      assert((await poll.response())?.ok());
      assert.equal(await page.getByTestId('startup-fallback').count(),0);
    }
    const health = await (await page.request.get(origin+'/api/health')).json();
    assert(health.status==='ok' && !health.runtime.enabled && !health.harness_started);
    assert.equal(health.session_count,1);
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    return {engine,scenario:'cold-bookmark',routes:[bookmark,'/reader/','/course/reader','/'],
      ordinaryReload:true,entry:2,sessionCount:health.session_count,writes,loadedIcons:true,pageErrors:errors};
  }

  async function checkDelayedApi() {
    let retries = 0;
    const unavailableCatalog = page.waitForResponse(
      response => response.url() === origin + '/api/battles' && response.status() === 502 && ++retries === 3);
    if (phase==='nested') {
      const module = url => url.origin===origin && /^\/assets\/index-[^/]+\.js$/.test(url.pathname);
      const withheld = route => route.fulfill({status:404,body:'QA: main module unavailable'});
      const link = page.getByTestId('startup-fallback').getByRole('link',{name:'重新载入页面',exact:true});
      await page.route(module,withheld);
      try {
        assert((await page.goto(origin+bookmark)).ok());
        await link.waitFor();
        assert.equal(await link.getAttribute('href'),origin+bookmark);
      } finally {
        await page.unroute(module,withheld);
      }
      await open(bookmark,()=>link.press('Enter'));
      await productIcon();
    } else {
      assert.equal((await page.goto(origin)).status(), 200);
    }
    await unavailableCatalog;
    await page.getByText('后端未连接',{exact:true}).waitFor();
    await page.getByRole('alert').filter({hasText:'暂时无法读取战役目录。'}).waitFor();
    const blockedHealth = await page.request.get(origin + '/api/health');
    assert.equal(blockedHealth.status(), 502);
    assert.deepEqual(writes,[]);
    if (engine === 'chromium') {
      await page.screenshot({path:join(dirname(dirname(gate)),'backend-not-ready.png')});
    }

    writeFileSync(gate,'start\n');
    let health;
    for (let remaining = 25; remaining > 0; remaining--) {
      const response = await page.request.get(origin + '/api/health',{timeout:2000});
      if (response.ok()) { health = await response.json(); break; }
      await new Promise(resolve => setTimeout(resolve, 400));
    }
    assert(health?.status === 'ok' && !health.runtime.enabled && !health.harness_started);
    assert.equal(health.session_count,0);

    const button = name => page.getByRole('button',{name,exact:true});
    await button('重新检查运行状态').press('Enter');
    await page.getByText('后端就绪',{exact:true}).waitFor();
    await button('重试读取战役目录').press('Enter');
    await page.getByRole('textbox',{name:'搜索战役',exact:true}).fill('受降总览');
    await page.locator('.battle-option').first().press('Enter');
    await button('阅读固定史料').press('Enter');
    assert.equal(await page.getByLabel('执行方式',{exact:true}).inputValue(),'source');
    await page.getByLabel('回溯史料版本',{exact:true}).selectOption('1.4.0');
    assert.deepEqual(writes,[]);
    const [response] = await Promise.all([
      page.waitForResponse(response => response.url() === origin + '/api/sessions/fixed-launch' &&
        response.request().method() === 'POST'),
      button('进入回溯分析').press('Enter'),
    ]);
    assert(response.ok());
    await entry(1).waitFor();
    assert.deepEqual(writes,[['POST','/api/sessions/fixed-launch']]);
    let archive;
    if (phase==='nested') {
      assert.equal(page.url(),origin+bookmark);
      await productIcon();
      const {session_id: sid} = await response.json();
      assert.match(sid,/^[a-f0-9]{12}$/);
      const nextPath = `/api/sessions/${sid}/next`;
      const [advanced] = await Promise.all([
        page.waitForResponse(item => item.url() === origin + nextPath && item.request().method() === 'POST'),
        button('推进下一史料事件').and(page.locator(':enabled')).press('Enter'),
      ]);
      assert(advanced.ok());
      await entry(2).waitFor();
      assert.deepEqual(writes,[['POST','/api/sessions/fixed-launch'],['POST',nextPath]]);
      await context.storageState({path:browserState,indexedDB:true});
      archive={id:sid,entry:2,writesAfterAdvance:writes.length,bookmark,loadedIcons:true,startupLinkPreservedBookmark:true};
    }
    assert.deepEqual(errors,[]);
    if (engine === 'chromium') {
      await page.screenshot({path:join(dirname(dirname(gate)),'fixed-reader-ready.png')});
    }
    return {engine,scenario:'delayed-api',initialGatewayStatus:502,lateHealthRecovered:true,
      catalogueRecovered:true,selectedVersion:'1.4.0',entry:1,writesBeforeConfirmation:0,writesAfterConfirmation:1,archive,
      pageErrors:errors};
  }

  console.log(JSON.stringify(phase==='cold' ? await checkColdReopen() : await checkDelayedApi()));
} finally {
  await browser.close();
}
