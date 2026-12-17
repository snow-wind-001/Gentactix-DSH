import assert from 'node:assert/strict';
import {promises as fs} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';

const [module, raw] = process.argv.slice(2);
const {api, frontend, engine, target, companion, storage, baseline} = JSON.parse(raw);
assert([api,frontend].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert([target,companion].every(id=>/^[a-f0-9]{12}$/.test(id)) && target!==companion);
const browser = await createRequire(import.meta.url)(module)[engine].launch();
const context = await browser.newContext({viewport:{width:390,height:844}});
await context.route(url=>![api,frontend].includes(url.origin),route=>route.abort());
const page=await context.newPage();
page.setDefaultTimeout(10000);
const work=path.join(storage,target+'.json');
const original=await fs.readFile(work);
const permissions=(await fs.stat(storage)).mode & 0o777;
const address=api+'/api/sessions/'+target;
const matches=url=>url.origin===api && url.pathname===new URL(address).pathname;
const errors=[], deletions=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',req=>{if (matches(new URL(req.url())) && req.method()==='DELETE') deletions.push(req.url());});
const library=page.getByRole('tab',{name:/已保存战局/});
const dialog=page.getByRole('dialog',{name:'删除已保存战局'});
const control=(name,scope=dialog)=>scope.getByRole('button',{name,exact:true});
const row=id=>page.locator(`.saved-battle[data-session-id="${id}"]`);
const confirm=control('确认删除').and(page.locator('button:enabled'));
const alert=dialog.getByRole('alert');
const openList=async()=>{
  await library.press('Enter');
  if (await library.getAttribute('aria-selected')!=='true') await library.click();
  await row(companion).waitFor();
};
const submit=async()=> (await Promise.all([
  page.waitForResponse(r=>matches(new URL(r.url())) && r.request().method()==='DELETE'), confirm.press('Enter'),
]))[0];
const requestId=url=>new URL(url).searchParams.get('delete_request_id');

try {
  await page.goto(frontend+'/?backend='+encodeURIComponent(api));
  await openList();
  await control('删除战局 '+target,row(target)).press('Enter');
  await fs.chmod(storage,0o500);
  let rejection;
  try {
    const denied=await submit();
    assert.equal(denied.status(),500);
    rejection=await denied.json();
    assert.equal(rejection.detail.code,'saved_session_delete_failed');
    await alert.filter({hasText:'战局已保留'}).waitFor();
    if (!baseline) {
      assert.equal(rejection.detail.session_id,target);
      assert.equal(rejection.detail.delete_request_id,requestId(denied.url()));
    }
    assert.deepEqual(await fs.readFile(work),original);
  } finally { await fs.chmod(storage,permissions); }

  if (!baseline) {
    // Older servers may omit the identity even when the real delete failed.
    // Resolve that case with a read, without emitting a second delete.
    const legacyRelay = async route => {
      if (route.request().method()!=='DELETE') return route.continue();
      const actual=await route.fetch();
      assert.equal(actual.status(),500);
      const {detail:{code,message}}=await actual.json();
      await route.fulfill({response:actual,json:{detail:{code,message}}});
    };
    await page.route(matches,legacyRelay);
    await fs.chmod(storage,0o500);
    try {
      assert.equal((await submit()).status(),500);
      await alert.filter({hasText:'未收到删除结果'}).waitFor();
    } finally { await fs.chmod(storage,permissions); }
    await page.unroute(matches,legacyRelay);
    const beforeCheck=deletions.length;
    await control('核对删除结果').press('Enter');
    await dialog.locator('[data-delete-notice]').filter({hasText:'原存档目前仍在'}).waitFor();
    await confirm.waitFor();
    assert.equal(deletions.length,beforeCheck);
    assert.deepEqual(await fs.readFile(work),original);
  }

  let realReply;
  const relay = async route => {
    if (route.request().method()!=='DELETE') return route.continue();
    const actual=await route.fetch();
    assert.equal(actual.status(),200);
    realReply=await actual.json();
    assert(realReply.ok && realReply.session_id===target);
    await route.fulfill({response:actual,status:500,json:rejection});
  };
  await page.route(matches,relay);
  const delayed=await submit();
  await page.unroute(matches,relay);
  assert.equal(delayed.status(),500);
  assert.notEqual(requestId(deletions[0]),requestId(deletions.at(-1)));
  assert.equal(realReply.delete_request_id,requestId(deletions.at(-1)));
  await assert.rejects(fs.stat(work),{code:'ENOENT'});
  let result;
  if (baseline) {
    await alert.filter({hasText:'战局已保留'}).waitFor();
    assert(await confirm.isEnabled());
    assert.equal(await control('核对删除结果').count(),0);
    result={wronglyReportedKept:true,retryOfferedAfterActualDeletion:true};
  } else {
    await alert.filter({hasText:'未收到删除结果'}).waitFor();
    assert(await control('确认删除').isDisabled());
    await control('核对删除结果').waitFor();
    await page.reload();
    await openList();
    const marker=page.getByRole('button',{name:'核对 '+target,exact:true});
    await marker.and(page.locator('button:enabled')).press('Enter');
    const [status]=await Promise.all([
      page.waitForResponse(r=> new URL(r.url()).pathname===new URL(address+'/progress').pathname && r.request().method()==='GET'),
      control('核对删除结果').press('Enter'),
    ]);
    assert.equal(status.status(),404);
    const missing=(await status.json()).detail;
    assert.equal(missing.code,'saved_session_missing');
    assert.equal(missing.session_id,target);
    await dialog.waitFor({state:'hidden'});
    await marker.waitFor({state:'detached'});
    await row(target).waitFor({state:'detached'});
    result={actualPermissionRejectionWasSpecific:true,staleRejectionDidNotClaimKept:true,
      legacyStorageRejectionCheckedWithoutResubmitting:true,recoverySurvivedReload:true,reconciledByReadOnly404:true};
  }
  assert.equal(deletions.length,baseline?2:3);
  assert.equal(new Set(deletions.map(requestId)).size,deletions.length);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({...result,actualDeletionCommitted:true,deleteRequests:deletions.length,pageErrors:errors}));
} finally { await browser.close(); }
