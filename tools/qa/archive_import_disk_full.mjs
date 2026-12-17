import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readdir, readFile, statfs, unlink} from 'node:fs/promises';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front,api,sid,other,file,root,filler,baseline,engine,version,reader,crossedReceipt} = JSON.parse(raw);
const origins = new Set([front,api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const page = await browser.newPage({viewport:{width:390,height:844}});
await page.route(url => !origins.has(url.origin),route => route.abort());
const post = api+'/api/sessions/import';
const sends = [], reads = [], errors = [];
const current = path.join(root,other+'.json');
const resident = await readFile(current);
page.on('pageerror',error => errors.push(error.message));
page.on('request',request => {
  if (request.method() === 'POST' && request.url() === post) sends.push(request.postDataJSON().import_request_id);
  if (request.method() === 'GET' && request.url().startsWith(post+'/receipts/')) reads.push(request.url());
});

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  const openImport = () => page.getByRole('button',{name:'导入战局',exact:true}).press('Enter');
  await openImport();
  const modal = page.getByRole('dialog',{name:'导入已保存战局'});
  const input = modal.getByLabel('战局 JSON 文件',{exact:true});
  const preview = modal.getByRole('region',{name:'导入预览'});
  const alert = modal.getByTestId('import-error');
  const confirm = modal.getByTestId('import-confirm');
  const check = modal.getByTestId('import-check-receipt');
  const respond = () => page.waitForResponse(r => r.url() === post && r.request().method() === 'POST');
  const put = async action => (await Promise.all([respond(),action()]))[0];
  const noFile = async () => {
    const contents = await readdir(root);
    assert(!contents.includes(sid+'.json') && !contents.some(name=>name.endsWith('.tmp')));
    assert((await readFile(current)).equals(resident));
  };
  await input.setInputFiles(file);
  await preview.getByText(/第 2 条 \/ 共/).waitFor();
  await preview.getByText(version,{exact:true}).waitFor();
  if (crossedReceipt) {
    const published = path.join(root,sid+'.json');
    await noFile();
    await page.route(post,async route => {
      const response = await route.fetch();
      assert(response.ok(),'The isolated backend did not publish the test import');
      await route.fulfill({status:507,headers:{'access-control-allow-origin':front},
        json:{detail:{code:'import_storage_full',session_id:other,message:'另一档案的隔离存储错误'}}});
    },{times:1});
    assert.equal((await put(() => confirm.press('Enter'))).status(),507);
    await alert.filter({hasText:'未收到本次导入的确认'}).waitFor();
    await check.waitFor();
    assert(await confirm.isDisabled());
    const afterPublish = await readFile(published);
    assert.deepEqual(reads,[]);
    assert.equal(sends.length,1);
    await check.press('Enter');
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    assert.equal(reads.length,1);
    assert.equal(sends.length,1);
    assert((await readFile(published)).equals(afterPublish));
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,reader,mismatchedStorageReplyRejected:true,
      openedEntry:2,commitRequests:sends.length,checkRequests:reads.length,bytesUnchanged:true,pageErrors:errors}));
  } else {
    assert.equal((await statfs(root)).bavail,0);
    await noFile(); // Real preview must not create a target checkpoint.
    const failed = await put(() => confirm.press('Enter'));
    const {detail} = await failed.json();
    if (baseline) {
      assert.equal(failed.status(),500);
      assert.match(detail,/导入未完成.*存储空间/);
      await check.waitFor();
      assert(await confirm.isDisabled());
      assert.doesNotMatch(await alert.innerText(),/存储空间|配额|释放空间/);
    } else {
      assert.equal(failed.status(),507);
      assert.equal(detail.code,'import_storage_full');
      assert.equal(detail.session_id,sid);
      await alert.filter({hasText:/空间或配额不足.*未导入.*释放空间/}).waitFor();
      assert.equal(await check.count(),0);
      assert(await confirm.isEnabled());
      await page.waitForFunction(() => document.activeElement?.getAttribute('data-testid') === 'import-confirm');
    }
    await noFile();
    await preview.getByText(/第 2 条 \/ 共/).waitFor();
    assert.equal(sends.length,1);
    assert.equal(reads.length,0);
    await unlink(filler);
    assert((await statfs(root)).bavail > 0);
    await noFile();
    assert.equal(sends.length,1);
    if (baseline) {
      await check.press('Enter');
      await modal.getByRole('button',{name:'用原请求重试导入',exact:true}).waitFor();
    } else if (reader === 'dsh') {
      // A settled failure must not return as an old unknown receipt on reload.
      await page.reload();
      await openImport();
      await input.waitFor();
      await input.setInputFiles(file);
      await preview.getByText(/第 2 条 \/ 共/).waitFor();
      assert.equal(await check.count(),0);
    }
    const retried = await put(() => baseline || reader === 'dsh'
      ? confirm.press('Enter') : page.keyboard.press('Enter'));
    assert.equal(retried.status(),200);
    assert.equal((await retried.json()).session_id,sid);
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    assert.equal(sends.length,2);
    assert.equal(reads.length,baseline?1:0);
    if (!baseline) assert.notEqual(sends[0],sends[1],'A confirmed uncommitted attempt was preserved as uncertain');
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,baseline,reader,failureStatus:failed.status(),previewPreserved:true,
      confirmedBeforeRetry:!baseline,checkRequests:reads.length,commitRequests:sends.length,
      noFileOnFailure:true,noAutomaticRetry:true,confirmedFailureDidNotResurface:!baseline && reader==='dsh',
      retryEntry:2,pageErrors:errors}));
  }
} finally {
  await browser.close();
}
