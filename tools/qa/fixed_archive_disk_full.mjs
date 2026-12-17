import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile, readdir, statfs, unlink} from 'node:fs/promises';
import {dirname} from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, sid, path, filler, baseline, engine} = JSON.parse(raw);
const origins = new Set([front, api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const page = await browser.newPage({viewport:{width:390, height:844}});
await page.route(url => !origins.has(url.origin), route => route.abort());
const checkpoint = () => readFile(path);
const address = api + '/api/sessions/' + sid;
const advance = address + '/next';
const posts = [];
const errors = [];
const entry = n => page.locator('.workspace-clock').getByText('史料事件 ' + n, {exact:true});
const next = page.getByRole('button', {name:'推进下一史料事件', exact:true});
const snapshot = async () => {
  const result = await page.request.get(address);
  assert(result.ok());
  return result.json();
};
page.on('pageerror', error => errors.push(error.message));
page.on('request', request => {
  if (request.url().startsWith(api + '/api/') && !['GET','OPTIONS'].includes(request.method())) posts.push(request.url());
});
function submit() {
  return Promise.all([page.waitForResponse(r => r.url() === advance && r.request().method() === 'POST'), next.press('Enter')]);
}

try {
  await page.goto(front + '/?backend=' + api);
  await page.getByRole('tab', {name:/已保存战局/}).click();
  await page.locator('[data-session-id="' + sid + '"]').locator('.open-battle').click();
  await entry(1).waitFor();
  const before = await checkpoint();
  const identity = (await snapshot()).archive_identity;
  assert.equal((await statfs(dirname(path))).bavail, 0);
  await page.waitForFunction(() => document.querySelector('.advance-button')?.disabled === false);
  const [failure] = await submit();
  const detail = (await failure.json()).detail;
  const message = typeof detail === 'string' ? detail : detail.message;
  if (baseline) {
    assert.equal(failure.status(), 502);
    assert.match(message, /Errno 28.*No space left on device/);
  } else {
    assert.equal(failure.status(), 507);
    assert.equal(detail.code, 'archive_storage_full');
    assert.match(message, /空间或配额不足.*释放空间后重试/);
    assert.doesNotMatch(message, /Errno|\.fixed\.tmp/);
  }
  await page.getByRole('alert').filter({hasText: message}).first().waitFor();
  await page.waitForFunction(() => document.querySelector('.advance-button')?.disabled === false);
  if (!baseline) {
    await page.getByText(message, {exact:true}).first().waitFor();
    await page.waitForFunction(() => document.activeElement?.classList.contains('advance-button'));
  }
  assert(await entry(1).isVisible());
  assert.equal((await snapshot()).turn_count, 0);
  assert((await checkpoint()).equals(before));
  assert(!(await readdir(dirname(path))).some(file => file.endsWith('.tmp')));
  assert.deepEqual(posts, [advance]);
  assert.equal(await page.getByTestId('archive-receipt-check').count(), 0);
  await unlink(filler);
  assert((await statfs(dirname(path))).bavail > 0);
  await entry(1).waitFor();
  assert.deepEqual(posts, [advance]);
  assert.equal((await snapshot()).turn_count, 0);
  const [retried] = baseline ? await submit() : await Promise.all([
    page.waitForResponse(r => r.url() === advance && r.request().method() === 'POST'),
    page.keyboard.press('Enter'),
  ]);
  assert.equal(retried.status(), 200);
  await entry(2).waitFor();
  assert.equal((await snapshot()).turn_count, 1);
  assert.deepEqual((await snapshot()).archive_identity, identity);
  assert(!(await checkpoint()).equals(before));
  assert.deepEqual(posts, [advance, advance]);
  assert.deepEqual(errors, []);
  process.stdout.write(JSON.stringify({engine, baseline, originalErrorStatus:failure.status(), keyboardRetry:!baseline,
    rawFilesystemDetailsExposed:baseline, originalCheckpointPreserved:true, stagingRemoved:true,
    noAutomaticRetry:true, retryEntry:2, posts:posts.length, pageErrors:errors}));
} finally {
  await browser.close();
}
