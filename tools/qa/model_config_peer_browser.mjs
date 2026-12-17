// Real local model-settings dialogs against separate backends sharing one test vault.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [module, raw] = process.argv.slice(2);
const {front, first, second} = JSON.parse(raw);
const origins = [front, first, second];
assert(origins.every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert.notEqual(first, second);
const browser = await createRequire(import.meta.url)(module).chromium.launch();
const errors = [], tests = [], statuses = [];
const config = '/api/llm/config';

async function open(api) {
  const context = await browser.newContext({viewport:{width:390,height:844}});
  context.setDefaultTimeout(12000);
  await context.route(url => !origins.includes(url.origin), route => route.abort());
  const page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', r => { if (r.url() === api + '/api/llm/test') tests.push(r.method()); });
  await page.goto(front + '/?backend=' + encodeURIComponent(api));
  await page.getByRole('button',{name:'模型配置',exact:true}).press('Enter');
  const dialog = page.getByRole('dialog',{name:'DSH · LLM配置'});
  const model = dialog.getByLabel('模型ID',{exact:true});
  await model.waitFor();
  await dialog.getByText('当前生效：fixture-new',{exact:false}).waitFor();
  const apply = dialog.getByRole('button',{name:'保存配置',exact:true});
  return {page, dialog, model, timeout:dialog.getByLabel('超时（秒）',{exact:true}), apply,
    async save(expected) {
      const [reply] = await Promise.all([
        page.waitForResponse(r => r.url() === api + config && r.request().method() === 'PUT'), apply.press('Enter'),
      ]);
      statuses.push(reply.status());
      assert.equal(reply.status(),expected);
      if (expected === 200) await dialog.getByRole('status').filter({hasText:'配置已加密保存'}).waitFor();
    }};
}

try {
  const a = await open(first), b = await open(second);
  const reload = b.dialog.getByRole('button',{name:'读取最新配置并核对草稿',exact:true});
  await b.timeout.fill('97');
  await a.model.fill('fixture-browser-model');
  await a.save(200);
  await b.save(409);
  await b.dialog.getByRole('alert').filter({hasText:'请读取最新配置并核对草稿'}).waitFor();
  assert(await b.apply.isDisabled());
  assert.equal(await b.timeout.inputValue(),'97');
  await b.page.waitForFunction(()=>document.activeElement?.textContent.trim()==='读取最新配置并核对草稿');
  assert(await reload.evaluate(button=>button===document.activeElement));
  await b.page.keyboard.press('Enter');
  await b.dialog.getByRole('status').filter({hasText:'已保留本窗口的修改'}).waitFor();
  await b.page.waitForFunction(()=>document.activeElement?.textContent.trim()==='保存配置');
  assert.equal(await b.model.inputValue(),'fixture-browser-model');
  assert.equal(await b.timeout.inputValue(),'97');
  assert.equal(await b.dialog.locator('#llm-key').inputValue(),'');
  await b.save(200);
  assert.deepEqual(tests, []);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({statuses,draftPreserved:true,peerModelAdopted:true,noKeyDisplayed:true,providerRequests:0}));
} finally {
  await browser.close();
}
