import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {createReadStream} from 'node:fs';
import path from 'node:path';

const [module, raw] = process.argv.slice(2);
const {api,front,engine,out,baseline,wallClock,sid,other,checkIdleBody} = JSON.parse(raw);
assert([api,front].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) && api!==front);
assert(/^[a-f0-9]{12}$/.test(sid));
const browser = await createRequire(import.meta.url)(module)[engine].launch();
const context = await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true});
await context.route(url=>![api,front].includes(url.origin),route=>route.abort());
const page=await context.newPage();
page.setDefaultTimeout(16000);
const writes=[], downloads=[], errors=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('download',download=>downloads.push(download));
page.on('request',req=>{
  if (req.url().startsWith(api+'/api/') && !['OPTIONS','GET'].includes(req.method())) writes.push(req.method());
});
await page.addInitScript(() => {
  const set=window.setTimeout.bind(window), clear=window.clearTimeout.bind(window);
  const timers=new Map(), queued=[];
  const originalDigest=crypto.subtle.digest.bind(crypto.subtle);
  const info={calls:0, completed:0, byteLength:0, naturalTimeouts:0, pause:true};
  window.setTimeout=(callback,delay,...args)=>{
    if (delay!==60000 || typeof callback!=='function') return set(callback,delay,...args);
    const key=set(()=>{timers.delete(key);info.naturalTimeouts++;callback(...args);},delay);
    timers.set(key,()=>{clear(key);timers.delete(key);callback(...args);});
    return key;
  };
  window.clearTimeout=key=>{timers.delete(key);clear(key);};
  crypto.subtle.digest=async (alg, bytes)=>{
    if (alg!=='SHA-256' || bytes.byteLength<2*1024*1024) return originalDigest(alg,bytes);
    info.calls++;
    info.byteLength=bytes.byteLength;
    if (info.pause) await new Promise(resolve=>queued.push(resolve));
    const value=await originalDigest(alg,bytes);
    info.completed++;
    return value;
  };
  window.__qaExportValidation={info, active:()=>timers.size, release:()=>queued.shift()?.(),
    advanceIdle:()=>{const pending=[...timers.values()];pending.forEach(fire=>fire());return pending.length;}};
});
const archive=`${api}/api/sessions/${sid}`;
const isExport=url=>new URL(url).pathname===new URL(archive+'/export').pathname;
const toolbar=page.getByTestId('top-controls');
const menu=page.getByRole('navigation',{name:'工作台菜单'});
const compact=menu.getByRole('button',{name:'导出紧凑史料存档',exact:true});
const progress=page.getByTestId('archive-export-progress');
const cancel=page.getByTestId('archive-export-cancel');
const feedback=page.getByTestId('archive-export-feedback');
const verifying=progress.getByRole('status').filter({hasText:'正在校验备份完整性'});
const waitHash=calls=>page.waitForFunction(n=>window.__qaExportValidation.info.calls===n,calls);
const releaseHash=()=>page.evaluate(()=>window.__qaExportValidation.release());
const advanceIdle=()=>page.evaluate(()=>window.__qaExportValidation.advanceIdle());
async function startExport(){
  if (await toolbar.getAttribute('aria-expanded')!=='true') await toolbar.press('Enter');
  const button=compact.and(page.locator('button:enabled'));
  await button.waitFor();
  const [response]=await Promise.all([page.waitForResponse(r=>isExport(r.url())),button.press('Enter')]);
  assert(response.ok());
  return {bytes:Number(await response.headerValue('content-length')),
    digest:await response.headerValue('x-gentactix-archive-sha256')};
}

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator(`.saved-battle[data-session-id="${sid}"]`).getByRole('button',{name:/打开战局/}).press('Enter');
  await page.locator('.workspace-clock').getByText('史料事件 67',{exact:true}).waitFor();
  const wire=await startExport();
  await waitHash(1);
  assert(wire.bytes>=2*1024*1024 && /^[0-9a-f]{64}$/.test(wire.digest));
  assert.equal(await page.evaluate(()=>window.__qaExportValidation.info.byteLength),wire.bytes);
  let elapsedMs=null, advanced=null;
  if (wallClock) {
    const begin=Date.now();
    await new Promise(resolve=>setTimeout(resolve,61000));
    elapsedMs=Date.now()-begin;
    assert.equal(await page.evaluate(()=>window.__qaExportValidation.info.naturalTimeouts),baseline?1:0);
  } else {
    advanced=await advanceIdle();
    assert.equal(advanced,baseline?1:0);
  }
  let result;
  if (baseline) {
    await releaseHash();
    await feedback.filter({hasText:'导出超过 60 秒未收到数据'}).waitFor();
    assert.equal(downloads.length,0);
    result={wronglyTimedOutInVerification:true};
  } else {
    await verifying.waitFor();
    assert(await cancel.isEnabled() && !await feedback.isVisible());
    const [download]=await Promise.all([page.waitForEvent('download'),releaseHash()]);
    const target=path.join(out,'verified.json');
    await download.saveAs(target);
    const digest=createHash('sha256');
    let downloaded=0;
    for await (const bytes of createReadStream(target)) { downloaded+=bytes.length; digest.update(bytes); }
    assert.equal(digest.digest('hex'),wire.digest);
    assert.equal(downloaded,wire.bytes);
    await progress.waitFor({state:'hidden'});

    await startExport();
    await waitHash(2);
    await verifying.waitFor();
    await cancel.press('Enter');
    await feedback.filter({hasText:'已取消导出，未保存下载文件'}).waitFor();
    await page.waitForFunction(()=>document.activeElement?.matches('[data-testid="top-controls"]'));
    await releaseHash();
    await page.waitForFunction(()=>window.__qaExportValidation.info.completed===2);
    assert.equal(downloads.length,1);

    if(checkIdleBody){
      const control=api+'/__qa/export-hold/'+sid;
      assert((await page.request.post(control)).ok());
      try {
        await startExport();
        await page.getByTestId('archive-export-bytes').filter({hasText:'已接收 2 MiB'}).waitFor();
        assert(!await verifying.isVisible());
        assert.equal(await advanceIdle(),1);
        await feedback.filter({hasText:'导出超过 60 秒未收到数据'}).waitFor();
        await progress.waitFor({state:'hidden'});
        assert.equal(downloads.length,1);
        await compact.and(page.locator('button:enabled')).waitFor();
      } finally { await page.request.delete(control); }
    }
    assert(/^[a-f0-9]{12}$/.test(other) && other!==sid);
    await startExport();
    await waitHash(3);
    await verifying.waitFor();
    await menu.getByRole('button',{name:'想定管理',exact:true}).and(page.locator('button:enabled')).press('Enter');
    await page.getByRole('tab',{name:/已保存战局/}).click();
    const otherRow=page.locator(`.saved-battle[data-session-id="${other}"]`);
    await otherRow.getByRole('button',{name:/打开战局/}).and(page.locator('button:enabled')).press('Enter');
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    await releaseHash();
    await page.waitForFunction(()=>window.__qaExportValidation.info.completed===3);
    assert.equal(downloads.length,1);
    assert(!await progress.isVisible() && !await feedback.isVisible());
    if (await toolbar.getAttribute('aria-expanded')!=='true') await toolbar.press('Enter');
    await compact.and(page.locator('button:enabled')).waitFor();
    result={downloadAfterSlowVerification:true,cancelDuringVerificationSavedNothing:true,focusReturned:true,
      transferIdleTimeoutChecked:checkIdleBody,switchedDuringVerificationWithoutOldDownload:true};
  }
  assert.deepEqual(writes,[]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({...result,bytes:wire.bytes,receivedBeforeCheck:true,wallClockElapsedMs:elapsedMs,
    watchdogsFiredByFixture:advanced,downloads:downloads.length,writes:0,pageErrors:errors}));
} finally { await browser.close(); }
