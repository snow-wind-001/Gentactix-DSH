import {createHash,randomBytes} from 'node:crypto';
import {readFileSync} from 'node:fs';
import path from 'node:path';

// Substitute real progress from a different read-only archive. No runtime
// execution is enabled, and only private fixture registrations are replaced.
export async function verifyProgressSessionBinding(page,{id,identity,api,origin,evidence,browserName,writes,errors}) {
  const assert=(ok,detail)=>{if(!ok)throw Error(detail);};
  const address=api+'/api/sessions/'+id;
  const file=path.join(evidence,'sessions',id+'.json');
  const digest=()=>createHash('sha256').update(readFileSync(file)).digest('hex');
  const original=digest(), initialWrites=writes.length;
  const backup=await (await page.request.get(address+'/export')).json();
  const other=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:randomBytes(16).toString('hex'),
    battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
  assert(other.ok(),'Cannot open private foreign fixed archive');
  const {session_id:sid}=await other.json();
  const foreign=await (await page.request.get(api+'/api/sessions/'+sid+'/progress')).json();
  assert(foreign.active===false && foreign.archive_identity.instance!==identity.instance,'Unexpected foreign progress');
  const attached=page.getByTestId('map-workbench');
  const saved=page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
  const replaced=page.getByTestId('archive-was-replaced');
  const down=page.getByTestId('operation-status-offline');
  const tab=page.getByRole('tab',{name:/已保存战局/});
  const row=page.locator('[data-session-id="'+id+'"]');
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const progressPath=new URL(address+'/progress').pathname;
  const matches=check=>url=>url.origin===api && url.pathname===progressPath && url.searchParams.get('check')===check;
  const reply=(route,body)=>route.fulfill({status:200,json:body,headers:{'access-control-allow-origin':origin}});
  const oneProgress=async (check,body)=>{
    const isStatus=matches(check);
    const handler=async route=>{
      if(route.request().method()!=='GET') return route.continue();
      await page.unroute(isStatus,handler);
      return reply(route,body);
    };
    await page.route(isStatus,handler);
  };
  const open=async()=>{
    await tab.click();
    await row.getByRole('button',{name:/打开战局/}).press('Enter');
    await saved.waitFor();
  };
  await oneProgress(null,foreign);
  assert(foreign.session_id===sid,'The status endpoint did not bind to its archive');
  await down.waitFor();
  assert(await attached.isVisible() && await saved.isVisible() && await pointer()===id && !await replaced.count(),
    'Foreign status retired the current archive');
  await down.waitFor({state:'hidden'});
  const {session_id:_,...legacy}=foreign;
  const proof=page.waitForResponse(r=>{
    const url=new URL(r.url());
    return url.origin+url.pathname===address+'/history-position' &&
      url.searchParams.get('expected_archive_instance')===identity.instance && r.request().method()==='GET' && r.ok();
  });
  await oneProgress(null,legacy);
  assert((await (await proof).json()).archive_identity.instance===identity.instance,'Legacy fallback did not consult the correct archive');
  await down.waitFor();
  assert(await saved.isVisible() && await pointer()===id && digest()===original,'Legacy status overwrote an independent reader');
  await page.screenshot({path:path.join(evidence,browserName+'-foreign-status-ignored.png')});
  await down.waitFor({state:'hidden'});

  // Deliver the other source's status during an explicit read-only deletion check.
  await page.getByTestId('top-controls').press('Enter');
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).press('Enter');
  await tab.click();
  await row.getByRole('button',{name:'删除战局 '+id,exact:true}).press('Enter');
  const guard=url=>url.origin===api && url.pathname===new URL(address).pathname;
  const intercepted=async route=>{
    if(route.request().method()!=='DELETE')return route.continue();
    await page.unroute(guard,intercepted);
    return route.fulfill({status:503,json:{detail:'Isolated deletion receipt unavailable'},headers:{'access-control-allow-origin':origin}});
  };
  await page.route(guard,intercepted);
  const dialog=page.getByRole('dialog',{name:'删除已保存战局'});
  await dialog.getByRole('button',{name:'确认删除',exact:true}).press('Enter');
  const check=dialog.getByRole('button',{name:'核对删除结果',exact:true});
  await check.waitFor();
  await oneProgress('deletion',foreign);
  await check.press('Enter');
  await dialog.getByRole('alert').filter({hasText:'暂时无法核对删除结果'}).waitFor();
  assert(await pointer()===id && await row.isVisible(),'An unrelated check retired the stored archive');
  await oneProgress('deletion',{...foreign,session_id:id});
  await check.press('Enter');
  await dialog.getByRole('alert').filter({hasText:'暂时无法核对删除结果'}).waitFor();
  assert(await pointer()===id && await row.isVisible(),'A same-ID response with the wrong registration retired the stored archive');
  await check.press('Enter');
  await dialog.getByRole('status').filter({hasText:'原存档目前仍在'}).waitFor();
  await dialog.getByRole('button',{name:'取消',exact:true}).press('Enter');
  await open();

  const isStatus=matches(null);
  let release, seen;
  const gate=new Promise(resolve=>{release=resolve;});
  const paused=new Promise(resolve=>{seen=resolve;});
  const hold=async route=>{
    if(route.request().method()!=='GET')return route.continue();
    seen();
    await gate;
    await route.continue().catch(()=>{});
  };
  await page.route(isStatus,hold);
  await paused;
  let next;
  try {
    assert(digest()===original && (await page.request.delete(address)).ok(),'Cannot remove the isolated original');
    assert((await page.request.post(api+'/api/sessions/import',{data:{export:backup}})).ok(),'Cannot register replacement');
    next=(await (await page.request.get(address)).json()).archive_identity;
    assert(next.instance!==identity.instance && next.dataset_hash===identity.dataset_hash,'Invalid replacement fixture');
  } finally {release();}
  await replaced.waitFor();
  await page.unroute(isStatus,hold);
  await open();
  assert(writes.length===initialWrites+1 && !errors.length,'Checks submitted an extra write or caused a page exception: '+JSON.stringify(errors));
  return {identity:next,foreignStatusIgnored:true,legacyStatusVerifiedReadOnly:true,foreignDeleteStatusIgnored:true,
    sameIdForeignDeleteStatusIgnored:true,
    genuineReplacementDetected:true,manualOpenRecovered:true,deleteRequests:1,pageErrors:errors};
}
