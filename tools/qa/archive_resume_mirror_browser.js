import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';

export function installResumeProgress(api) {
  // Observe the actual fetch and body read in this document. Firefox can
  // omit Playwright's terminal event even for a GET served successfully.
  const progress = new Map();
  window.__qaResumeProgress = address => progress.get(address) ?? {pending:0,completed:0};
  const fetch = window.fetch.bind(window);
  window.fetch = async (input, options) => {
    const address = typeof input==='string' ? input : input?.url ?? String(input);
    const method = options?.method ?? input?.method ?? 'GET';
    if(method!=='GET' || !address.startsWith(api+'/api/sessions/') || !address.endsWith('/progress'))
      return fetch(input,options);
    const status = window.__qaResumeProgress(address);
    progress.set(address,status);
    status.pending++;
    let settled = false;
    const settle = ok => {
      if(settled) return;
      settled = true;
      status.pending--;
      if(ok) status.completed++;
    };
    try {
      const response = await fetch(input,options);
      const text = response.text.bind(response);
      response.text = async () => {
        try {
          const body = await text();
          settle(response.ok);
          return body;
        } catch(error) { settle(false); throw error; }
      };
      return response;
    } catch(error) { settle(false); throw error; }
  };
}

export async function trackResumeProgress(page,api) {
  await page.addInitScript(installResumeProgress,api);
  return async function waitForQuiet(address) {
    const baseline = await page.evaluate(address=>window.__qaResumeProgress(address).completed,address);
    await page.waitForFunction(({address,baseline})=>{
      const observed = window.__qaResumeProgress(address);
      return observed.completed>baseline && observed.pending===0;
    },{address,baseline},{timeout:12000});
  };
}

// The real reader and storage have separate lifecycles. Corrupt only the
// browser's choice, never its server-side checkpoint.
export async function verifyResumeMirror(page,{id,identity,api,evidence,browserName,writes,errors,waitForQuiet}) {
  const assert = (ok,detail) => { if (!ok) throw Error(detail); };
  const address = api+'/api/sessions/'+id;
  const reader = page.url();
  const key = 'gentactix-session-binding:'+api;
  const workspace = page.getByTestId('map-workbench');
  const hint = page.getByTestId('resume-selection-unreadable');
  const binding = () => page.evaluate(key=>{
    try { const data=JSON.parse(localStorage.getItem(key)); return data?.selection ?? data; }
    catch { return null; }
  },key);
  const corrupt = value => page.evaluate(({key,id,value})=>{
    if (localStorage.getItem('gentactix-session')!==id) throw Error('The expected legacy pointer was missing');
    localStorage.setItem(key,value);
  },{key,id,value});
  const checkpoint = path.join(evidence,'sessions',id+'.json');
  const digest = () => createHash('sha256').update(readFileSync(checkpoint)).digest('hex');
  const initialWrites = writes.length;
  const original = digest();
  let phase = 'healthy mirror repair';
  const failures = [];
  let settledChecks=0;
  page.on('pageerror',error=>failures.push({phase,message:error.message,stack:error.stack}));
  const waitForObserver = async () => {
    // Let a real idle poll finish before unloading an active reader.
    // Otherwise WebKit may abort the request during document teardown.
    try { await waitForQuiet(address+'/progress'); }
    catch(error) { throw Error(`${phase}: archive progress did not settle before reloading`, {cause:error}); }
    settledChecks++;
  };

  await corrupt('{broken');
  await waitForObserver();
  await page.reload({waitUntil:'domcontentloaded'});
  await workspace.waitFor();
  assert((await binding())?.archiveIdentity?.instance===identity.instance && digest()===original,
    'The intact IndexedDB selection did not repair the damaged mirror');

  phase = 'close and replace';
  const backup = await page.request.get(address+'/export?compact=true');
  assert(backup.ok(),'Could not export the private fixed-archive fixture');
  const payload = await backup.json();
  await corrupt('{broken');
  // Shut down the active reader before replacing the saved copy so its
  // live poll cannot handle the change before the cold restore test.
  await waitForObserver();
  await page.goto('about:blank');
  assert((await page.request.delete(address)).ok(),'Could not replace the private archive');
  const imported = await page.request.post(api+'/api/sessions/import',{data:{export:payload}});
  assert(imported.ok(),'Could not re-register the private fixed archive');
  const replacement = (await (await page.request.get(address)).json()).archive_identity;
  assert(replacement.instance!==identity.instance && replacement.dataset_hash===identity.dataset_hash,
    'The restoration fixture was not a distinct registration of the same data');
  const saved = digest();

  await page.addInitScript(()=>Object.defineProperty(window,'indexedDB',{
    get(){ throw new DOMException('QA browser storage unavailable','SecurityError'); },
  }));
  const reads = [];
  page.on('request',request=>{if(request.method()==='GET' && request.url()===address) reads.push(request.url());});
  const ready = page.getByRole('tab',{name:/已保存战局/});
  const row = page.locator('[data-session-id="'+id+'"]');
  const reload = () => page.reload({waitUntil:'domcontentloaded'});
  const damagedChoices = [() => page.goto(reader,{waitUntil:'domcontentloaded'}), async () => {
    await corrupt(JSON.stringify({id,archiveIdentity:{dataset_hash:identity.dataset_hash}}));
    await reload();
  }];
  phase = 'damaged restore';
  for(const reopen of damagedChoices){
    await reopen();
    await hint.getByRole('status').filter({hasText:'无法确认上次打开的是哪份存档'}).waitFor();
    const choose = hint.getByRole('button',{name:'查看已保存战局',exact:true});
    await choose.focus();
    await page.keyboard.press('Enter');
    await row.waitFor();
    assert(await ready.getAttribute('aria-selected')==='true' &&
      await ready.evaluate(tab=>document.activeElement===tab),'The list action did not focus the saved tab');
    assert(!await workspace.isVisible() && reads.length===0 && digest()===saved,
      'A damaged selection silently reverted to the ID-only pointer');
  }
  await page.screenshot({path:path.join(evidence,browserName+'-explicit-open-required.png')});
  phase = 'explicit open';
  await row.getByRole('button',{name:/打开战局/}).click();
  await workspace.waitFor();
  assert((await binding())?.archiveIdentity?.instance===replacement.instance && reads.length>=1,
    'Explicit open did not attach the correct registration');
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
  await ready.waitFor();
  assert(!await hint.count(),'The unreadable-selection notice persisted after a confirmed open');

  phase = 'legacy-only reopen';
  await page.evaluate(key=>localStorage.removeItem(key),key);
  await waitForObserver();
  await reload();
  await workspace.waitFor();
  const pinned = (await binding())?.archiveIdentity?.instance;
  assert(pinned===replacement.instance,'Legacy-only migration did not pin the registration');
  await waitForObserver();
  assert(digest()===saved && writes.length===initialWrites,'Legacy-only recovery changed durable data');
  assert(!errors.length,'Page exceptions during recovery: '+JSON.stringify(failures));
  return {identity:replacement,durableRepairsMirror:true,invalidMirrorCases:2,automaticArchiveReadsBeforeChoice:0,
    noticeWithKeyboardListAction:true,noticeClearedAfterOpen:true,manualOpenPinned:true,legacyOnlyMigrates:true,
    progressSettledChecks:settledChecks,checkpointUnchanged:true,extraWrites:0,pageErrors:errors};
}
