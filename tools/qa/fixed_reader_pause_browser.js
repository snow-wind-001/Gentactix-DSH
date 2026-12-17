// The parent runner owns the only process this probe may pause.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';

const assert = (value,message)=>{if(!value) throw Error(message);};

export async function verifyPausedReceipt(page,{api,evidence,browserName,writes,errors}) {
  assert(process.platform==='linux' && /^http:\/\/127\.0\.0\.1:\d+$/.test(api),'Use a private Linux reader');
  const owner=JSON.parse(readFileSync(path.join(evidence,'pause-owner.json'),'utf8'));
  const health=await (await page.request.get(api+'/api/health')).json();
  assert(Number.isSafeInteger(owner.pid) && owner.pid>1 && owner.pid===health.build.pid &&
    owner.launch===health.build.launch_id && health.runtime?.enabled===false && !health.harness_started,
    'Do not pause a process outside this isolated run');

  const entry=n=>page.locator('.workspace-clock b').getByText('史料事件 '+n,{exact:true});
  const advance=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  await page.getByRole('textbox',{name:'搜索战役'}).fill('第二次长沙');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
  const edition=page.locator('#replay-source-version');
  await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
  await edition.selectOption('1.2.4');
  const [launch]=await Promise.all([
    page.waitForResponse(r=>r.url()===api+'/api/sessions/fixed-launch' && r.request().method()==='POST'),
    page.getByTestId('launch-start').click(),
  ]);
  const first=await launch.json();
  assert(launch.ok() && first.settings?.history_source_only && first.archive_progress.total===8 &&
    first.archive_progress.version==='1.2.4','Wrong fixture for the terminal receipt');
  const id=first.session_id, identity=first.archive_identity;
  const archive=api+'/api/sessions/'+id;
  const checkpoint=path.join(evidence,'sessions',id+'.json');
  const fingerprint=()=>createHash('sha256').update(readFileSync(checkpoint)).digest('hex');
  const nextReply=()=>page.waitForResponse(r=>r.url()===archive+'/next' && r.request().method()==='POST');
  for(let n=1;n<7;n++) {
    await entry(n).waitFor();
    const [turn]=await Promise.all([nextReply(),advance.click()]);
    assert(turn.ok() && (await turn.json()).turn_count===n,'Could not reach the penultimate saved entry');
  }
  await entry(7).waitFor();
  const previous=fingerprint();
  let committed, release, finished;
  const seen=new Promise(resolve=>{committed=resolve;});
  const gate=new Promise(resolve=>{release=resolve;});
  const done=new Promise(resolve=>{finished=resolve;});
  await page.route(archive+'/next',async route=>{
    try {
      const reply=await route.fetch();
      committed({ok:reply.ok(),body:await reply.json()});
      await gate;
      await route.fulfill({response:reply}).catch(()=>{});
    } catch { committed(null); } finally { finished(); }
  },{times:1});
  const check=page.getByTestId('archive-receipt-check');
  let paused=false, diskHash, pausedMs;
  try {
    await advance.press('Enter');
    const response=await seen;
    assert(response?.ok && response.body.turn_count===7 && response.body.war_state?.history_replay?.status==='completed',
      'The terminal save did not finish before the QA pause');
    diskHash=fingerprint();
    assert(diskHash!==previous,'The final entry did not replace the private checkpoint');
    process.kill(owner.pid,'SIGSTOP');
    paused=true;
    const since=Date.now();
    await check.waitFor({timeout:18000});
    await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='archive-receipt-check');
    assert(await entry(7).isVisible() && await advance.isDisabled() && await check.isEnabled() &&
      fingerprint()===diskHash && writes.length===8 && !errors.length,
      'Pause claimed a result, allowed a repeat, or changed the registered archive');
    pausedMs=Date.now()-since;
    await page.screenshot({path:path.join(evidence,browserName+'-receipt-unknown.png')});
  } finally {
    if(paused) process.kill(owner.pid,'SIGCONT');
    release();
    await done;
  }

  await page.keyboard.press('Enter');
  await entry(8).waitFor();
  const complete=page.getByRole('button',{name:'固定史料已读完',exact:true});
  await complete.waitFor();
  const still=await (await page.request.get(api+'/api/health')).json();
  assert(still.build.pid===owner.pid && still.build.launch_id===owner.launch && await complete.isDisabled() &&
    fingerprint()===diskHash && writes.length===8 && !errors.length,
    'Receipt recovery restarted the process, repeated a write, or left the reader incomplete');
  const terminalFocus=await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='top-controls',
    null,{timeout:1800}).then(()=>true,()=>false);
  await page.screenshot({path:path.join(evidence,browserName+'-receipt-complete.png')});
  assert(terminalFocus,'Confirmed terminal receipt did not return keyboard focus to the reading actions');
  await page.keyboard.press('Enter');
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导出紧凑史料存档',exact:true}).waitFor();
  const expectedWrites=['/api/sessions/fixed-launch',...Array(7).fill('/api/sessions/'+id+'/next')];
  assert(JSON.stringify(writes)===JSON.stringify(expectedWrites),'The recovery workflow did not preserve exactly one save per entry');
  return {id,identity,pid:owner.pid,entry:8,pausedMs,focusReachedReadingActions:terminalFocus,
    readingActionsOpenedByKeyboard:true,noAutomaticReplay:true,sameBackendResumed:true,
    checkpointUnchangedAfterCommit:true,writes:[...writes],pageErrors:[...errors]};
}
