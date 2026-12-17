import assert from 'node:assert/strict';
import path from 'node:path';
import {createRequire} from 'node:module';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, engine, baseline, folder} = JSON.parse(raw);
assert([front, api].every(value => /^http:\/\/127\.0\.0\.1:\d+$/.test(value)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
try {
  const context = await browser.newContext({viewport: {width: 390, height: 844}});
  await context.route(url => ![front, api].includes(url.origin), route => route.abort());
  const page = await context.newPage();
  const configUrl = api + '/api/llm/config';
  const initial = await page.request.put(configUrl, {data: {base_url: 'http://127.0.0.1:18998/v1',
    model: 'isolated-layout-test', timeout_seconds: 45}});
  assert(initial.ok());
  const errors = [], writes = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().startsWith(api + '/api/') && !['GET', 'OPTIONS'].includes(request.method())) {
      writes.push([request.method(), new URL(request.url()).pathname]);
    }
  });
  await page.goto(front + '/?backend=' + encodeURIComponent(api));
  await page.getByRole('navigation', {name: '应用菜单'}).getByRole('button', {name: '模型配置'}).press('Enter');
  const dialog = page.getByRole('dialog', {name: 'DSH · LLM配置'});
  const endpoint = dialog.getByLabel('API Base URL', {exact: true});
  await endpoint.waitFor();
  const measurements = [];
  for (const width of [320, 390, 1440]) {
    await page.setViewportSize({width, height: width === 1440 ? 900 : 773});
    await endpoint.focus();
    // Measure the visible text fragments so a label split across rows does not pass.
    const shape = await dialog.evaluate(root => {
      const measure = id => {
        const field = root.querySelector('#' + id);
        const label = root.querySelector('label[for="' + id + '"]');
        const range = document.createRange();
        range.selectNodeContents(label);
        const t = range.getBoundingClientRect(), f = field.getBoundingClientRect();
        return {above: t.bottom <= f.top + 1, leftAligned: Math.abs(t.left - f.left) < 4,
          sameRow: t.right <= f.left && t.top < f.bottom && t.bottom > f.top,
          textLines: range.getClientRects().length};
      };
      const panel = root.querySelector('.llm-settings');
      const form = panel.querySelector('form');
      return {preset: measure('llm-preset'), endpoint: measure('llm-url'), model: measure('llm-model'),
        effort: measure('llm-effort'), horizontalOverflow: panel.scrollWidth - panel.clientWidth > 1,
        formWidth: Math.round(form.getBoundingClientRect().width)};
    });
    const pairs = [shape.preset, shape.endpoint, shape.model, shape.effort];
    const arranged = width < 600 ? pairs.every(p => p.above && p.leftAligned) : pairs.every(p => p.sameRow);
    measurements.push({width, arranged, ...shape});
    if (width !== 320) await page.screenshot({path: path.join(folder, `settings-${width}.png`)});
    if (!baseline) {
      assert(arranged, `Label/field pairs are not arranged consistently at ${width}px`);
      assert.equal(shape.horizontalOverflow, false);
      assert.equal(shape.endpoint.textLines, 1);
    }
  }
  if (baseline) {
    assert(measurements.some(row => !row.arranged), 'The baseline did not reproduce the layout error');
  } else {
    await page.setViewportSize({width: 320, height: 420});
    const preset = dialog.getByLabel('接口预设', {exact: true});
    await preset.focus();
    await page.keyboard.press('Tab');
    assert.equal(await endpoint.evaluate(field => document.activeElement === field), true);
    const disclosure = dialog.getByText('角色预算与运行控制', {exact: true});
    await disclosure.press('Enter');
    const steps = dialog.getByLabel('每次运行步骤上限', {exact: true});
    await steps.waitFor();
    await page.keyboard.press('Tab');
    assert.equal(await steps.evaluate(field => document.activeElement === field), true);
    const advanced = await dialog.evaluate(root => {
      const stepsField = root.querySelector('#llm-steps').getBoundingClientRect();
      const stepsLabel = root.querySelector('label[for="llm-steps"]').getBoundingClientRect();
      const panel = root.querySelector('.llm-settings');
      return {above: stepsLabel.bottom <= stepsField.top + 1, fits: panel.scrollWidth <= panel.clientWidth + 1};
    });
    assert.deepEqual(advanced, {above: true, fits: true});
    await disclosure.press('Enter');
    await steps.waitFor({state: 'hidden'});
    const timeout = dialog.getByLabel('超时（秒）', {exact: true});
    await timeout.fill('75');
    const save = dialog.getByRole('button', {name: '保存配置', exact: true});
    const [reply] = await Promise.all([
      page.waitForResponse(r => r.url() === configUrl && r.request().method() === 'PUT'), save.press('Enter'),
    ]);
    assert(reply.ok() && (await reply.json()).timeout_seconds === 75);
    await dialog.getByRole('status').getByText(/配置已加密保存/).waitFor();
    assert.deepEqual(writes, [['PUT', '/api/llm/config']]);
    const shortWindow = await dialog.evaluate(root => {
      const panel = root.querySelector('.llm-settings');
      const body = panel.getBoundingClientRect(), footer = root.querySelector('footer').getBoundingClientRect();
      return {outerX: root.scrollWidth - root.clientWidth, outerY: root.scrollHeight - root.clientHeight,
        innerScrollY: panel.scrollHeight - panel.clientHeight, bodyHasScrolled: panel.scrollTop > 0,
        footerFits: footer.top >= body.bottom - 1 && footer.bottom <= innerHeight};
    });
    assert(shortWindow.outerX <= 1 && shortWindow.outerY <= 1 && shortWindow.innerScrollY > 0 &&
      shortWindow.bodyHasScrolled && shortWindow.footerFits, JSON.stringify(shortWindow));
    await page.screenshot({path: path.join(folder, 'settings-short-window.png')});
    measurements.push({width: 320, height: 420, shortWindow});
    const done = dialog.getByRole('button', {name: '完成', exact: true});
    await done.press('Enter');
    await dialog.waitFor({state:'hidden'});
    const launcher = page.getByRole('navigation', {name: '应用菜单'}).getByRole('button', {name: '模型配置'});
    assert.equal(await launcher.evaluate(button => document.activeElement === button), true);
  }
  assert.deepEqual(errors, []);
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(!health.harness_started && health.session_count === 0);
  console.log(JSON.stringify({engine, baseline, measurements, writes: writes.length, pageErrors: errors}));
} finally {
  await browser.close();
}
