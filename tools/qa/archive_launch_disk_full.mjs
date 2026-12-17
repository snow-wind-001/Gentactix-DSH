import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
import {readdir,readFile,statfs,unlink} from 'node:fs/promises';
import path from 'node:path';

const [modulePath,raw] = process.argv.slice(2);
const {front,api,root,filler,other,engine,reader,baseline,version,out,crossedReceipt,
  container,immediateReload,browserReload,sharedVolume} = JSON.parse(raw);
const origins = new Set([front,api]);
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const page = await browser.newPage({viewport:{width:390,height:844}});
await page.route(url=>!origins.has(url.origin),route=>route.abort());
const diagnose = process.env.GENTACTIX_QA_RELOAD_DIAGNOSTICS === '1';
if (diagnose) await page.addInitScript(()=>{
  const record = (event,message) => {
    const key = 'gtx-qa-document-events';
    const prior = JSON.parse(sessionStorage.getItem(key) ?? '[]');
    prior.push({event,message});
    sessionStorage.setItem(key,JSON.stringify(prior));
  };
  window.addEventListener('error',event=>record('error',event.message??''));
  window.addEventListener('unhandledrejection',event=>record('unhandledrejection',String(event.reason)));
  window.addEventListener('pagehide',()=>record('pagehide',''));
});
const documentary = reader==='dsh';
const endpoint = api+'/api/sessions/'+(documentary?'documentary':'fixed')+'-launch';
const sends=[],reads=[],errors=[],pageErrorStacks=[],transportFailures=[],progressRequests=[];
let phase = 'launch';
const resident = path.join(root,other+'.json');
assert(!container || (/^gtx-launch-qa-[a-f0-9]{12}-warm$/.test(container) &&
  root==='/data/sessions' && filler==='/data/sessions/qa-filler' && front===api));
const inContainer = (...args) => execFileSync('docker',['exec',container,...args],{timeout:12000});
const volume = container ? {
  entries:async () => JSON.parse(inContainer('python','-c',
    'import json,os;print(json.dumps(os.listdir("/data/sessions")))').toString()),
  read:async name => inContainer('cat',name),
  free:async () => Number(inContainer('python','-c','import os;print(os.statvfs("/data/sessions").f_bavail)')),
  release:async () => inContainer('rm','--',filler),
} : {
  entries:async () => readdir(root),
  read:readFile,
  free:async () => (await statfs(root)).bavail,
  release:async () => unlink(filler),
};
const entries = volume.entries;
const residentBytes = await volume.read(resident);
page.on('pageerror',error=>{
  errors.push(error.message);
  pageErrorStacks.push({phase,message:error.message,stack:error.stack});
});
page.on('requestfailed',request=>{
  const url = new URL(request.url());
  if(url.origin===api) transportFailures.push([phase,request.method(),url.pathname,request.failure()?.errorText]);
});
page.on('request',request=>{
  if(request.method()==='POST' && request.url()===endpoint) sends.push(request.postDataJSON().launch_id);
  if(request.method()==='GET' && request.url().startsWith(endpoint+'/')) reads.push(request.url());
  if(request.method()==='GET' && request.url().startsWith(api+'/api/sessions/') &&
      new URL(request.url()).pathname.endsWith('/progress')) progressRequests.push({phase,url:request.url()});
});

try {
  await page.goto(container?front:front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().press('Enter');
  await page.getByRole('button',{name:'阅读固定史料',exact:true}).press('Enter');
  const edition = page.getByLabel('回溯史料版本',{exact:true});
  await edition.locator('option[value="'+version+'"]').waitFor({state:'attached'});
  await edition.selectOption(version);
  const mode = page.getByLabel('执行方式',{exact:true});
  if (documentary) await mode.selectOption('narrative');
  const start = page.getByTestId('launch-start');
  const trigger = start.and(page.locator(':enabled'));
  const response = () => page.waitForResponse(r=>r.url()===endpoint && r.request().method()==='POST');
  const open = async () => (await Promise.all([response(),trigger.press('Enter')]))[0];
  const error = page.getByTestId('fixed-launch-feedback').getByRole('alert');
  const first = page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
  const code = documentary ? 'documentary_launch_not_saved' : 'fixed_launch_not_saved';
  const noCheckpoint = async () => {
    const files = await entries();
    assert.deepEqual(files.filter(name=>name.endsWith('.json')),[other+'.json']);
    assert(!files.some(name=>name.endsWith('.tmp')));
    assert((await volume.read(resident)).equals(residentBytes));
  };
  if (crossedReceipt) {
    await noCheckpoint();
    await page.route(endpoint,async route=>{
      const actual = await route.fetch();
      assert(actual.ok(),'Isolated first entry was not published');
      await route.fulfill({status:507,headers:{'access-control-allow-origin':front},
        json:{detail:{code,launch_id:'e'.repeat(32),storage_reason:'full',message:'另一开档请求的隔离存储错误'}}});
    },{times:1});
    assert.equal((await open()).status(),507);
    const sid = sends[0].slice(0,12);
    const target = path.join(root,sid+'.json');
    const published = await volume.read(target);
    const check = page.getByTestId('fixed-launch-check');
    await check.waitFor();
    assert(await start.isDisabled());
    assert.deepEqual(reads,[]);
    phase = 'reload-with-pending-receipt';
    await page.reload();
    await check.press('Enter');
    await first.waitFor();
    assert.deepEqual(reads,[endpoint+'/'+sends[0]]);
    assert.equal(sends.length,1);
    assert((await volume.read(target)).equals(published));
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,reader,mismatchedReplyRejected:true,createRequests:1,
      checkRequests:1,entry:1,sid,checkpointUnchanged:true,pageErrors:errors}));
  } else {
    assert.equal(await volume.free(),0);
    const failed = await open();
    const {detail} = await failed.json();
    assert.equal(detail.code,code);
    if (baseline) {
      assert.equal(failed.status(),documentary?502:500);
      if (documentary) assert.match(detail.message,sharedVolume==='roles'?/角色记忆/:/No space left on device|\.documentary\.tmp/);
      else assert.doesNotMatch(detail.message,/空间或配额不足/);
    } else {
      assert.equal(failed.status(),507);
      assert.equal(detail.storage_reason,'full');
      assert.equal(detail.launch_id,sends[0]);
      assert.match(detail.message,/空间或配额不足.*未创建.*释放空间/);
      assert.doesNotMatch(detail.message,/Errno|\.tmp|\/session_dir/);
    }
    await error.filter({hasText:detail.message}).waitFor();
    assert(await start.isEnabled());
    assert.equal(await edition.inputValue(),version);
    assert.equal(await mode.inputValue(),documentary?'narrative':'source');
    assert.equal(await page.getByTestId('fixed-launch-check').count(),0);
    assert.deepEqual(reads,[]);
    assert.equal(sends.length,1);
    await noCheckpoint();
    await volume.release();
    assert(await volume.free()>0);
    await noCheckpoint();
    assert.equal(sends.length,1);
    const success = await open();
    assert.equal(success.status(),200);
    const snapshot = await success.json();
    assert.equal(snapshot.turn_count,0);
    assert.equal(snapshot.session_id,sends[1].slice(0,12));
    assert.equal(sends.length,2);
    assert.notEqual(sends[0],sends[1]);
    await first.waitFor();
    assert(!(await entries()).includes(sends[0].slice(0,12)+'.json'));
    // The visible first frame precedes startup recovery and its progress GET.
    // Reload a settled workspace here. The crossed-reply branch separately
    // reloads while the launch is still awaiting its receipt.
    if(!immediateReload) {
      await page.getByRole('button',{name:'推进下一史料事件',exact:true}).and(page.locator(':enabled')).waitFor();
      const progress = await page.waitForResponse(r => r.url()===api+'/api/sessions/'+snapshot.session_id+'/progress' &&
        r.ok() && r.request().method()==='GET');
      assert.equal(await progress.finished(),null);
    }
    phase = 'reload-after-publication';
    if(browserReload) {
      await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),
        page.evaluate(()=>{setTimeout(()=>window.location.reload(),0);})]);
    } else await page.reload();
    await first.waitFor();
    if (immediateReload) await page.getByRole('button',{name:'推进下一史料事件',exact:true})
      .and(page.locator(':enabled')).waitFor();
    assert.deepEqual(reads,[]);
    assert.equal(sends.length,2);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,reader,baseline,failureStatus:failed.status(),noFileOnFailure:true,
      rawPathInFailure:detail.message.includes('/session_dir/'),rawOsErrorInFailure:/Errno|No space left/.test(detail.message),
      selectionRetained:true,noAutomaticRetry:true,immediateReload:!!immediateReload,sameOrigin:front===api,sharedVolume,
      initialProgressReads:progressRequests.filter(r=>r.phase==='launch').length,
      checkRequests:reads.length,createRequests:sends.length,entry:1,sid:snapshot.session_id,pageErrors:errors}));
  }
} catch(error) {
  await page.screenshot({path:path.join(out,'failure.png'),timeout:2500}).catch(()=>{});
  const documentEvents = diagnose ? await page.evaluate(()=>
    JSON.parse(sessionStorage.getItem('gtx-qa-document-events') ?? '[]')).catch(()=>null) : undefined;
  console.error(JSON.stringify({errors,pageErrorStacks,transportFailures,progressRequests,documentEvents}));
  throw error;
} finally {
  await browser.close();
}
