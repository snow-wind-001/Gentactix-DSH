import {createRequire} from 'node:module';

// Installed Electron window and actual packaged API. No routes are mocked.
async function check(page, scope) {
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  const {api, mode, out} = scope;
  assert(page.url().startsWith('file://') && /^http:\/\/127\.0\.0\.1:\d+$/.test(api) &&
    await page.evaluate(() => window.gentactix?.backendUrl) === api, 'Use the isolated installed window');
  const sessions = api + '/api/sessions', importer = sessions + '/import', validation = importer + '/preview';
  const health = await (await page.request.get(api + '/api/health')).json();
  assert(health.build?.launch_id && health.runtime?.enabled === false && !health.harness_started, 'Use offline runtime');
  const requests = [], statuses = [], pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.message));
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().startsWith(sessions)) requests.push(request.url());
  });
  await page.getByRole('navigation', {name:'应用菜单'}).getByRole('button', {name:'导入战局',exact:true}).press('Enter');
  const dialog = page.getByRole('dialog', {name:'导入已保存战局',exact:true});
  const main = dialog.getByLabel('战局 JSON 文件', {exact:true});
  const companion = dialog.getByLabel('原会话快照 JSON', {exact:true});
  const compatibility = dialog.getByText('旧版导出兼容', {exact:true});
  const confirm = dialog.getByTestId('import-confirm');
  const preview = dialog.getByTestId('import-preview');
  const error = dialog.getByTestId('import-error');
  const archiveIds = async () => {
    const listing = await page.request.get(sessions);
    assert(listing.ok(), 'Could not read isolated archive directory');
    return (await listing.json()).sessions.map(row => row.session_id);
  };
  const choose = async (input, path, status, expectedCode) => {
    const response = page.waitForResponse(r => r.url() === validation && r.request().method() === 'POST');
    const [chooser] = await Promise.all([page.waitForEvent('filechooser'), input.click()]);
    await chooser.setFiles(path);
    const reply = await response;
    statuses.push(reply.status());
    assert(reply.status() === status, 'Unexpected preview status for ' + path);
    if (expectedCode) assert((await reply.json()).detail.code === expectedCode, 'Wrong format rejection code');
  };
  const blocked = async (text, readable = true) => {
    await error.filter({hasText:text}).waitFor();
    if (readable) assert(!(await error.innerText()).includes('ApiError:'), 'Technical error prefix shown');
    assert(await confirm.isDisabled() && !await preview.count() && !(await archiveIds()).length,
      'Invalid backup offers import or changed the library');
  };

  if (mode === 'baseline') {
    await choose(main, scope.local, 422);
    await blocked('旧版导出还需要原会话快照', false);
    await choose(main, scope.future, 422);
    await blocked('旧版导出还需要原会话快照', false);
    await compatibility.press('Enter');
    await choose(companion, scope.companion, 200);
    await preview.getByRole('heading', {name:'旧版课堂档案甲',exact:true}).waitFor();
    assert(await confirm.isEnabled() && !(await archiveIds()).length, 'Baseline incorrectly blocked unknown format');
    assert(requests.length === 3 && requests.every(url => url === validation), 'Baseline made an unexpected write');
    assert(!pageErrors.length, pageErrors.join(', '));
    await page.screenshot({path:out + '/baseline-unknown-format-confirm-enabled.png'});
    return {statuses, oldCheckpointNotice:true, wrongConfirmEnabled:true, commits:0, pageErrors};
  }

  const localNotice = '这是本机检查点，不能作为备份直接导入';
  const unknownNotice = '当前版本不支持此备份格式';
  const localCode = 'import_local_checkpoint_not_portable', unknownCode = 'import_format_unsupported';
  await choose(main, scope.local, 422, localCode);
  await blocked(localNotice);
  const notice = await error.innerText();
  assert(notice.includes('导出紧凑史料存档') && notice.includes('导出战局'), 'Missing recovery buttons in notice');
  await page.screenshot({path:out + '/local-checkpoint-rejected.png'});
  await compatibility.press('Enter');
  await choose(companion, scope.companion, 422, localCode);
  await blocked(localNotice);
  await choose(main, scope.future, 422, unknownCode);
  await blocked(unknownNotice);
  await choose(companion, scope.companion, 422, unknownCode);
  await blocked(unknownNotice);
  await page.screenshot({path:out + '/unsupported-version-rejected.png'});
  await choose(main, scope.malformed, 422);
  await blocked('历史参数化定义必须是对象');
  await choose(main, scope.wrongPosition, 422);
  await blocked('史料条号或总条数无效');
  await page.screenshot({path:out + '/invalid-reading-position-rejected.png'});
  if (scope.blankCommentary) {
    await choose(main, scope.blankCommentary, 422);
    await blocked('讲解记录与封存史料条目不一致');
    await page.screenshot({path:out + '/blank-commentary-rejected.png'});
  }
  await choose(main, scope.valid, 200);
  await preview.getByTestId('import-replay-details').getByText(/^第 2 条 \/ 共/).waitFor();
  await preview.getByText('1.2.4', {exact:true}).waitFor();
  assert(await confirm.isEnabled() && !(await archiveIds()).length, 'Valid backup is unavailable or already saved');
  const previews = scope.blankCommentary ? 8 : 7;
  assert(requests.length === previews && requests.every(url => url === validation), 'Preview unexpectedly issued a write');
  const [saved] = await Promise.all([
    page.waitForResponse(r => r.url() === importer && r.request().method() === 'POST'),
    confirm.press('Enter'),
  ]);
  assert(saved.ok(), 'Valid archive was not committed');
  await dialog.waitFor({state:'hidden'});
  await page.locator('.workspace-clock').getByText('史料事件 2', {exact:true}).waitFor();
  assert(JSON.stringify(await archiveIds()) === JSON.stringify([scope.sid]), 'Wrong archive committed');
  assert(requests.length === previews + 1 && requests[previews] === importer && !pageErrors.length,
    'Unexpected writes or page errors');
  await page.screenshot({path:out + '/restored-second-entry.png'});
  return {statuses, localAndUnknownBlockedWithCompanion:true, invalidRecordBlocked:true, invalidPositionBlocked:true,
    blankCommentaryBlocked:!!scope.blankCommentary, correctBackupRestored:true,
    noWritesBeforeConfirmation:true, id:scope.sid, entry:2, commits:1, pageErrors};
}

const [modulePath, raw] = process.argv.slice(2);
const scope = JSON.parse(raw);
if (![scope.api,scope.debug].every(value=>/^http:\/\/127\.0\.0\.1:\d+$/.test(value)))
  throw new Error('Use isolated loopback endpoints');
const browser = await createRequire(import.meta.url)(modulePath).chromium.connectOverCDP(scope.debug);
const page = browser.contexts().flatMap(context=>context.pages()).find(item=>item.url().startsWith('file://'));
try {
  if (!page) throw new Error('No installed renderer window');
  page.setDefaultTimeout(9000);
  console.log(JSON.stringify(await check(page,scope)));
} catch (error) {
  await page?.screenshot({path:scope.out+'/failure.png',timeout:2500}).catch(()=>{});
  throw error;
} finally {
  await browser.close();
}
