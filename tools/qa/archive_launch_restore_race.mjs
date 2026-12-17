import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [dependency, raw] = process.argv.slice(2);
const {front,api,engine,sid,version,baseline} = JSON.parse(raw);
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(front) && /^http:\/\/127\.0\.0\.1:\d+$/.test(api));
assert(/^[a-f0-9]{12}$/.test(sid));
const browser = await createRequire(import.meta.url)(dependency)[engine].launch();
const address = front+'/?backend='+api;
const saved = api+'/api/sessions/'+sid;
const results = [];
const exact = name => ({name,exact:true});

async function openProfile() {
  const context = await browser.newContext({viewport:{width:900,height:820}});
  context.setDefaultTimeout(16000);
  await context.route(url=>url.origin!==front && url.origin!==api,route=>route.abort());
  const page = await context.newPage();
  const writes = [], errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  const entry = page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
  const button = name => page.getByRole('button',exact(name));
  const next = page.getByRole('button',exact('推进下一史料事件')).and(page.locator(':enabled'));
  const nextProgress = () => page.waitForEvent('requestfinished',request=>request.url()===saved+'/progress');
  async function openFromList() {
    await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
    const progress = nextProgress();
    await page.locator('[data-session-id="'+sid+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
    await entry.waitFor();
    await progress;
    await next.waitFor();
    assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),sid);
  }
  await page.goto(address);
  await openFromList();
  return {context,page,writes,errors,entry,button,openFromList,next,nextProgress};
}

try {
  const {context,page,writes,errors,entry,button,openFromList} = await openProfile();
  console.error('Testing delayed archive read');
  let release, originReadReady, originCode, delivered;
  const gate = new Promise(resolve => { release=resolve; });
  const fetched = new Promise(resolve => { originReadReady=resolve; });
  const settled = new Promise(resolve => { delivered=resolve; });
  const heldRead = async route => {
    try {
      const upstream = await route.fetch({timeout:12000});
      originCode = upstream.status();
      originReadReady();
      await gate;
      try {
        await route.fulfill({response:upstream});
      } catch {
        // An aborted browser read cannot accept the previously captured response.
      }
    } finally {
      originReadReady();
      delivered();
    }
  };
  await page.route(saved,heldRead);
  await page.reload({waitUntil:'domcontentloaded'});
  await Promise.race([fetched,page.waitForTimeout(17500)]);
  assert.equal(originCode,200,'Expected a genuine, delayed read of the previous archive');
  const interrupted = baseline ? null : page.waitForEvent('requestfailed', request => request.url() === saved);
  const search = page.getByRole('textbox',exact('搜索战役'));
  await search.fill('受降总览');
  await page.locator('.battle-option').first().press('Enter');
  await button('阅读固定史料').press('Enter');
  const edition = page.getByLabel('回溯史料版本',{exact:true});
  await edition.selectOption(version);
  await edition.focus();
  assert.equal(await edition.inputValue(),version);
  release();
  await settled;
  await page.unroute(saved,heldRead);
  if (baseline) {
    await entry.waitFor();
    assert(!await edition.isVisible());
    results.push({engine,case:'late-read',draftVersion:version,originalArchiveReplacedUnsavedDraft:true});
  } else {
    // Once there is a human choice, the original read is aborted, not applied.
    assert(await interrupted);
    assert(await page.getByRole('heading',exact('确认想定参数')).isVisible());
    assert.equal(await edition.inputValue(),version);
    assert(await edition.evaluate(element=>document.activeElement===element));
    assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),sid);
    await button('返回选择').press('Enter');
    assert.equal(await search.inputValue(),'受降总览');
    await openFromList();
    results.push({engine,case:'late-read',draftPreserved:true,focusPreserved:true,explicitReopenEntry:2,writes:0});
  }
  assert.deepEqual(writes,[]);
  assert.deepEqual(errors,[]);
  await context.close();

  if(!baseline) {
    const {context,page,entry,writes,errors,button,next,nextProgress} = await openProfile();
    console.error('Testing passive reopen and explicit reconnect');
    const healthy = page.waitForResponse(response=>response.url()===saved && response.status()===200);
    const progress = nextProgress();
    await page.reload({waitUntil:'domcontentloaded'});
    await healthy;
    await entry.waitFor();
    await progress;
    await next.waitFor();
    results.push({engine,case:'passive-reopen',recoveredEntry:2,writes:0});
    const fault = route=>route.fulfill({status:503,json:{detail:'isolated startup pause'},
      headers:{'access-control-allow-origin':front}});
    await page.route(saved,fault);
    await page.reload({waitUntil:'domcontentloaded'});
    await page.getByRole('alert').filter({hasText:'已保留存档标识'}).waitFor();
    assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),sid);
    await page.unroute(saved,fault);
    const recoveredProgress = nextProgress();
    await button('重新连接').press('Enter');
    await entry.waitFor();
    await recoveredProgress;
    await next.waitFor();
    assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),sid);
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    results.push({engine,case:'503-reconnect',recoveredEntry:2,writes:0});
    await context.close();
  }
  if(!baseline) {
    const {context,page,writes,errors,openFromList} = await openProfile();
    console.error('Testing selection during pending resume storage');
    let readsBeforeChoice = 0;
    page.on('request', request=>{ if (request.url()===saved && request.method()==='GET') readsBeforeChoice++; });
    await page.addInitScript(() => {
      const open = IDBFactory.prototype.open;
      let interrupted = false;
      IDBFactory.prototype.open = function(name,...args) {
        if(name!=='gentactix-web-resume' || interrupted) return open.call(this,name,...args);
        interrupted = true;
        const pending = {};
        window.releaseTestResumeStore = () => pending.onblocked();
        return pending;
      };
    });
    const catalog = page.waitForResponse(response=>response.url()===api+'/api/battles' && response.status()===200);
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>Boolean(window.releaseTestResumeStore));
    await page.getByRole('tab',{name:/战役资料库/}).press('End');
    assert.equal(await page.getByRole('tab',{name:/已保存战局/}).getAttribute('aria-selected'),'true');
    await page.evaluate(()=>window.releaseTestResumeStore());
    await catalog;
    await page.locator('[data-session-id="'+sid+'"]').waitFor();
    assert.equal(readsBeforeChoice,0);
    await openFromList();
    assert(readsBeforeChoice>0, 'The explicit open should read the selected archive');
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    results.push({engine,case:'slow-resume-storage',savedTabPreserved:true,noAutomaticReads:true,explicitReopenEntry:2,writes:0});
    await context.close();
  }
  console.log(JSON.stringify(results));
} finally {
  await browser.close();
}
