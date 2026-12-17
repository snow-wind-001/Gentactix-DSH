import assert from 'node:assert/strict';
import {existsSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, folder, a, b, engine, baseline} = JSON.parse(raw);
const origins = new Set([front, api]);
assert([...origins].every(url => /^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert([a,b].every(id=>/^[a-f0-9]{12}$/.test(id)) && a!==b);
const archive = id => api+'/api/sessions/'+id;
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const context = await browser.newContext({viewport:{width:390,height:844}});
const url = front+'/?backend='+encodeURIComponent(api);
const checkpoint = path.join(folder,'session_dir',a+'.json');
const original = readFileSync(checkpoint);
const damage = Buffer.from('{"incomplete":', 'utf-8');
const replace = content => {
  const stage = checkpoint+'.qa-replace';
  writeFileSync(stage,content);
  renameSync(stage,checkpoint);
};
const writes=[], faults=[];
let page;
const start = async status => {
  page = await context.newPage();
  page.on('pageerror',error=>faults.push(error.message));
  page.on('request',request=>{
    if (request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method()))
      writes.push(request.method()+' '+request.url());
  });
  const received = status && page.waitForResponse(response=>response.url()===archive(a) &&
    response.request().method()==='GET' && response.status()===status);
  await page.goto(url,{waitUntil:'domcontentloaded'});
  return received ? (await received).json() : undefined;
};
const pointer = () => page.evaluate(()=>localStorage.getItem('gentactix-session'));
const workspace = () => page.getByTestId('map-workbench');
const entry = n => page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
const listing = () => page.getByRole('tab',{name:/已保存战局/});
const row = id => page.locator('[data-session-id="'+id+'"]');
const open = id => row(id).getByRole('button',{name:/打开战局/}).click();

try {
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  await start();
  await listing().click();
  await open(a);
  await entry(2).waitFor();
  assert.equal(await pointer(),a);
  const {archive_identity: identity} = await (await context.request.get(archive(a))).json();
  assert(identity?.instance && identity.dataset_hash,'Archive has no identity');
  await page.close();

  replace(damage);
  const damagedResponse = await start(409);
  assert.equal(damagedResponse.detail.code,'saved_session_checkpoint_unreadable');
  const missing = () => page.getByTestId('archive-no-longer-saved');
  const unreadable = page.getByTestId('archive-resume-unreadable');
  const reconnect = baseline
    ? page.getByRole('alert').filter({hasText:'已保留存档标识'}).getByRole('button',{name:'重新连接',exact:true})
    : unreadable.getByRole('button',{name:'重试打开上次存档',exact:true});
  await reconnect.waitFor();
  assert(!await workspace().count() && !await missing().count());
  assert.equal(await pointer(),a);
  assert.deepEqual(readFileSync(checkpoint),damage);
  if (baseline) assert.equal(await unreadable.count(),0);
  else {
    assert.match(await unreadable.innerText(),/原文件.*已保留/);
    assert(await unreadable.evaluate(element=>{
      const [message,...actions] = Array.from(element.children, child=>child.getBoundingClientRect());
      return message.width>=element.clientWidth*.85 && actions.every(action=>action.top>=message.bottom) &&
        element.scrollHeight<=element.clientHeight+1;
    }),'Narrow notice squeezed or clipped the message beside its actions');
    await page.screenshot({path:path.join(folder,'unreadable-checkpoint.png')});
  }
  replace(original);
  await reconnect.press('Enter');
  await entry(2).waitFor();
  assert.equal(await pointer(),a);
  assert.deepEqual(readFileSync(checkpoint),original);
  await page.close();

  const removed = await context.request.delete(archive(a)+'?'+new URLSearchParams({
    expected_archive_instance:identity.instance,expected_dataset_hash:identity.dataset_hash,
  }));
  assert(removed.ok()&&!existsSync(checkpoint),'QA client could not delete the isolated archive');
  const missingResponse = await start(404);
  assert.equal(missingResponse.detail.code,'saved_session_missing');
  assert.equal(missingResponse.detail.session_id,a);
  await page.waitForFunction(()=>localStorage.getItem('gentactix-session')===null);
  assert(!await workspace().count());
  if (baseline) {
    assert.equal(await missing().count(),0,'Old UI unexpectedly reported the missing previous archive');
    await listing().click();
  } else {
    await missing().getByRole('status').filter({hasText:'此存档已不存在'}).waitFor();
    await page.screenshot({path:path.join(folder,'confirmed-missing.png')});
    await missing().getByRole('button',{name:'查看已保存战局',exact:true}).press('Enter');
    assert(await listing().evaluate(tab=>document.activeElement===tab),'Saved list did not receive focus');
    assert.equal(await row(a).count(),0);
  }
  await open(b);
  await entry(1).waitFor();
  assert.equal(await pointer(),b);
  assert(!existsSync(checkpoint));
  assert.deepEqual({writes,faults},{writes:[],faults:[]});
  process.stdout.write(JSON.stringify({engine,baseline,
    unreadableNotice:!baseline,preservedChoiceDuringReadFailure:true,recoveredEntryAfterRepair:2,
    narrowNoticeFits:!baseline,
    confirmedMissingNotice:!baseline,confirmedMissingChoiceCleared:true,openedAlternative:true,
    oldCheckpointUnchangedBeforeExplicitDeletion:true,rendererWrites:0,pageErrors:faults}));
} finally {
  await browser.close();
}
