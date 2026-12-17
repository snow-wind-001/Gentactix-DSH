import {randomBytes,createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import path from 'node:path';

// Use only copies of a private fixed-source backup. The route can misdeliver
// preview responses or change the confirmation bytes, with no external host.
export async function verifyImportPreviewBinding(page,{id,identity,api,origin,evidence,browserName,writes,errors}) {
  const assert=(ok,detail)=>{if(!ok) throw Error(detail);};
  const file=sid=>path.join(evidence,'sessions',sid+'.json');
  const hash=sid=>createHash('sha256').update(readFileSync(file(sid))).digest('hex');
  const original=hash(id);
  const backend=api+'/api/sessions/import';
  const pre=backend+'/preview';
  const existing=await page.request.get(api+'/api/sessions/'+id+'/export');
  assert(existing.ok(),'Cannot create private fixture copies');
  const originalExport=await existing.json();
  function fixture(name){
    const sid=randomBytes(6).toString('hex');
    return {sid,raw:JSON.stringify({...originalExport,session:{...originalExport.session,id:sid,scenario_input:name}}),name};
  }
  const A=fixture('课堂备份甲'), B=fixture('课堂备份乙');
  const descriptor=async entry=>{
    const response=await page.request.post(pre,{data:{document_json:entry.raw,preview_request_id:randomBytes(16).toString('hex')}});
    assert(response.ok(),'Server could not describe a valid fixture');
    return response.json();
  };
  const foreign=await descriptor(B);
  assert(foreign.session_id===B.sid && !foreign.conflict,'Wrong-preview fixture is not importable');
  const countCommits=()=>writes.filter(url=>url==='/api/sessions/import').length;
  const snapshots=async()=>{
    const response=await page.request.get(api+'/api/sessions');
    assert(response.ok(),'Could not read the isolated library');
    return (await response.json()).sessions.map(row=>row.session_id);
  };
  const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
  const input=dialog.getByLabel('战局 JSON 文件',{exact:true});
  const summary=dialog.getByTestId('import-preview');
  const confirm=dialog.getByTestId('import-confirm');
  const error=dialog.getByTestId('import-error');
  const retry=dialog.getByTestId('import-preview-retry');
  await page.getByTestId('top-controls').press('Enter');
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导入战局',exact:true}).press('Enter');
  await dialog.waitFor();
  const select=(entry,name=entry.sid+'.json')=>input.setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(entry.raw)});
  const countPreviews=()=>writes.filter(url=>url==='/api/sessions/import/preview').length;
  await page.evaluate(()=>{
    const properties=['text','arrayBuffer'];
    const descriptors=Object.fromEntries(properties.map(name=>[name,Object.getOwnPropertyDescriptor(File.prototype,name)]));
    const probe={rejected:false,release:null,restore:()=>{
      for(const name of properties) {
        if(descriptors[name]) Object.defineProperty(File.prototype,name,descriptors[name]);
        else delete File.prototype[name];
      }
    }};
    window.__qaLocalImportRead=probe;
    for(const name of properties) {
      const original=File.prototype[name];
      File.prototype[name]=function(){
        if(this.name==='retry-local-backup.json' && !probe.rejected){
          probe.rejected=true;
          return Promise.reject(new DOMException('Test file became temporarily unreadable','NotReadableError'));
        }
        if(this.name==='slow-local-backup.json'){
          return original.call(this).then(raw=>new Promise(resolve=>{probe.release=()=>resolve(raw);}));
        }
        return original.call(this);
      };
    }
  });
  const localPreviewStart=countPreviews();
  await select(A,'retry-local-backup.json');
  await error.waitFor();
  const canSelectSameFile=await input.inputValue()==='' && (await error.innerText()).includes('重新选择');
  assert(canSelectSameFile && await confirm.isDisabled() && countPreviews()===localPreviewStart,
    'Local read failure did not allow selecting the same file again without uploading');
  await select(A,'retry-local-backup.json');
  await summary.getByRole('heading',{name:A.name,exact:true}).waitFor();
  assert(countPreviews()===localPreviewStart+1 && await confirm.isEnabled(), 'The same file could not be explicitly reselected');

  await select(B,'slow-local-backup.json');
  await page.waitForFunction(()=>!!window.__qaLocalImportRead.release);
  const stopRead=dialog.getByRole('button',{name:'停止等待读取',exact:true});
  await stopRead.waitFor();
  await stopRead.press('Enter');
  await error.getByText('已停止等待读取本机文件，可重新选择备份。',{exact:true}).waitFor();
  await page.evaluate(async()=>{
    const probe=window.__qaLocalImportRead;
    probe.release();
    probe.restore();
    delete window.__qaLocalImportRead;
    await new Promise(requestAnimationFrame);
  });
  assert(await input.inputValue()==='' && await input.evaluate(el=>document.activeElement===el) &&
    await confirm.isDisabled() && !await summary.count() && countPreviews()===localPreviewStart+1 && countCommits()===0,
    'A stopped local read uploaded bytes, restored a stale preview, or lost access to file selection');
  const reply=(route,data)=>route.fulfill({status:200,json:data,headers:{'access-control-allow-origin':origin}});
  await page.route(pre,route=>reply(route,foreign),{times:1});
  await select(A);
  const mismatch=/校验结果与当前文件不一致/;
  await error.getByText(mismatch).waitFor();
  assert(!await summary.count() && await confirm.isDisabled() && countCommits()===0,'An unrelated preview was confirmable');
  await page.route(pre,route=>{
    const sent=route.request().postDataJSON();
    return reply(route,{...foreign,preview_binding:{...foreign.preview_binding,request_id:sent.preview_request_id}});
  },{times:1});
  await retry.press('Enter');
  await error.getByText(mismatch).waitFor();
  assert(await confirm.isDisabled() && countCommits()===0,'Matching request ID hid a different file identity');

  await select(B);
  await summary.getByRole('heading',{name:B.name,exact:true}).waitFor();
  assert(!await error.count() && await confirm.isEnabled(),'Changing the selected file did not clear the stale preview');
  const unconfirmed=await snapshots();
  assert(!unconfirmed.includes(A.sid) && !unconfirmed.includes(B.sid),'Preview unexpectedly created an archive');
  await page.route(backend,route=>{
    const body=route.request().postDataJSON();
    assert(Array.isArray(body.expected_preview_fingerprints),'Confirmation did not carry the verified file fingerprint');
    return route.continue({postData:JSON.stringify({...body,document_json:body.document_json+' '})});
  },{times:1});
  await confirm.press('Enter');
  await error.getByText(/请重新校验当前文件/).waitFor();
  assert(await confirm.isDisabled() && !await summary.count() && !(await snapshots()).includes(B.sid),
    'The backend saved different bytes or the UI still offered confirm');
  await page.screenshot({path:path.join(evidence,browserName+'-preview-declined.png')});
  await retry.press('Enter');
  await summary.getByRole('heading',{name:B.name,exact:true}).waitFor();
  await confirm.press('Enter');
  await dialog.waitFor({state:'hidden'});
  await page.waitForFunction(sid=>localStorage.getItem('gentactix-session')===sid,B.sid);
  const opened=await (await page.request.get(api+'/api/sessions/'+B.sid)).json();
  assert(opened.archive_identity.dataset_hash===identity.dataset_hash && opened.archive_identity.instance!==identity.instance &&
    countCommits()===2 && !(await snapshots()).includes(A.sid) && original===hash(id) && !errors.length,
    'The explicit retry did not restore the correct single copy without touching the original');
  return {id:B.sid,identity:opened.archive_identity,foreignPreviewBlocked:true,mismatchedConfirmationBlocked:true,
    localReadRecovery:{sameFileReselected:true,stoppedReadNotSent:true,focusRestored:true},
    exactRetryRestored:true,commits:countCommits(),originalUnchanged:true,pageErrors:errors};
}
