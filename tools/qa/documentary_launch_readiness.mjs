import assert from 'node:assert/strict';
import {readFile, rename} from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';

const [module, raw] = process.argv.slice(2);
const {engine, front, reader, writer, shared, pid} = JSON.parse(raw);
const origins = [front,reader,writer];
assert(origins.every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)) && reader!==writer);
assert(path.isAbsolute(shared) && path.basename(shared)==='shared');
const providerConfig = '/api/llm/config';
const healthPath = '/api/health';
const fixedPath = '/api/sessions/fixed-launch';
const browser = await createRequire(import.meta.url)(module)[engine].launch();

try {
  const context = await browser.newContext({viewport:{width:390,height:844}});
  context.setDefaultTimeout(12000);
  await context.route(url => !origins.includes(url.origin), route => route.abort());
  const page = await context.newPage();
  const writes=[], configReads=[], pageErrors=[], observed=[];
  page.on('request', request => {
    if (!request.url().startsWith(reader+'/api/')) return;
    const route = new URL(request.url()).pathname;
    if (request.method()==='GET' && route===providerConfig) configReads.push(route);
    if (!['GET','OPTIONS'].includes(request.method())) writes.push(route);
  });
  page.on('pageerror', error=>pageErrors.push(error.message));
  await page.goto(front+'/?backend='+encodeURIComponent(reader));
  const label = page.getByTestId('launch-runtime-status');
  const refresh = page.getByRole('button',{name:'重新检查运行状态',exact:true});
  await label.filter({hasText:'模型配置不可用'}).waitFor();
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().press('Enter');
  await page.getByRole('button',{name:'阅读固定史料',exact:true}).press('Enter');
  const version = page.getByLabel('回溯史料版本',{exact:true});
  await version.locator('option[value="1.4.0"]').waitFor({state:'attached'});
  await version.selectOption('1.4.0');
  const mode = page.getByLabel('执行方式',{exact:true});
  const start = page.getByTestId('launch-start');
  await mode.selectOption('narrative');
  const alert = page.getByTestId('launch-error');
  await alert.filter({hasText:'加密配置无法读取'}).waitFor();
  assert(await start.isDisabled());
  const initialConfigReads = configReads.length;

  const old = await (await page.request.get(writer+providerConfig)).json();
  const reply = await page.request.put(writer+providerConfig,{data:{base_url:old.base_url, model:'offline-repaired-fixture',
    api_key:'readiness-only-placeholder', max_tokens:old.max_tokens, context_window:old.context_window, timeout_seconds:63,
    expected_configuration_revision:old.configuration_revision}});
  assert.equal(reply.status(),200);
  const vault = path.join(shared,'llm_config');
  const saved = await readFile(vault);
  const key = path.join(shared,'vault_key_file'), parked = path.join(shared,'parked-fixture-key');
  let parkedKey = false;
  const park = async value => {
    await rename(value ? key : parked, value ? parked : key);
    parkedKey = value;
  };
  const check = async (expected, cause) => {
    const [response] = await Promise.all([
      page.waitForResponse(r=>r.url()===reader+healthPath && r.request().method()==='GET'), refresh.press('Enter'),
    ]);
    assert(response.ok());
    const health = await response.json();
    assert.equal(health.build.pid,pid);
    assert.equal(health.harness_started,false);
    assert.equal(health.model_config.ready,expected,cause);
    assert(!('api_key' in health.model_config));
    await page.waitForFunction(expected=>document.querySelector('[data-testid="launch-start"]')?.disabled===!expected,expected);
    assert.equal(await mode.inputValue(),'narrative');
    if (expected) await alert.waitFor({state:'hidden'});
    else await alert.filter({hasText:'本机密钥缺失'}).waitFor();
    observed.push(expected);
  };
  let opened;
  try {
    await check(true,'A repair by the other backend did not unblock launch');
    await park(true);
    await check(false,'A missing key was not detected');
    await park(false);
    await check(true,'Returning the key did not unblock launch');
    await park(true);
    await check(false,'The error did not return when the key was unavailable');
    await mode.selectOption('source');
    const [result] = await Promise.all([
      page.waitForResponse(r=>r.url()===reader+fixedPath && r.request().method()==='POST'), start.press('Enter'),
    ]);
    assert(result.ok());
    opened=await result.json();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
  } finally { if (parkedKey) await park(false); }
  assert.deepEqual(writes,[fixedPath]);
  assert.equal(configReads.length,initialConfigReads,'The runtime-status retry fetched the settings again');
  assert.deepEqual(pageErrors,[]);
  assert.deepEqual(await readFile(vault),saved);
  console.log(JSON.stringify({pid, archiveId:opened.session_id, repairStatusSequence:observed,
    actualArchiveEntry:1, noSettingsReadAfterRepair:true, onlyFixedOpenSubmitted:true, modelStarted:false,
    ciphertextUnchanged:true, pageErrors}));
} finally { await browser.close(); }
