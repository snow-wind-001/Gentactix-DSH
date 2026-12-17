import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, debug, engine, baseline, screenshot} = JSON.parse(raw);
assert((debug ? [api, debug] : [front, api]).every(value => /^http:\/\/127\.0\.0\.1:\d+$/.test(value)));
assert(!debug || engine === 'chromium');
const browserType = createRequire(import.meta.url)(modulePath)[engine];
const browser = debug ? await browserType.connectOverCDP(debug) : await browserType.launch();
try {
  const page = debug
    ? browser.contexts()[0]?.pages().find(candidate => candidate.url().startsWith('file://'))
    : await (await browser.newContext({viewport: {width: 390, height: 844}})).newPage();
  assert(page, 'No renderer from the tested executable');
  if (debug) assert.equal(await page.evaluate(() => window.gentactix?.backendUrl), api);
  else await page.route(url => ![front, api].includes(url.origin), route => route.abort());
  const configUrl = api + '/api/llm/config';
  const first = 'http://127.0.0.1:18998/v1', second = 'http://127.0.0.1:18999/v1';
  const secret = 'synthetic-draft-for-test-only';
  const errors = [], submissions = [];
  let modelPosts = 0;
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url() === configUrl && request.method() === 'PUT') {
      const body = request.postDataJSON();
      submissions.push({keyAttached: Boolean(body.api_key), clear: body.clear_api_key});
    }
    if (request.url() === api + '/api/llm/test' && request.method() === 'POST') modelPosts++;
  });
  const seeded = await page.request.put(configUrl, {data: {base_url: first, model: 'isolated-draft-test'}});
  assert(seeded.ok());
  const open = page.getByRole('navigation', {name: '应用菜单'}).getByRole('button', {name: '模型配置'});
  const dialog = page.getByRole('dialog', {name: 'DSH · LLM配置'});
  const endpoint = dialog.getByLabel('API Base URL', {exact: true});
  const key = dialog.locator('#llm-key');
  const clear = dialog.getByRole('checkbox', {name: /清除已有密钥/});
  const save = dialog.getByRole('button', {name: '保存配置', exact: true});
  const status = dialog.getByRole('status');
  async function saveConfig() {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url() === configUrl && r.request().method() === 'PUT'),
      debug ? save.press('Enter') : save.click(),
    ]);
    assert(response.ok());
    const publicConfig = await response.json();
    assert(!('api_key' in publicConfig));
    await status.getByText(/配置已加密保存/).waitFor();
    return publicConfig;
  }
  if (!debug) await page.goto(front + '/?backend=' + encodeURIComponent(api));
  if (debug) await open.press('Enter');
  else await open.click();
  await endpoint.waitFor();
  const nativeLayout = debug && !baseline ? await dialog.evaluate(root => {
    const field = root.querySelector('#llm-url').getBoundingClientRect();
    const label = root.querySelector('label[for="llm-url"]').getBoundingClientRect();
    const panel = root.querySelector('.llm-settings');
    return {width: innerWidth, formWidth: Math.round(root.querySelector('form').getBoundingClientRect().width),
      aligned: innerWidth >= 761 ? label.right <= field.left && label.top < field.bottom && label.bottom > field.top
        : label.bottom <= field.top + 1 && Math.abs(label.left - field.left) < 4,
      horizontalOverflow: panel.scrollWidth > panel.clientWidth + 1,
      outerScroll: {x: root.scrollWidth - root.clientWidth, y: root.scrollHeight - root.clientHeight,
        overflow: getComputedStyle(root).overflow}, bodyScrollY: panel.scrollHeight - panel.clientHeight};
  }) : null;
  if (nativeLayout) assert(nativeLayout.aligned && !nativeLayout.horizontalOverflow && nativeLayout.formWidth >= 300);
  await key.fill(secret);
  await endpoint.fill(second);
  const oldDraftFollowedAddress = Boolean(await key.inputValue());
  if (!baseline) {
    assert.equal(oldDraftFollowedAddress, false);
    const hint = status.getByText(/API 地址已变更.*请重新填写/);
    await hint.waitFor();
    await hint.scrollIntoViewIfNeeded();
    await page.screenshot({path: screenshot});
  }
  const changed = await saveConfig();
  assert.equal(changed.base_url, second);
  assert.equal(submissions[0].keyAttached, baseline);
  assert.equal(changed.api_key_configured, baseline);
  if (baseline) {
    assert.equal(oldDraftFollowedAddress, true);
  } else {
    await key.fill(secret);
    await endpoint.fill(second + '/');
    assert.equal(Boolean(await key.inputValue()), true, 'A cosmetic suffix cleared a valid draft');
    const keyed = await saveConfig();
    assert.equal(keyed.base_url, second);
    assert.equal(keyed.api_key_configured, true);
    assert.equal(submissions[1].keyAttached, true);
    assert.equal(await key.inputValue(), '');

    await dialog.getByRole('button', {name: '关闭模型配置'}).click();
    await open.click();
    await key.waitFor();
    assert.equal(await key.inputValue(), '');
    await clear.check();
    await endpoint.fill(first);
    assert.equal(await clear.isChecked(), false);
    await dialog.getByRole('button', {name: '撤销未保存更改'}).click();
    await key.fill(secret);
    await endpoint.fill(first);
    await endpoint.fill(second);
    assert.equal(await key.inputValue(), '', 'Switching back restored the discarded draft');
  }
  const health = await (await page.request.get(api + '/api/health')).json();
  assert.equal(health.runtime.enabled, false);
  assert.equal(health.harness_started, false);
  assert.equal(health.session_count, 0);
  assert.equal(modelPosts, 0);
  assert.deepEqual(errors, []);
  if (debug && !baseline) {
    const complete = dialog.getByRole('button', {name: '完成', exact: true});
    const footerWithinDialog = await complete.evaluate(button => {
      const footer = button.getBoundingClientRect();
      const dialogBox = button.closest('dialog').getBoundingClientRect();
      return footer.bottom <= dialogBox.bottom && footer.top >= dialogBox.top;
    });
    await complete.press('Enter');
    await dialog.waitFor({state: 'hidden'});
    const launcherFocusRestored = await open.evaluate(button => document.activeElement === button);
    Object.assign(nativeLayout, {footerWithinDialog, launcherFocusRestored});
  }
  console.log(JSON.stringify({engine, baseline, oldDraftFollowedAddress,
    changedAddressSavedWithOldDraft: changed.api_key_configured, localSaveCount: submissions.length,
    fileRenderer: Boolean(debug), ...(nativeLayout ? {nativeLayout} : {}), providerRequests: modelPosts, pageErrors: errors}));
} finally {
  if (!debug) await browser.close();
}
if (debug) process.exit(0);
