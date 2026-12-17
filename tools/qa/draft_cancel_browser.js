async (page, {front, backend, image}) => {
  if (![front,backend].every(u=>/^http:\/\/127\.0\.0\.1:\d+$/.test(u))) throw Error('Local fixture only');
  page.setDefaultTimeout(7000);
  const errors=[], requests=[], posts=[];
  page.on('pageerror',e=>errors.push(e.message.slice(0,120)));
  page.on('request',r=>{
    if (r.url().startsWith(backend+'/api/') && r.method()==='POST') {
      posts.push(r.url().slice(backend.length));
      if (r.url().endsWith('/build')) requests.push(r.postDataJSON().operation_id);
    }
  });
  await page.route('**/*', route=>{
    const u=route.request().url();
    if (u.startsWith(front+'/') || u.startsWith(backend+'/api/scenarios/')) return route.continue();
    return route.abort();
  });
  await page.goto(front+'/index.html?backend='+encodeURIComponent(backend));
  await page.evaluate(async ()=>{
    const path='/src/components/LaunchScreen.vue';
    const vue=(await (await fetch(path)).text()).match(/from "([^"]*\/vue\.js\?[^"]+)"/)[1];
    const {createApp,h,reactive,nextTick}=await import(vue);
    const {default:Launch}=await import(path);
    const {api}=await import('/src/api.ts');
    const root=document.createElement('div');
    document.body.replaceChildren(root);
    const fields=reactive({battles:[],catalogState:'ready',health:{status:'ok',runtime:{enabled:false}},
      healthChecking:false,busy:'',error:'',canResume:false,canCancelSession:false,
      sessionListLoading:false,recentSessions:[],openingSaved:false,manualOpenFeedback:null});
    api.scenarioBasis=async ()=>({basis:{scope:'空白草稿',units:[],unknowns:[]},
      configuration:{teams:{red:[],blue:[]}},preview_world:{red_units:[],blue_units:[]}});
    api.historicalScenarioBasis=async ()=>{throw Error('本例仅校验空白草稿');};
    const starts=[];
    const app=createApp({render:()=>h(Launch,{...fields,onBusy:value=>{fields.busy=value;},onStart:()=>starts.push(1)})});
    app.mount(root);
    const state=app._instance.subTree.component.setupState;
    state.missions=[{id:'QA',battle:'空白草稿',combined_rules:{},time_step:'1小时',name:'空白草稿'}];
    state.draft.battle='空白草稿';
    state.productMode='synthetic';state.syntheticBasis='representative';state.phase='configure';
    window.testDraft={state,starts,fields,api};
    await nextTick();
  });
  const start=page.getByTestId('launch-start');
  const generate=page.getByTestId('generate-scenario');
  await generate.waitFor();
  const rounds=[];
  for (let i=0;i<2;i++) {
    const response=page.waitForResponse(r=>r.url()===backend+'/api/scenarios/build' && r.request().method()==='POST');
    await start.click();
    const cancel=page.getByRole('button',{name:'取消想定操作',exact:true});
    await cancel.waitFor();
    for (let j=0;j<60 && !requests[i];j++) await page.waitForTimeout(25);
    const id=requests[i];
    const prefix=backend+'/api/scenarios/operations/'+id;
    const progress=await (await page.request.get(prefix+'/progress')).json();
    if (!id || progress.progress?.operation_id!==id) throw Error('Operation ID mismatch');
    await cancel.evaluate(b=>{ b.click(); b.click(); });
    await page.waitForTimeout(150);
    const waiting=await page.locator('.window-footer button').first().evaluate(b=>b.disabled && /取消中/.test(b.textContent)
      && !document.querySelector('.history-next-hint') && document.body.textContent.includes('不会自动启动'));
    if (!i) await page.screenshot({path:image});
    const end=await response;
    const detail=(await end.json()).detail;
    await page.waitForFunction(()=>!window.testDraft.fields.busy && !window.testDraft.state.starting);
    const recovered=await start.isEnabled() && await generate.isEnabled();
    const cancelCount=posts.filter(p=>p==='/api/scenarios/operations/'+id+'/cancel').length;
    const visible=await page.locator('[data-testid=synthetic-setup] [role=alert]').filter({hasText:'已取消'}).isVisible();
    const stopped=await page.getByTestId('draft-stopped').isVisible();
    if (!i) await page.screenshot({path:image.replace('waiting.png','stopped.png')});
    rounds.push({waiting,status:end.status(),cancelCount,recovered,visible,stopped,
      passed:waiting && recovered && visible && stopped && cancelCount===1 && end.status()===409 && detail.includes('已取消')});
  }
  // A late successful reply may arrive just after the user pressed Cancel.
  // Only synthesize a completed preparation. Never create a real session.
  const late=await page.evaluate(async ()=>{
    const {state,starts}=window.testDraft;
    let done;
    const promise=new Promise(resolve=>{done=resolve;});
    state.composer.prepare=async ()=>{
      state.composer.$emit('busy','正在读取草稿');
      await promise;
      state.composer.$emit('busy','');
      state.customValid=true;state.configurationDraftId='1'.repeat(32);
      return true;
    };
    state.composer.cancel=async ()=>false;
    const task=state.start();
    await new Promise(resolve=>setTimeout(resolve,25));
    document.querySelector('.window-footer button').click();
    done();await task;
    return {starts:starts.length,stopped:state.launchIssue.includes('停止')};
  });
  return {rounds,late,unique:new Set(requests).size,pageErrors:errors,
    passed:rounds.every(r=>r.passed) && !errors.length && new Set(requests).size===2 && !late.starts && late.stopped};
}
