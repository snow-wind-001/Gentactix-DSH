// Download and restore the same private 67-entry fixed archive in each engine.
import {closeSync, createReadStream, ftruncateSync, openSync, readFileSync, readSync, statSync, writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';

const hash = filename=>createHash('sha256').update(readFileSync(filename)).digest('hex');
const assert = (ok, message) => { if (!ok) throw Error(message); };
async function fileHash(filename) {
  const digest = createHash('sha256');
  for await (const block of createReadStream(filename)) digest.update(block);
  return digest.digest('hex');
}

export async function transferFixedArchive(page, fixture, scope) {
  const {api,origin,evidence,browserName,writes,errors,expanded=false,interrupt=false} = scope;
  const archive = api+'/api/sessions/'+fixture.id;
  const terminal = page.getByRole('button',{name:'固定史料已读完',exact:true});
  const checkpoint = path.join(evidence,'sessions',fixture.id+'.json');
  const storage = ()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const read = ()=>page.evaluate(async endpoint=>{
    const response = await fetch(endpoint,{cache:'no-store'});
    if(!response.ok) throw Error('Archive read returned '+response.status);
    const record = await response.json();
    return {turn_count:record.turn_count,historySourceOnly:record.settings?.history_source_only,
      archive_progress:record.archive_progress,archive_identity:record.archive_identity,hasAfsim:!!record.afsim};
  },archive);
  const terminalMatches = async()=>{
    await terminal.waitFor();
    const state = await read();
    assert(await storage()===fixture.id && await terminal.isDisabled() && state.turn_count===66 &&
      state.historySourceOnly && state.archive_progress.total===67 && !state.hasAfsim,
      'The browser did not restore the isolated completed reader');
    return state;
  };
  await page.evaluate(id=>localStorage.setItem('gentactix-session',id),fixture.id);
  await page.reload();
  const initial = await terminalMatches();
  const identity = initial.archive_identity;
  assert(identity.instance===fixture.instance && hash(checkpoint)===fixture.digest,
    'The seeded test archive does not match the checkpoint');

  const menu = page.getByRole('navigation',{name:'工作台菜单'});
  const exportButton = menu.getByRole('button',{name:expanded?'展开 JSON（外部工具）':'导出紧凑史料存档',exact:true});
  if(!await exportButton.isVisible()) await page.getByTestId('top-controls').click();
  const exportUrl = url=>url.origin===api && url.pathname===new URL(archive+'/export').pathname &&
    url.searchParams.get('compact')===(expanded?null:'true');
  const isExport = r=>r.request().method()==='GET' && exportUrl(new URL(r.url()));
  let downloadEvents = 0;
  page.on('download',()=>{downloadEvents++;});
  const control = api+'/__qa/export-hold/'+fixture.id;
  const withPartialBody = async(check)=>{
    assert((await page.request.post(control)).ok(),'Could not hold the selected fixed archive');
    try {
      const [partial] = await Promise.all([
        page.waitForResponse(isExport), exportButton.click(),
      ]);
      const declaredBytes = Number(await partial.headerValue('content-length'));
      const digest = await partial.headerValue('x-gentactix-archive-sha256');
      assert(partial.ok() && (expanded ? declaredBytes>64*1024*1024 : declaredBytes>20*1024*1024) &&
        /^[a-f0-9]{64}$/.test(digest || ''),'The held request did not start a real checksummed download');
      const progress = page.getByTestId('archive-export-bytes');
      await progress.filter({hasText:'已接收 2 MiB'}).waitFor();
      return await check({declaredBytes,received:await progress.innerText(),digest});
    } finally { await page.request.delete(control); }
  };
  let interrupted, cancelledAfterData;
  if(interrupt) {
    interrupted = await withPartialBody(async body=>{
      const cut = await page.request.delete(control+'?disconnect=true');
      assert(cut.ok() && (await cut.json()).released,'The server did not cut the held response');
      const feedback = page.getByTestId('archive-export-feedback');
      await feedback.waitFor({timeout:10000});
      await page.getByTestId('archive-export-progress').waitFor({state:'hidden'});
      const message = await feedback.innerText();
      assert(await feedback.getAttribute('role')==='alert' && message==='导出失败：下载中断，未保存文件。请重试。' &&
        downloadEvents===0 && !writes.length && !errors.length && hash(checkpoint)===fixture.digest,
        'The broken download appeared successful, changed the archive or left the interface busy');
      assert((await terminalMatches()).archive_identity.instance===identity.instance,
        'The interrupted transfer changed the open reader');
      return {...body,message,downloadEvents:0,checkpointUnchanged:true};
    });
    if(!await exportButton.isVisible()) await page.getByTestId('top-controls').click();
  }
  if(expanded && interrupt) {
    cancelledAfterData = await withPartialBody(async body=>{
      const cancel = page.getByTestId('archive-export-cancel');
      const feedback = page.getByTestId('archive-export-feedback');
      await cancel.focus();
      await cancel.press('Enter');
      await feedback.filter({hasText:'已取消导出，未保存下载文件。'}).waitFor();
      await page.getByTestId('archive-export-progress').waitFor({state:'hidden'});
      await page.waitForFunction(()=>document.activeElement===document.querySelector('[data-testid=top-controls]'));
      assert(await feedback.getAttribute('role')==='status' && downloadEvents===0 &&
        !writes.length && !errors.length && hash(checkpoint)===fixture.digest,
        'Keyboard cancellation mid-body did not leave the fixed reader and export ready');
      return {...body,downloadEvents:0,focusReturned:true};
    });
    if(!await exportButton.isVisible()) await page.getByTestId('top-controls').click();
  } else if(expanded) {
    // Hold the first request before forwarding it. Cancel through the real
    // reader and release interception before the real, full download.
    let release;
    const hold = new Promise(resolve=>{release=resolve;});
    await page.route(exportUrl,async route=>{
      await hold;
      await route.abort().catch(()=>{});
    },{times:1});
    try {
      const sent = page.waitForRequest(r=>r.method()==='GET' && exportUrl(new URL(r.url())));
      await exportButton.click();
      await sent;
      await page.getByTestId('archive-export-cancel').click();
      await page.getByTestId('archive-export-progress').waitFor({state:'hidden'});
      assert(downloadEvents===0 && !writes.length && hash(checkpoint)===fixture.digest,
        'Cancel changed the checkpoint or created a browser download');
    } finally { release(); }
    if(!await exportButton.isVisible()) await page.getByTestId('top-controls').click();
  }
  const started = Date.now();
  let firstResponseMs;
  const [response,download] = await Promise.all([
    page.waitForResponse(isExport,{timeout:65000})
      .then(reply=>{firstResponseMs=Date.now()-started;return reply;}),
    page.waitForEvent('download',{timeout:expanded?95000:25000}),
    exportButton.click(),
  ]);
  const digest = await response.headerValue('x-gentactix-archive-sha256');
  const bytes = Number(await response.headerValue('content-length'));
  assert(response.ok() && /^[a-f0-9]{64}$/.test(digest || '') &&
    (expanded ? bytes>64*1024*1024 : bytes>20*1024*1024 && bytes<64*1024*1024),
    'The export did not return a portable 67-entry archive');
  assert(download.suggestedFilename().endsWith(expanded?'_T66.json':'_compact.json') && !await download.failure(),
    'The real browser download did not complete');
  const downloaded = path.join(evidence,browserName+(expanded?'-reader-expanded.json':'-reader-backup.json'));
  await download.saveAs(downloaded);
  const downloadMs = Date.now()-started;
  assert(downloadEvents===1 && statSync(downloaded).size===bytes && await fileHash(downloaded)===digest &&
    !writes.length && hash(checkpoint)===fixture.digest, 'Downloading changed the archive or wrote incorrect bytes');
  if(interrupted) {
    assert(bytes===interrupted.declaredBytes && digest===interrupted.digest &&
      !await page.getByTestId('archive-export-feedback').count(),
      'The manual retry did not clear the failure or produce the same file');
    await terminalMatches();
    if(!expanded) return {id:fixture.id,identity,entry:67,bytes,digest,downloadMs,firstResponseMs,interrupted,
      downloadEvents,manualRetryVerified:true,writes:[...writes],pageErrors:[...errors]};
    assert(bytes===cancelledAfterData.declaredBytes && digest===cancelledAfterData.digest,
      'Cancelling a partly received expanded archive changed the eventual download');
  }

  const launchMenu = page.getByRole('navigation',{name:'应用菜单'});
  const dialog = page.getByRole('dialog',{name:'导入已保存战局'});
  const importButton = dialog.getByTestId('import-confirm');
  if(expanded) {
    const notice = page.getByTestId('archive-export-notice');
    await notice.filter({hasText:'超过 64 MiB'}).waitFor();
    assert((await notice.innerText()).includes('导出紧凑史料存档'),'Expanded export does not explain which backup can be re-imported');
    const handle = openSync(downloaded,'r');
    try {
      const head = Buffer.alloc(256);
      const tail = Buffer.alloc(256);
      readSync(handle,head,0,head.length,0);
      readSync(handle,tail,0,tail.length,bytes-tail.length);
      assert(/"format": "gentactix-session-v1"/.test(head.toString('utf8')) && tail.toString('utf8').trimEnd().endsWith('}'),
        'The complete file is not an expanded v1 archive');
    } finally { closeSync(handle); }
    if(!await menu.isVisible()) await page.getByTestId('top-controls').click();
    await menu.getByRole('button',{name:'导入战局',exact:true}).click();
    await dialog.getByLabel('战局 JSON 文件',{exact:true}).setInputFiles(downloaded);
    await dialog.getByTestId('import-error').filter({hasText:'文件超过 64 MiB'}).waitFor();
    assert(await importButton.isDisabled() && !writes.length && !errors.length &&
      hash(checkpoint)===fixture.digest,'Expanded archive was uploaded or changed the source archive');
    await dialog.getByRole('button',{name:'取消',exact:true}).click();
    await terminalMatches();
    return {id:fixture.id,identity,entry:67,bytes,digest,downloadMs,firstResponseMs,expandedVersion:'v1',
      ...(interrupted ? {interrupted,cancelledAfterData,downloadEvents,manualRetryVerified:true} : {cancelledBeforeResponseWithoutFile:true}),
      oversizedRejectedBeforeUpload:true,compactAlternativeShown:true,suggestedFilename:download.suggestedFilename(),
      writes:[...writes],pageErrors:[...errors]};
  }
  const previewEndpoint = api+'/api/sessions/import/preview';
  const filePicker = dialog.getByLabel('战局 JSON 文件',{exact:true});
  const temporaryFailure = { retryOffered:false };
  const preview = async(source, failOnce=false)=>{
    await source.getByRole('button',{name:'导入战局',exact:true}).click();
    const submitPreview=action=>Promise.all([
      page.waitForResponse(r=>r.request().method()==='POST' && r.url()===previewEndpoint),action(),
    ]).then(([reply])=>reply);
    if(failOnce) {
      await filePicker.evaluate(input=>input.addEventListener('change',()=>{
        input.dataset.testFileSelections=String(Number(input.dataset.testFileSelections||0)+1);
      }));
      await page.route(previewEndpoint,route=>route.fulfill({status:503,json:{detail:'Isolated QA import validation unavailable'},
        headers:{'access-control-allow-origin':origin}}),{times:1});
      const rejected = await submitPreview(()=>filePicker.setInputFiles(downloaded));
      assert(rejected.status()===503,'Did not reproduce a temporary preview service failure');
      const alert = dialog.getByTestId('import-error');
      await alert.waitFor();
      temporaryFailure.message=await alert.innerText();
      const retry = dialog.getByRole('button',{name:'重试校验当前文件',exact:true});
      temporaryFailure.retryOffered=await retry.isVisible();
      assert(temporaryFailure.retryOffered && temporaryFailure.message.includes('暂时无法校验文件') &&
        await importButton.isDisabled() && !await dialog.getByTestId('import-replay-details').isVisible(),
        'A temporary failure disabled retry, enabled commit, or reused stale preview details');
      const recovered = await submitPreview(()=>retry.press('Enter'));
      assert(recovered.ok() && await filePicker.getAttribute('data-test-file-selections')==='1',
        'Retry did not validate the original file choice');
      await page.waitForFunction(()=>document.activeElement?.getAttribute('data-testid')==='import-confirm');
      temporaryFailure.keptSelection=true;
      temporaryFailure.focusedConfirmation=true;
    } else {
      const reply=await submitPreview(()=>filePicker.setInputFiles(downloaded));
      assert(reply.ok(),'Portable archive preview could not read the saved file');
    }
    const details = dialog.getByTestId('import-replay-details');
    await details.waitFor();
    const shown = await details.innerText();
    assert(shown.includes('第 67 条 / 共 67 条') && shown.includes(initial.archive_progress.version),
      'The visible import preview lost the saved position or version');
  };
  if(!await menu.isVisible()) await page.getByTestId('top-controls').click();
  await preview(menu);
  await dialog.getByRole('alert').filter({hasText:'该 ID 已存在'}).waitFor();
  assert(await importButton.isDisabled() && hash(checkpoint)===fixture.digest,
    'The duplicate preview overwrote the original sealed reader');
  await dialog.getByRole('button',{name:'取消',exact:true}).click();
  await dialog.waitFor({state:'hidden'});

  // Only remove this engine's own isolated seeded copy once the download is verified.
  const guard = new URLSearchParams({expected_archive_instance:identity.instance,expected_dataset_hash:identity.dataset_hash});
  assert((await page.request.delete(archive+'?'+guard)).ok(),'Could not clear the private copy for the restore');
  await page.goto(origin+'/?backend='+encodeURIComponent(api));
  await preview(launchMenu,true);
  const absent = await page.evaluate(async endpoint=>(await fetch(endpoint,{cache:'no-store'})).status,archive);
  assert(absent===404,'Preview unexpectedly saved the archive');
  const [commit] = await Promise.all([
    page.waitForResponse(r=>r.request().method()==='POST' && r.url()===api+'/api/sessions/import'),
    importButton.click(),
  ]);
  assert(commit.ok(),'Could not restore the browser-saved archive');
  const imported = await terminalMatches();
  assert(imported.archive_identity.dataset_hash===identity.dataset_hash &&
    imported.archive_identity.instance!==identity.instance && imported.archive_progress.version===initial.archive_progress.version,
    'The imported archive position, edition or registration is incorrect');
  const newCheckpoint = hash(checkpoint);
  const oversized = path.join(evidence,browserName+'-over-limit.json');
  const descriptor = openSync(oversized,'wx');
  try { ftruncateSync(descriptor,64*1024*1024+1); }
  finally { closeSync(descriptor); }
  const invalid = path.join(evidence,browserName+'-invalid.json');
  writeFileSync(invalid,'{"format":',{flag:'wx'});
  if(!await menu.isVisible()) await page.getByTestId('top-controls').click();
  await menu.getByRole('button',{name:'导入战局',exact:true}).click();
  const input = dialog.getByLabel('战局 JSON 文件',{exact:true});
  const error = dialog.getByTestId('import-error');
  for(const [file,message] of [[oversized,'文件超过 64 MiB'],[invalid,'无法读取 JSON']]){
    await input.setInputFiles(file);
    await error.filter({hasText:message}).waitFor();
    assert(await importButton.isDisabled() && !await dialog.getByTestId('import-preview-retry').isVisible() &&
      hash(checkpoint)===newCheckpoint,
      'An invalid file changed or could overwrite the restored archive');
  }
  await dialog.getByRole('button',{name:'取消',exact:true}).click();
  await dialog.waitFor({state:'hidden'});
  await terminalMatches();
  const expectedWrites = [...Array(3).fill('/api/sessions/import/preview'),'/api/sessions/import'];
  assert(JSON.stringify(writes)===JSON.stringify(expectedWrites) && !errors.length,'Unexpected write or browser exception');
  return {id:fixture.id,identity:imported.archive_identity,entry:67,bytes,digest,duplicateBlocked:true,
    downloadMs,firstResponseMs,importedWithoutOverwriting:true,oversizedRejectedBeforeUpload:true,invalidJsonRejectedBeforeUpload:true,
    suggestedFilename:download.suggestedFilename(),temporaryFailure,writes:[...writes],pageErrors:[...errors]};
}
