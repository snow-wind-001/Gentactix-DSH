import {randomBytes,createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import path from 'node:path';

export async function verifyMissingSessionIdentity(page,{id,api,origin,evidence,browserName,writes,errors}) {
  const assert=(ok,message)=>{if(!ok)throw Error(message);};
  const before=writes.length;
  const file=path.join(evidence,'sessions',id+'.json');
  const digest=()=>createHash('sha256').update(readFileSync(file)).digest('hex');
  const originally=digest();
  const address=api+'/api/sessions/'+id;
  const other=randomBytes(6).toString('hex');
  const missing=await page.request.get(api+'/api/sessions/'+other);
  const foreign=await missing.json();
  assert(missing.status()===404 && foreign.detail.code==='saved_session_missing','The other archive is not a genuine missing record');
  const legacy={detail:{code:foreign.detail.code,message:foreign.detail.message}};
  const workbench=page.getByTestId('map-workbench');
  const startup=page.getByRole('alert').filter({hasText:'已保留存档标识'});
  const pointer=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  const saved=page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
  const row=page.locator('[data-session-id="'+id+'"]');
  const tab=page.getByRole('tab',{name:/已保存战局/});
  const exactPath=new URL(address).pathname;
  const bindOnce=async(predicate,method,status,data)=>{
    let claimed=false;
    const handler=async route=>{
      if(claimed || route.request().method()!==method)return route.continue();
      claimed=true;
      try { await route.fulfill({status,json:data,headers:{'access-control-allow-origin':origin}}); }
      finally { await page.unroute(predicate,handler); }
    };
    await page.route(predicate,handler);
  };
  const received=page.waitForResponse(r=>r.ok() && r.url()===address+'/progress' && r.request().method()==='GET');
  await (await received).finished();
  const startURL=page.url();
  // Tear down the old document before arming the cold-restore fault. An
  // outstanding read from the live workbench must not use up the reply.
  await page.goto('about:blank');
  await bindOnce(url=>url.origin===api && url.pathname===exactPath && !url.search,'GET',404,foreign);
  const [injected]=await Promise.all([
    page.waitForResponse(r=>r.url()===address && r.request().method()==='GET'),
    page.goto(startURL,{waitUntil:'domcontentloaded'}),
  ]);
  assert(injected.status()===404 && (await injected.json()).detail.session_id===other,
    'The cold workspace did not receive the injected missing reply for the other archive');
  await startup.waitFor();
  assert(await pointer()===id && !await workbench.isVisible(),'Foreign missing reply discarded the cold selection');
  await startup.getByRole('button',{name:'重新连接',exact:true}).press('Enter');
  await saved.waitFor();

  const history=page.getByTestId('history-replay');
  if(!await history.isVisible()) await page.getByTestId('analysis-tab-history').press('Enter');
  await history.getByText('查找史料条目',{exact:true}).press('Enter');
  const result=history.getByRole('button',{name:'查看第 5 条史料',exact:true});
  await bindOnce(url=>url.origin===api && url.pathname===exactPath+'/history-events/4','GET',404,legacy);
  await result.press('Enter');
  await history.getByText('暂时无法核对当前史料条目。请重新选择条目。',{exact:true}).waitFor();
  assert(await pointer()===id && await saved.isVisible(),'A legacy missing response for another archive retired the reader');
  await result.press('Enter');
  await page.getByTestId('archival-preview-heading').getByText('只读预览 · 第 5 条',{exact:true}).waitFor();

  await page.getByTestId('top-controls').press('Enter');
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).press('Enter');
  await tab.click();
  await row.getByRole('button',{name:'删除战局 '+id,exact:true}).press('Enter');
  const dialog=page.getByRole('dialog',{name:'删除已保存战局'});
  await bindOnce(url=>url.origin===api && url.pathname===exactPath,'DELETE',404,foreign);
  await dialog.getByRole('button',{name:'确认删除',exact:true}).press('Enter');
  const check=dialog.getByRole('button',{name:'核对删除结果',exact:true});
  await check.waitFor();
  await bindOnce(url=>url.origin===api && url.pathname===exactPath+'/progress' && url.searchParams.get('check')==='deletion',
    'GET',404,foreign);
  await check.press('Enter');
  await dialog.getByRole('alert').filter({hasText:'暂时无法核对删除结果'}).waitFor();
  assert(await pointer()===id && await row.isVisible(),'A foreign missing reply cleared the undeleted archive');
  await page.screenshot({path:path.join(evidence,browserName+'-unconfirmed-check.png')});
  await check.press('Enter');
  await dialog.getByRole('status').filter({hasText:'原存档目前仍在'}).waitFor();
  await dialog.getByRole('button',{name:'取消',exact:true}).press('Enter');
  await row.getByRole('button',{name:/打开战局/}).press('Enter');
  await saved.waitFor();
  assert(await pointer()===id && digest()===originally && !errors.length &&
    JSON.stringify(writes.slice(before))===JSON.stringify([exactPath]),'Read-only recovery modified the archive or resent deletion');
  return {coldForeignResponseDelivered:true,coldSelectionRetained:true,legacyForeignPreviewRetained:true,foreignDeleteRejected:true,
    foreignStatusRejected:true,authenticStatusRecovered:true,deleteRequests:1,checkpointUnchanged:true,pageErrors:errors};
}
