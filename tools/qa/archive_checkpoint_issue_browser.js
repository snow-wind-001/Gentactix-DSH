// Keep this browser and its isolated API running for all three phases.
async page => {
  const api = 'http://127.0.0.1:18805';
  const assert = (ok,message) => { if (!ok) throw Error(message); };
  assert(await page.evaluate(()=>new URLSearchParams(location.search).get('backend'))===api,'Use the dedicated fixture');
  const health = await (await page.request.get(api+'/api/health')).json();
  assert(health.status==='ok' && health.runtime?.enabled===false && !health.harness_started,'Use an isolated fixed reader');
  await page.setViewportSize({width:390,height:844});
  await page.route(/(?:arcgisonline[.]com|tile[.]opentopomap[.]org)/,r=>r.abort());
  const errors=[],writes=[],navigations=[];
  page.on('pageerror', e=>errors.push(e.message));
  page.on('request', r=>{
    if (r.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(r.method())) writes.push(r.url());
  });
  page.on('framenavigated', f=>{if(f===page.mainFrame()) navigations.push(f.url());});
  const recent=page.getByRole('tab',{name:/已保存战局/});
  const refresh=page.getByRole('button',{name:'刷新存档列表',exact:true});
  const issues=page.getByTestId('archive-checkpoint-issues');
  const feedback=page.getByTestId('manual-open-feedback');
  const entry=page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
  const row=id=>page.locator('[data-session-id="'+id+'"]');
  const open=id=>row(id).getByRole('button',{name:/打开战局/}).click();
  const selected=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));
  async function seed(){
    const launch=await page.evaluate(()=>crypto.randomUUID().replaceAll('-',''));
    const response=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:launch,
      battle:'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',source_version:'1.2.4'}});
    assert(response.ok(),'Fixture could not launch');
    const {session_id:id,archive_identity:identity}=await response.json();
    assert((await page.request.post(api+'/api/sessions/'+id+'/next',{data:{expected_turn:0}})).ok(),'Fixture did not advance');
    return {id,identity};
  }
  let result;
  const state=await page.evaluate(()=>window.__qaCheckpointIssue||null);
  if(!state){
    const bad=await seed(), good=await seed();
    await recent.click();
    await refresh.click();
    await row(bad.id).waitFor();
    await row(good.id).waitFor();
    await page.evaluate(value=>{window.__qaCheckpointIssue=value;},{bad,good,pid:health.build.pid,stage:'damage'});
    result={stage:'damage',id:bad.id,healthy:good.id,pid:health.build.pid};
  }else{
    const {bad,good,pid,stage}=state;
    assert(pid===health.build.pid,'Backend restarted');
    if(stage==='damage'){
      await open(bad.id);
      await feedback.getByText(/原文件仍在/).waitFor();
      await issues.locator('summary').click();
      await issues.getByText(new RegExp(bad.id+'[.]json.*完整性')).waitFor();
      assert(await row(bad.id).count()===0 && await row(good.id).isVisible(),'Failed checkpoint not isolated');
      assert(!await page.getByTestId('archive-storage-unavailable').isVisible(),'Whole store was marked unavailable');
      await open(good.id);
      await entry.waitFor();
      assert(await selected()===good.id,'Healthy checkpoint did not open at the saved entry');
      await page.getByTestId('top-controls').click();
      await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'想定管理',exact:true}).click();
      await recent.click();
      await issues.waitFor();
      await page.evaluate(()=>{window.__qaCheckpointIssue.stage='restore';});
      result={stage:'restore',id:bad.id,healthy:good.id,healthyEntry:2,pid};
    }else{
      assert(stage==='restore','Unexpected phase');
      await refresh.click();
      await issues.waitFor({state:'hidden'});
      await row(bad.id).waitFor();
      assert(await selected()===good.id,'Refresh took control of the current selection');
      const snapshot=await (await page.request.get(api+'/api/sessions/'+bad.id)).json();
      assert(snapshot.archive_identity?.instance===bad.identity.instance && snapshot.turn_count===1,
        'Not the original saved registration and entry');
      await open(bad.id);
      await entry.waitFor();
      assert(await selected()===bad.id,'Recovered archive could not be opened');
      result={stage:'complete',id:bad.id,entry:2,sameRegistration:true,pid};
    }
  }
  assert(!errors.length && !writes.length && !navigations.length,'Browser raised an error, wrote, or reloaded');
  return {...result,errors,writes:writes.length,mainFrameNavigations:navigations.length};
}
