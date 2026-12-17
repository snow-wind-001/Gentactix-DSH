// Used by the installed desktop lifecycle probe with its own managed backend.
async (page, expected = null) => {
  const assert = (ok,message) => { if (!ok) throw Error(message); };
  const api = await page.evaluate(()=>window.gentactix?.backendUrl);
  assert(page.url().startsWith('file://') && /^http:\/\/127\.0\.0\.1:\d+$/.test(api || ''),'Use a native isolated desktop');
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.build?.launch_id && !health.harness_started && health.runtime?.enabled===false,
    'Use the managed fixed-reader backend');
  const writes = [], errors = [];
  const previewPath = api+'/api/sessions/import/preview';
  let previews = 0;
  page.on('request', r=>{
    if (r.url()===previewPath && r.method()==='POST') { previews++; return; }
    if (r.url().startsWith(api+'/api/sessions') && !['GET','OPTIONS'].includes(r.method())) writes.push(r);
  });
  page.on('pageerror', e=>errors.push(e.message));
  const entry = page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
  const pointer = () => page.evaluate(()=>localStorage.getItem('gentactix-session'));
  if (expected) {
    await entry.waitFor();
    const saved=await page.request.get(api+'/api/sessions/'+expected.id);
    assert(saved.ok() && (await saved.json()).archive_identity.instance===expected.instance &&
      await pointer()===expected.id && !previews && !writes.length && !errors.length,
      'Cold restore changed the imported archive or sent a POST');
    return {entry:2,sameInstance:true,writes:0,pageErrors:errors};
  }
  const launch = await page.evaluate(()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),
    b=>b.toString(16).padStart(2,'0')).join(''));
  const fixture=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:launch,
    battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
  assert(fixture.ok(),'Frozen backend did not create a fixed archive');
  const {session_id:id} = await fixture.json(), path=api+'/api/sessions/'+id;
  assert((await page.request.post(path+'/next',{data:{expected_turn:0}})).ok(),'Fixture did not reach entry two');
  const response=await page.request.get(path+'/export?compact=true');
  assert(response.ok() && (await page.request.delete(path)).ok(),'Could not prepare portable archive');
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
  const dialog = page.getByRole('dialog',{name:'导入已保存战局'});
  const file = dialog.getByLabel('战局 JSON 文件',{exact:true}).and(page.locator('input:enabled'));
  await file.waitFor();
  await file.evaluate((input,raw)=>{
    const selection=new DataTransfer();
    selection.items.add(new File([raw],'desktop-reader-fixture.json',{type:'application/json'}));
    input.files=selection.files; input.dispatchEvent(new Event('change',{bubbles:true}));
  },await response.text());
  await dialog.getByTestId('import-preview').waitFor();
  const importPath=api+'/api/sessions/import';
  let arrived, release, finished;
  const committed=new Promise(resolve=>{arrived=resolve;});
  const latch=new Promise(resolve=>{release=resolve;});
  const done=new Promise(resolve=>{finished=resolve;});
  await page.route(importPath,async route=>{
    try {
      const result=await route.fetch();
      arrived(result.ok()?await result.json():null);
      await latch;
      await route.fulfill({response:result});
    } catch {arrived(null);}
    finally {finished();}
  },{times:1});
  try {
    await dialog.getByTestId('import-confirm').click();
    const receipt=await committed;
    assert(receipt?.session_id===id && receipt.turn_count===1,'Desktop import did not durably commit entry 2');
    await dialog.getByTestId('import-stop-wait').click();
    const token=writes.find(r=>r.url()===importPath)?.postDataJSON()?.import_request_id;
    assert(token,'Missing original import ticket');
    const lookup=page.waitForResponse(r=>r.url()===`${importPath}/receipts/${id}/${token}` && r.request().method()==='GET');
    await dialog.getByTestId('import-check-receipt').click();
    const receiptRead=await lookup;
    assert(receiptRead.ok() && (await receiptRead.json()).receipt.archive_identity.instance===receipt.archive_identity.instance,
      'Desktop did not read the durable receipt for the original registration');
    await dialog.waitFor({state:'hidden'});
    await entry.waitFor();
    await page.waitForFunction(value=>localStorage.getItem('gentactix-session')===value,id);
    assert(previews===1 && writes.length===1 && writes[0].url()===importPath && !errors.length,
      'Expected one preview and one import without browser errors, observed '+JSON.stringify({previews,
        writes:writes.map(r=>r.url().slice(api.length)),errors}));
    return {id,instance:receipt.archive_identity.instance,entry:2,readOnlyReceipt:true,
      previewPosts:previews,importPosts:writes.length,pageErrors:errors};
  } finally {release(); await done;}
}
