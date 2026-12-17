import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [modulePath,input]=process.argv.slice(2);
const {engine,front,api,folder,baseline}=JSON.parse(input);
const endpoints=new Set([front,api]);
const assert=(value,message)=>{if(!value) throw Error(message);};
assert([...endpoints].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)),'Use isolated local servers');
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch({headless:true});
try {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!endpoints.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  const errors=[],writes=[],checks=[];
  page.on('pageerror',error=>errors.push(error.name));
  page.on('request',request=>{
    if(!request.url().startsWith(api+'/api/')) return;
    const path=new URL(request.url()).pathname;
    if(!['GET','OPTIONS'].includes(request.method())) writes.push(path);
    else if(path.startsWith('/api/sessions/import/receipts/')) checks.push(path);
  });
  const importPath='/api/sessions/import';
  async function fixture(keep) {
    const created=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:crypto.randomUUID().replaceAll('-',''),
      battle:'抗日战争-全面反攻与受降总览-1945.08至1945.09',source_version:'1.4.0'}});
    assert(created.ok(),'Could not create a public-source reader fixture');
    const id=(await created.json()).session_id;
    const path='/api/sessions/'+id;
    const exported=await page.request.get(api+path+'/export?compact=true');
    assert(exported.ok(),'Could not export the public-source fixture');
    if(!keep) assert((await page.request.delete(api+path)).ok(),'Could not release the fixture ID for import');
    return {id,path,document:await exported.text(),disk:join(folder,'session_dir',id+'.json')};
  }
  const earlier=await fixture(true),contender=await fixture(false),fallback=await fixture(false);
  const unconfirmed=baseline?null:await fixture(false);
  const earlierBytes=await readFile(earlier.disk);
  await page.goto(front+'/?backend='+api);
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="'+earlier.id+'"]').locator('.open-battle').click();
  const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
  const file=dialog.getByLabel('战局 JSON 文件',{exact:true});
  const confirm=dialog.getByTestId('import-confirm');
  const receipt=dialog.getByTestId('import-check-receipt');
  const open=async()=>{
    const nav=page.getByRole('navigation',{name:'工作台菜单'});
    if(!await nav.isVisible()) await page.getByTestId('top-controls').click();
    await nav.getByRole('button',{name:'导入战局',exact:true}).click();
    await dialog.waitFor();
  };
  const selected=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const readTicket=()=>page.evaluate(address=>sessionStorage.getItem('gentactix-fixed-import:'+address),api);
  const choose=(name,document)=>file.setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(document)});
  await open();
  await choose('first.json',contender.document);
  await dialog.getByTestId('import-replay-details').waitFor();
  const rival=await page.request.post(api+importPath,{data:{document_json:contender.document}});
  assert(rival.ok(),'A separate confirmation must win after the first preview');
  const rivalBytes=await readFile(contender.disk);
  const [rejected]=await Promise.all([page.waitForResponse(r=>r.url()===api+importPath&&r.request().method()==='POST'),confirm.click()]);
  assert(rejected.status()===409,'Expected the real backend to reject overwriting the winning import');
  await dialog.getByTestId('import-error').filter({hasText:'导入不会覆盖现有战局或磁盘存档'}).waitFor();
  assert(await selected()===earlier.id,'Failed confirmation changed the open archive');
  const retainedBeforeClose=!!await readTicket();
  const repeatWasEnabled=await confirm.isEnabled();
  await dialog.getByRole('button',{name:'取消',exact:true}).click();
  await open();
  if(baseline) {
    await receipt.waitFor();
    assert(retainedBeforeClose && repeatWasEnabled && !checks.length,
      'Baseline did not resurrect a rejected import as unconfirmed');
    process.stdout.write(JSON.stringify({engine,status:409,rejectedTicketRetained:true,staleConfirmEnabled:true,reopenedAsUnknown:true}));
  } else {
    assert((await rejected.json()).detail.code==='import_target_exists','Missing the confirmation conflict code');
    assert(!retainedBeforeClose && !repeatWasEnabled && !await receipt.count() && !await readTicket(),
      'A completed refusal left a pending receipt or a stale confirmation');
    await choose('incomplete.json','{"format":');
    await dialog.getByTestId('import-error').filter({hasText:'无法读取 JSON'}).waitFor();
    assert(await confirm.isDisabled() && writes.length===2,'Malformed JSON reached the backend');
    await choose('valid.json',fallback.document);
    await dialog.getByTestId('import-replay-details').waitFor();
    await confirm.click();
    await dialog.waitFor({state:'hidden'});
    await page.waitForFunction(expected=>localStorage.getItem('gentactix-session')===expected,fallback.id);

    // Losing a reply after the backend commits is different from a refusal.
    // Preserve that marker while the user closes and reopens the dialog.
    await open();
    await choose('unconfirmed.json',unconfirmed.document);
    await dialog.getByTestId('import-replay-details').waitFor();
    let committed;
    await page.route(api+importPath,async route=>{
      const response=await route.fetch();
      committed=response.status();
      await route.abort('connectionreset');
    },{times:1});
    await confirm.click();
    await dialog.getByTestId('import-error').filter({hasText:'未收到本次导入的确认'}).waitFor();
    assert(committed===200 && JSON.parse(await readTicket()).session_id===unconfirmed.id,
      'The missing acknowledgement must retain its successful commit marker');
    await dialog.getByRole('button',{name:'关闭',exact:true}).click();
    await open();
    await receipt.click();
    await dialog.waitFor({state:'hidden'});
    await page.waitForFunction(expected=>localStorage.getItem('gentactix-session')===expected,unconfirmed.id);
    await page.waitForFunction(address=>sessionStorage.getItem('gentactix-fixed-import:'+address)===null,api);

    assert((await readFile(earlier.disk)).equals(earlierBytes) && (await readFile(contender.disk)).equals(rivalBytes),
      'The retry changed another checkpoint');
    const rows=await (await page.request.get(api+'/api/sessions')).json();
    assert(!errors.length && checks.length===1 && checks[0].includes(unconfirmed.id) &&
      writes.filter(path=>path===importPath).length===3 && rows.sessions.length===4,
      'The browser retried automatically or created an extra archive');
    process.stdout.write(JSON.stringify({engine,status:409,rejectedTicketCleared:true,staleConfirmDisabled:true,malformedLocalOnly:true,
      alternateBackupRestored:true,otherCheckpointsUnchanged:true,lostReceiptRecoveredReadOnly:true,
      receiptReads:checks.length,pageErrors:errors}));
  }
} finally { await browser.close(); }
