// Drive a genuine export and round trip in a private Electron profile.
import {createRequire} from 'node:module';

async function checkExport(page,action){
  const api=await page.evaluate(()=>window.gentactix?.backendUrl);
  const assert=(condition,message)=>{if(!condition)throw Error(message);};
  assert(page.url().startsWith('file://') && /^http:\/\/127\.0\.0\.1:\d+$/.test(api || ''),
    'Use the isolated desktop, not a browser or remote app');
  assert(!action.packaged || new URL(page.url()).pathname.endsWith('/resources/app.asar/dist/index.html'),
    'The packaged renderer did not load from app.asar');
  const path=api+'/api/sessions/'+action.id;
  const health=await(await page.request.get(api+'/api/health')).json();
  assert(health.runtime?.enabled===false && !health.harness_started,'Expected source-only QA runtime');
  const errors=[],writes=[],archiveRequests=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{
    if(r.method()==='GET' && r.url().split('?')[0]===path+'/export') archiveRequests.push(r.url());
    if(r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method()))
      writes.push([r.method(),new URL(r.url()).pathname]);
  });
  const terminal=page.getByRole('button',{name:'固定史料已读完',exact:true});
  if(action.phase==='import'){
    await page.reload({waitUntil:'domcontentloaded'});
    const launcher=page.getByRole('navigation',{name:'应用菜单'});
    await launcher.getByRole('button',{name:'导入战局',exact:true}).click();
    const dlg=page.getByRole('dialog',{name:'导入已保存战局'});
    await dlg.getByLabel('战局 JSON 文件',{exact:true}).and(page.locator('input:enabled')).waitFor();
    // Both processes share the test profile's disk. Give Electron the file
    // path directly rather than buffering 29 MB through the CLI transport.
    const cdp=await page.context().newCDPSession(page);
    const {root}=await cdp.send('DOM.getDocument');
    const {nodeId}=await cdp.send('DOM.querySelector',{
      nodeId:root.nodeId,selector:'dialog.import-dialog[open] label > input[type=file]'
    });
    assert(nodeId,'Could not identify the native-saved file input');
    const [reply]=await Promise.all([
      page.waitForResponse(r=>r.url()===api+'/api/sessions/import/preview',{timeout:30000}),
      cdp.send('DOM.setFileInputFiles',{nodeId,files:[action.source]})
    ]);
    await cdp.detach();
    assert(reply.ok(),'Saved file preview could not be parsed');
    const details=dlg.getByTestId('import-replay-details');
    await details.waitFor();
    const detail=await details.innerText();
    assert(detail.includes('第 67 条 / 共 67 条') && detail.includes(action.version) &&
      (await dlg.getByTestId('import-preview').innerText()).includes(action.id) &&
      (await page.request.get(path)).status()===404,
      'The visible preview did not match the saved archive or committed it early');
    const confirmed=page.waitForResponse(r=>r.url()===api+'/api/sessions/import',{timeout:40000});
    await dlg.getByTestId('import-confirm').click();
    assert((await confirmed).ok(),'Native-saved archive could not be restored');
    await terminal.waitFor({timeout:25000});
    const record=await(await page.request.get(path)).json();
    assert(record.turn_count===66 && record.archive_identity.dataset_hash===action.digest &&
      record.archive_identity.instance!==action.instance && await terminal.isDisabled(),
      'Restoring the saved file changed its archive position or reused the old registration');
    assert(JSON.stringify(writes)===JSON.stringify([['POST','/api/sessions/import/preview'],['POST','/api/sessions/import']]) &&
      !errors.length,'Unexpected writes or page exception during round trip');
    return {entry:67,version:action.version,writes:2,pageErrors:errors};
  }
  await terminal.waitFor();
  assert(await terminal.isDisabled(),'The completed reader still allows advances');
  const menu=page.getByRole('navigation',{name:'工作台菜单'});
  const showMenu=async()=>{if(!await menu.isVisible()) await page.getByTestId('top-controls').click();};
  if(action.phase==='reject-expanded'){
    await showMenu();
    await menu.getByRole('button',{name:'导入战局',exact:true}).click();
    const dlg=page.getByRole('dialog',{name:'导入已保存战局'});
    await dlg.getByLabel('战局 JSON 文件',{exact:true}).and(page.locator('input:enabled')).waitFor();
    const cdp=await page.context().newCDPSession(page);
    const {root}=await cdp.send('DOM.getDocument');
    const {nodeId}=await cdp.send('DOM.querySelector',{
      nodeId:root.nodeId,selector:'dialog.import-dialog[open] label > input[type=file]'
    });
    assert(nodeId,'Could not identify the native file input');
    try { await cdp.send('DOM.setFileInputFiles',{nodeId,files:[action.source]}); }
    finally { await cdp.detach(); }
    await dlg.getByTestId('import-error').filter({hasText:'文件超过 64 MiB'}).waitFor();
    assert((await dlg.getByTestId('import-error').innerText()).includes('导出紧凑史料存档') &&
      await dlg.getByTestId('import-confirm').isDisabled() && !writes.length && !errors.length,
      'Desktop did not reject the large external-tool file before upload');
    await dlg.getByRole('button',{name:'取消',exact:true}).click();
    await terminal.waitFor();
    return {rejectedBeforeUpload:true,compactAlternativeShown:true,writes:0,pageErrors:errors};
  }
  if(action.phase==='export' || action.phase==='expanded-cut'){
    const expanded=action.expanded || action.phase==='expanded-cut';
    const button=menu.getByRole('button',{name:expanded?'展开 JSON（外部工具）':'导出紧凑史料存档',exact:true});
    const waitResponse=()=>page.waitForResponse(r=>r.request().method()==='GET' &&
      r.url().split('?')[0]===path+'/export' &&
      new URL(r.url()).searchParams.get('compact')===(expanded?null:'true'),{timeout:35000});
    const progress=page.getByTestId('archive-export-progress');
    const feedback=page.getByTestId('archive-export-feedback');
    const control=api+'/__qa/export-hold/'+action.id;
    const hold=action.phase==='expanded-cut';
    await showMenu();
    if(hold) assert((await page.request.post(control)).ok(),'Could not hold the expanded transfer');
    try {
      const replied=waitResponse();
      await button.click();
      const response=await replied;
      const digest=await response.headerValue('x-gentactix-archive-sha256');
      const bytes=Number(await response.headerValue('content-length'));
      assert(response.ok() && /^[a-f0-9]{64}$/.test(digest || '') && bytes>(expanded?64:20)*1024*1024 &&
        !writes.length && !errors.length,'Export response was invalid or wrote to the archive');
      if(hold){
        await progress.getByTestId('archive-export-bytes').filter({hasText:'已接收 2 MiB'}).waitFor();
        if(action.disconnect){
          const cut=await page.request.delete(control+'?disconnect=true');
          assert(cut.ok() && (await cut.json()).released,'Could not disconnect the held body');
          await feedback.filter({hasText:'下载中断，未保存文件'}).waitFor({timeout:15000});
        }else{
          await progress.getByTestId('archive-export-cancel').press('Enter');
          await feedback.filter({hasText:'已取消导出，未保存下载文件'}).waitFor();
          await page.waitForFunction(()=>document.activeElement===document.querySelector('[data-testid=top-controls]'));
        }
        await progress.waitFor({state:'hidden'});
        assert(archiveRequests.length===1 && !writes.length && !errors.length,
          'Cancellation or network loss retried the export, mutated the archive or broke the page');
        return {digest,bytes,receivedMiB:2,keyboardCancel:!action.disconnect,exportRequests:archiveRequests.length,
          writes:0,pageErrors:errors};
      }
      await progress.waitFor({state:'hidden',timeout:45000});
      assert(!await feedback.filter({hasText:'导出失败'}).isVisible(),
        'Renderer could not finish the export: '+(await feedback.allTextContents()).join(' '));
      if(expanded){
        const notice=page.getByTestId('archive-export-notice');
        await notice.filter({hasText:'超过 64 MiB'}).waitFor();
        assert((await notice.innerText()).includes('导出紧凑史料存档'),'Expanded export did not explain the compact alternative');
      }
      assert(archiveRequests.length===1,'The renderer retried the export or made an extra request');
      return {digest,bytes,writes:0,pageErrors:errors};
    } finally { if(hold) await page.request.delete(control); }
  }
  const state=await(await page.request.get(path)).json();
  assert(action.phase==='saved' && state.turn_count===66 && state.archive_identity.dataset_hash===action.digest &&
    !writes.length && !errors.length,'Cold read did not preserve the restored archive');
  return {entry:67,writes:0,pageErrors:errors};
}

async function main(){
  const [playwrightPath, port, input]=process.argv.slice(2);
  const {chromium}=createRequire(import.meta.url)(playwrightPath);
  // Keep Electron's own download destination. The CDP testing default
  // otherwise writes the file into Playwright's artifacts directory.
  const browser=await chromium.connectOverCDP('http://127.0.0.1:'+port,{noDefaults:true});
  try {
    const page=browser.contexts().flatMap(context=>context.pages()).find(tab=>tab.url().startsWith('file://'));
    if(!page) throw Error('Source Electron reader window was not found');
    const action=JSON.parse(input);
    if(action.phase==='close'){
      await page.evaluate(()=>{setTimeout(()=>window.close(),500);});
      return {};
    }
    return await checkExport(page,action);
  } finally {
    await browser.close();
  }
}

main().then(result=>console.log(JSON.stringify(result)),error=>{
  console.error(error);
  process.exitCode=1;
});
