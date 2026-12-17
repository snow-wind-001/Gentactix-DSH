import {readFileSync, writeFileSync} from 'node:fs';
import {createHash,randomBytes} from 'node:crypto';
import path from 'node:path';

// Misdelivered downloads use complete, valid backend exports and matching
// checksums. No model, simulator, or external storage participates.
export async function verifyExportIdentity(page,{id,identity,api,origin,evidence,browserName,writes,errors}) {
  // Capture transfer phases without logging request URLs, headers or response bodies.
  const trace=[];
  let stage='prepare';
  const record=(event, detail={})=>trace.push({stage,event,ms:Math.round(performance.now()),...detail});
  const onError=error=>record('page-error',{message:error.message,stack:error.stack});
  const onFailed=request=>{
    if(request.url().startsWith(api+'/api/') && new URL(request.url()).pathname.endsWith('/export')) {
      record('export-request-failed',{method:request.method(),error:request.failure()?.errorText});
    }
  };
  page.on('pageerror',onError);
  page.on('requestfailed',onFailed);
  try {
    return await checkExportIdentity(page,{id,identity,api,origin,evidence,browserName,writes,errors,note(label){
      stage=label;
      record('start');
    },record});
  } catch (error) {
    writeFileSync(path.join(evidence,browserName+'-export-failure.json'),
      JSON.stringify({stage,message:error.message,pageErrors:errors,trace},null,2)+'\n');
    throw error;
  } finally {
    page.off('pageerror',onError);
    page.off('requestfailed',onFailed);
  }
}

async function checkExportIdentity(page,{id,identity,api,origin,evidence,browserName,writes,errors,note,record}) {
  const assert=(ok,detail)=>{if(!ok) throw Error(detail);};
  const address=api+'/api/sessions/'+id;
  const hash=value=>createHash('sha256').update(value).digest('hex');
  const checkpoint=path.join(evidence,'sessions',id+'.json');
  const before=hash(readFileSync(checkpoint)), initialWrites=writes.length;
  const foreign=await page.request.post(api+'/api/sessions/fixed-launch',{data:{
    launch_id:randomBytes(16).toString('hex'),battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4',
  }});
  assert(foreign.ok(),'Cannot register the foreign fixed archive');
  const {session_id:other,archive_identity:otherIdentity}=await foreign.json();
  assert(other!==id && otherIdentity.dataset_hash!==identity.dataset_hash,'Fixture does not represent another archive');
  const foreignPath=api+'/api/sessions/'+other;
  const digestHeader='x-gentactix-archive-sha256', identityHeader='x-gentactix-archive-identity';
  const binding=(sid,record)=>`${sid}:${record.instance}:${record.dataset_hash}`;
  const backup=async(url)=>{
    const response=await page.request.get(url);
    assert(response.ok(),'Cannot get a real portable backup');
    const bytes=await response.body();
    assert(hash(bytes)===response.headers()[digestHeader],'Fixture payload is not intact');
    return {bytes,metadata:response.headers()[identityHeader]};
  };
  const alien=await backup(foreignPath+'/export?compact=true');
  const own=await backup(address+'/export?compact=true');
  const download=page.getByRole('navigation',{name:'工作台菜单'})
    .getByRole('button',{name:'导出紧凑史料存档',exact:true});
  await page.getByTestId('top-controls').press('Enter');
  await download.waitFor();
  const feedback=page.getByTestId('archive-export-feedback');
  const received=[];
  page.on('download', event=>{received.push(event); record('download',{count:received.length});});
  const isExport=url=>url.origin===api && url.pathname===new URL(address).pathname+'/export' &&
    url.searchParams.get('compact')==='true';
  const deliver=async(bytes,metadata)=>{
    await page.route(isExport,async route=>{
      record('intercepted');
      const headers={'access-control-allow-origin':origin,'access-control-expose-headers':`${digestHeader}, ${identityHeader}`,
        [digestHeader]:hash(bytes)};
      if(metadata!==undefined) headers[identityHeader]=metadata;
      await route.fulfill({status:200,contentType:'application/json',body:bytes,headers});
    },{times:1});
  };
  const save=async tag=>{
    const [event]=await Promise.all([page.waitForEvent('download'),download.press('Enter')]);
    const file=path.join(evidence,browserName+'-'+tag+'.json');
    await event.saveAs(file);
    assert(!await event.failure(),'Browser could not save the checked export');
    return hash(readFileSync(file));
  };
  assert(alien.metadata===binding(other,otherIdentity) && own.metadata===binding(id,identity),
    'The real backend response did not bind export identity');
  const wrong=feedback.filter({hasText:'导出响应与当前档案不一致，文件未保存。'});
  const reject=async(label,bytes,metadata)=>{
    note(label);
    await deliver(bytes,metadata);
    await download.press('Enter');
    await wrong.waitFor();
    assert(!received.length && await download.isEnabled(),'Misdelivered export was saved or recovery was blocked');
  };
  await reject('foreign-header',alien.bytes,alien.metadata);
  await reject('foreign-legacy-compact',alien.bytes);
  await reject('wrong-instance',own.bytes,binding(id,{...identity,instance:otherIdentity.instance}));
  const oldExpanded=JSON.parse((await backup(foreignPath+'/export')).bytes);
  oldExpanded.session.id=id;
  await reject('foreign-legacy-expanded',Buffer.from(JSON.stringify(oldExpanded)));
  note('legacy-retry');
  await deliver(own.bytes);
  assert(await save('compatible-retry')===hash(own.bytes),'Legacy retry did not download the original archive');
  note('verified-retry');
  assert(await save('verified-retry')===hash(own.bytes),'Current retry did not download the original archive');
  assert(received.length===2,`Expected two verified downloads, saw ${received.length}`);
  assert(before===hash(readFileSync(checkpoint)),'Export recovery changed the checkpoint bytes');
  assert(initialWrites===writes.length,`Export recovery sent unexpected writes: ${JSON.stringify(writes.slice(initialWrites))}`);
  assert(!errors.length,`Export recovery saw page exceptions: ${JSON.stringify(errors)}`);
  return {misdeliveredResponsesRejected:4,legacyRetryDownloaded:true,verifiedRetryDownloaded:true,
    downloads:received.length,checkpointUnchanged:true,extraWrites:0,pageErrors:errors};
}
