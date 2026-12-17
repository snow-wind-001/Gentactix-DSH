import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, a, b, engine, baseline} = JSON.parse(raw);
const origins = new Set([front, api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const playwright = createRequire(import.meta.url)(modulePath);
const browser = await playwright[engine].launch();
const url = front + '/?backend=' + api;
const archive = sid => api + '/api/sessions/' + sid;

try {
  const context = await browser.newContext({viewport:{width:1200,height:850}});
  await context.route(url => !origins.has(url.origin), route => route.abort());
  const page = await context.newPage();
  const faults = [], writes = [];
  page.on('pageerror', error => faults.push(error.message));
  page.on('console', entry => {
    if (entry.type() === 'error' && /TypeError|battle_choice|adjudication/.test(entry.text())) faults.push(entry.text());
  });
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method()))
      writes.push(request.method());
  });
  const pointer = () => page.evaluate(() => localStorage.getItem('gentactix-session'));
  const workspace = page.getByTestId('map-workbench');
  const entry = n => page.locator('.workspace-clock').getByText(`史料事件 ${n}`,{exact:true});
  const resume = page.getByRole('button',{name:'返回当前战局',exact:true});
  const library = page.getByRole('tab',{name:/已保存战局/});
  const row = sid => page.locator('[data-session-id="'+sid+'"]').locator('.open-battle');
  const feedback = page.getByTestId('manual-open-feedback');
  const returnToList = async () => {
    await page.getByTestId('top-controls').click();
    await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
    await library.click();
  };
  const inject = async (sid, field, value) => {
    const good = await page.request.get(archive(sid));
    assert(good.ok());
    const json = await good.json();
    assert(json.war_state && json[field] != null);
    json[field] = value;
    await page.route(archive(sid), route => route.fulfill({status:200,json,
      headers:{'Access-Control-Allow-Origin':front}}),{times:1});
  };
  const response = sid => page.waitForResponse(r => r.url() === archive(sid) && r.status() === 200);

  await page.goto(url);
  await library.click();
  await row(a).click();
  await workspace.waitFor();
  await entry(3).waitFor();
  assert.equal(await pointer(),a);
  await returnToList();
  await inject(b,'adjudication',null);
  await Promise.all([response(b),row(b).click()]);
  if (baseline) {
    await row(b).waitFor();
    await page.waitForFunction(() => !document.querySelector('[data-testid=manual-open-cancel]') &&
      !document.querySelector('.saved-battle .open-battle:disabled'));
    for (let i = 0; !faults.length && i < 20; i++) await new Promise(resolve => setTimeout(resolve,50));
    assert(!await feedback.isVisible() && !await workspace.isVisible() && await pointer() === a,
      'The incomplete read did not reproduce the silent open failure');
  } else {
    await feedback.filter({hasText:'暂时无法读取'}).waitFor();
    await page.waitForFunction(() => document.activeElement === document.querySelector('[data-testid=manual-open-feedback]'));
    assert.equal(await pointer(),a);
    assert(await row(a).isEnabled() && await row(b).isEnabled());
    await resume.click();
    await entry(3).waitFor();
    await returnToList();
  }

  await inject(a,'rag',null);
  await Promise.all([response(a),page.reload({waitUntil:'domcontentloaded'})]);
  const retry = page.getByRole('button',{name:'重新连接',exact:true});
  await retry.waitFor();
  assert.equal(await pointer(),a);
  assert(!await workspace.isVisible());
  if (baseline) {
    assert(await resume.isVisible(),'The incomplete cold read did not leak a return action');
    process.stdout.write(JSON.stringify({engine,manualConsoleOrPageErrors:faults.length,manualVisibleError:false,
      incompleteColdOpenOfferedResume:true,checkpointWrites:writes.length}));
  } else {
    assert.equal(await resume.count(),0,'The incomplete cold read exposed a workspace action');
    await retry.click();
    await workspace.waitFor();
    await entry(3).waitFor();
    assert.equal(await pointer(),a);
    for (const field of ['war_state','chat_messages']) {
      await returnToList();
      await inject(b,field,null);
      await Promise.all([response(b),row(b).click()]);
      await feedback.filter({hasText:'暂时无法读取'}).waitFor();
      assert.equal(await pointer(),a);
      await resume.click();
      await entry(3).waitFor();
    }
    await returnToList();
    await row(b).click();
    await workspace.waitFor();
    await entry(2).waitFor();
    assert.equal(await pointer(),b);
    assert.deepEqual({writes,faults},{writes:[],faults:[]});
    process.stdout.write(JSON.stringify({engine,manualOpenRecoverable:true,feedbackFocused:true,previousReaderPreserved:true,
      incompleteColdOpenOffersNoResume:true,coldRetryRestoredSelection:true,manualRetrySwitchedSelection:true,
      badResponses:['adjudication','rag','war_state','chat_messages'],checkpointWrites:writes.length,pageErrors:faults.length}));
  }
} finally {
  await browser.close();
}
