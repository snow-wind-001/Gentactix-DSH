import {createHash,randomBytes} from 'node:crypto';
import {readFileSync} from 'node:fs';
import path from 'node:path';

// Only advancing a sealed, read-only teaching archive is exercised.
export async function verifyAdvanceResponseBinding(page,{id,identity,api,origin,evidence,browserName,writes,errors}) {
  const assert=(ok,detail)=>{if(!ok) throw Error(detail);};
  const address=api+'/api/sessions/'+id;
  const nextPath=new URL(address).pathname+'/next';
  const source=await (await page.request.get(address+'/export')).json();
  const copy=randomBytes(6).toString('hex');
  source.session.id=copy;
  const duplicate=await page.request.post(api+'/api/sessions/import',{data:{export:source}});
  assert(duplicate.ok(),'Cannot register a fixed test copy');
  const material=await page.request.post(api+'/api/sessions/'+copy+'/next',{data:{expected_turn:0}});
  const second=await material.json();
  assert(material.ok() && second.turn_count===1 && second.archive_identity.dataset_hash===identity.dataset_hash,
    'Cannot obtain an actual second reading frame');
  const uncommitted={...second,session_id:id,archive_identity:identity};
  const file=path.join(evidence,'sessions',id+'.json');
  const digest=()=>createHash('sha256').update(readFileSync(file)).digest('hex');
  const original=digest();
  const shown=n=>page.locator('.workspace-clock').getByText('史料事件 '+n,{exact:true});
  const advance=page.getByRole('button',{name:'推进下一史料事件',exact:true});
  const alert=text=>page.getByRole('alert').filter({hasText:text});
  const count=()=>writes.filter(url=>url===nextPath).length;
  const matches=url=>url.origin===api && url.pathname===nextPath;
  async function pressAdvance(){
    await page.waitForFunction(()=>{
      const button=document.querySelector('.workspace-quick-actions .advance-button');
      return button && !button.disabled;
    });
    await advance.press('Enter');
  }
  async function substitute(content){
    const handler=async route=>{
      if(route.request().method()!=='POST')return route.continue();
      await page.unroute(matches,handler);
      return route.fulfill({status:200,json:content,headers:{'access-control-allow-origin':origin}});
    };
    await page.route(matches,handler);
  }
  for(const reply of [uncommitted,{...uncommitted,archive_advance_request_id:randomBytes(16).toString('hex')}]){
    await substitute(reply);
    await pressAdvance();
    await alert('目前仍保存于第 1 条。没有自动重试').waitFor();
    assert(await shown(1).isVisible() && !await shown(2).count() && digest()===original,
      'A mismatched page receipt replaced the known saved position');
  }
  assert(count()===2,'Read-only reconciliation replayed the advance');
  await page.screenshot({path:path.join(evidence,browserName+'-saved-position-retained.png')});
  const [committed] = await Promise.all([
    page.waitForResponse(r=>matches(new URL(r.url())) && r.request().method()==='POST'),pressAdvance(),
  ]);
  const saved=await committed.json();
  assert(committed.ok() && /^[a-f0-9]{32}$/.test(saved.archive_advance_request_id) &&
    saved.archive_advance_request_id===committed.request().postDataJSON().archive_advance_request_id,
    'The real receipt did not identify its request');
  await shown(2).waitFor();
  const secondDigest=digest();
  assert(secondDigest!==original && count()===3,'Genuine second frame did not commit exactly once');

  const legacy=async route=>{
    if(route.request().method()!=='POST')return route.continue();
    await page.unroute(matches,legacy);
    const real=await route.fetch();
    const {archive_advance_request_id:verified,...body}=await real.json();
    assert(real.ok() && verified,'Could not obtain the real next frame for the legacy case');
    await route.fulfill({status:200,json:body,headers:{'access-control-allow-origin':origin}});
  };
  await page.route(matches,legacy);
  await pressAdvance();
  await alert('已同步到存档第 3 条。没有自动重试翻页。').waitFor();
  await shown(3).waitFor();
  const onDisk=await (await page.request.get(address)).json();
  assert(onDisk.turn_count===2 && !onDisk.archive_advance_request_id && digest()!==secondDigest && count()===4 && !errors.length,
    'Legacy reconciliation repeated a write, persisted the request identifier, or did not recover');
  return {falseReceiptsRejected:2,matchingReceiptAccepted:true,legacyReceiptRecoveredReadOnly:true,
    advancesRequested:4,advancesCommitted:2,entry:3,pageErrors:errors};
}
