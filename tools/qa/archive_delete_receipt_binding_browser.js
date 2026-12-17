import {randomBytes,createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import path from 'node:path';

// Exercise the private fixed archive drawer, not editable or simulated orders.
export async function verifyDeleteReceiptBinding(page,{id,api,origin,evidence,browserName,writes,errors}) {
  const assert=(ok,detail)=>{if(!ok) throw Error(detail);};
  const file=sid=>path.join(evidence,'sessions',sid+'.json');
  const digest=sid=>createHash('sha256').update(readFileSync(file(sid))).digest('hex');
  const original=digest(id);
  const target=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:randomBytes(16).toString('hex'),
    battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
  assert(target.ok(),'Cannot register the temporary fixed archive');
  const {session_id:sid,archive_identity:targetIdentity}=await target.json();
  const address=api+'/api/sessions/'+sid;
  const targetDigest=digest(sid);
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const countDeletes=()=>writes.filter(value=>value===new URL(address).pathname).length;
  const workbench=page.getByTestId('map-workbench');
  const tab=page.getByRole('tab',{name:/已保存战局/});
  const row=reader=>page.locator('[data-session-id="'+reader+'"]');
  const enabled=control=>control.and(page.locator('button:enabled'));
  const launch=async()=>{
    await page.getByTestId('top-controls').press('Enter');
    // Keyboard press does not wait for a disabled button to become actionable.
    // Opening a saved record can still be checking its actual backend status.
    await enabled(page.getByRole('navigation',{name:'工作台菜单'})
      .getByRole('button',{name:'想定管理',exact:true})).press('Enter');
    await tab.click();
  };
  const open=async reader=>{
    await enabled(row(reader).getByRole('button',{name:/打开战局/})).press('Enter');
    await workbench.waitFor();
    await page.waitForFunction(reader=>localStorage.getItem('gentactix-session')===reader,reader);
  };
  await launch();
  await open(sid);
  await launch();
  const remove=row(sid).getByRole('button',{name:'删除战局 '+sid,exact:true});
  const dialog=page.getByRole('dialog',{name:'删除已保存战局'});
  const confirm=dialog.getByRole('button',{name:'确认删除',exact:true});
  const check=dialog.getByRole('button',{name:'核对删除结果',exact:true});
  const status=dialog.locator('[data-delete-notice]');
  const matches=url=>url.origin===api && url.pathname===new URL(address).pathname;
  await remove.press('Enter');
  const inject=async mode=>{
    const handler=async route=>{
      if(route.request().method()!=='DELETE') return route.continue();
      await page.unroute(matches,handler);
      const requestId=new URL(route.request().url()).searchParams.get('delete_request_id');
      const proof=mode==='legacy' ? {} : {delete_request_id:mode==='stale' ? randomBytes(16).toString('hex') : requestId,
        deleted_archive_identity:mode==='replacement' ? {...targetIdentity,instance:randomBytes(16).toString('hex')} : targetIdentity};
      return route.fulfill({status:200,json:{ok:true,session_id:sid,audit_retained:true,...proof},
        headers:{'access-control-allow-origin':origin}});
    };
    await page.route(matches,handler);
  };

  for(const mode of ['stale','replacement','legacy']){
    await inject(mode);
    await confirm.press('Enter');
    await check.waitFor();
    assert(await pointer()===sid && digest(sid)===targetDigest && await row(sid).isVisible(),
      'An unbound response hid the archive, cleared its selection, or wrote to the target');
    const earlier=countDeletes();
    await check.press('Enter');
    await status.getByText('原存档目前仍在。如仍需删除，请再次确认。',{exact:true}).waitFor();
    assert(countDeletes()===earlier && await confirm.isEnabled(),'Read-only check resubmitted deletion');
  }
  await page.screenshot({path:path.join(evidence,browserName+'-not-deleted.png')});
  const [confirmed]=await Promise.all([page.waitForResponse(r=>matches(new URL(r.url())) && r.request().method()==='DELETE'),
    confirm.press('Enter')]);
  const answer=await confirmed.json();
  assert(confirmed.ok() && answer.delete_request_id===new URL(confirmed.url()).searchParams.get('delete_request_id') &&
    answer.deleted_archive_identity.instance===targetIdentity.instance,'Real success did not identify the operation and record');
  await dialog.waitFor({state:'hidden'});
  await row(sid).waitFor({state:'detached'});
  assert((await page.request.get(address)).status()===404 && countDeletes()===4,'Explicit deletion did not remove exactly its target');
  await open(id);
  assert(original===digest(id) && !errors.length,'An unrelated archive changed or a page error occurred');
  return {unboundReceiptsRejected:3,readOnlyChecks:3,deleteRequests:4,explicitDeletionConfirmed:true,
    independentArchiveUnchanged:true,pageErrors:errors};
}
