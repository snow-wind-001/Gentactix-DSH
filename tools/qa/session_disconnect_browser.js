async (page, frontend) => {
  // Run against the development build. No session or model service is contacted.
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(frontend)) throw Error('Use a loopback Vite server origin');
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.route('**/*', route => {
    const target = route.request().url();
    return target.startsWith(frontend+'/') && !target.startsWith(frontend+'/api/') ? route.continue() : route.abort();
  });
  await page.addInitScript(() => {
    const state = () => document.querySelector('#app').__vue_app__?._instance?.setupState;
    const ready = {phase:'ready', reason:'', canRestart:false};
    const fixture = window.disconnectTest = {state, ready, writes:[], pending:[]};
    window.gentactix = {
      backendUrl:location.origin, backendStatus:async () => ready,
      onBackendState:listener => {fixture.notify = listener; return () => {};}
    };
    const nativeFetch = window.fetch.bind(window);
    window.fetch = async (address, options = {}) => {
      const path = new URL(address,location.href).pathname;
      if (!path.startsWith('/api/')) return nativeFetch(address, options);
      const reply = (value, status=200) => new Response(JSON.stringify(value),{status});
      if (options.method === 'GET') {
        if (path === '/api/health') return reply({status:'ok',runtime:{enabled:false}});
        if (path === '/api/battles') return reply({battles:[]});
        if (path === '/api/sessions') return reply({sessions:[]});
        if (path.endsWith('/progress')) return reply({active:false});
        return reply({});
      }
      fixture.writes.push(path);
      if (path === '/api/sessions' && fixture.stage === 'missing') return reply({});
      if (path === '/api/sessions' && ['init','foreign'].includes(fixture.stage)) return reply({session_id:'aaaa00000001'});
      if (path.endsWith('/init') && fixture.stage === 'foreign') return reply({
        session_id:'bbbb00000002', scenario:'其他窗口', war_state:{}, time_step:'1', turn_count:0,
        adjudication:{enabled:false}, rag:{enabled:false}, integrity:{}, review:{}, history:[], chat_messages:[], notices:[]
      });
      if (path === '/api/sessions' || (path.endsWith('/init') && fixture.stage === 'init')) {
        // Deliberately let the response arrive even after the signal is aborted.
        return new Promise(resolve => fixture.pending.push({
          signal:options.signal,
          release:() => resolve(path.endsWith('/init') ? reply({detail:'过期响应'},502) : reply({session_id:'aaaa00000002'}))
        }));
      }
      return reply({detail:'unexpected request'},409);
    };
  });
  const cases = [];
  for (const stage of ['create','init','missing','foreign','timeout']) {
    await page.goto(frontend);
    await page.waitForFunction(() => {
      const app = window.disconnectTest?.state();
      return app?.health?.status === 'ok' && !app.desktopBlocked && !app.healthChecking;
    },null,{timeout:10000});
    await page.evaluate(stage => {
      const f = window.disconnectTest, app = f.state();
      f.stage = stage;
      app.opts.scenario = '测试课堂工作区';
      f.work = app.init();
    },stage);
    if (stage === 'missing' || stage === 'foreign') {
      const result = await page.evaluate(async () => {
        const f = window.disconnectTest, app = f.state();
        await f.work;
        return {busy:app.busy, error:app.error, sid:app.sessionId, screen:app.screen, writes:f.writes, applied:!!app.snap};
      });
      const passed = !result.applied && !!result.error && !result.busy && result.sid === '' &&
        result.screen === 'launch' && result.writes.length === (stage === 'missing' ? 1 : 2);
      cases.push({stage, result, passed});
      continue;
    }
    await page.waitForFunction(() => window.disconnectTest.pending.length === 1,null,{timeout:4000});
    if (stage === 'timeout') {
      await page.waitForFunction(() => !window.disconnectTest.state().busy,null,{timeout:35000});
    } else {
      await page.evaluate(() => window.disconnectTest.notify({phase:'offline',reason:'exited',canRestart:true}));
      await page.getByTestId('desktop-backend-recovery').waitFor({timeout:3000});
    }
    const offline = await page.evaluate(() => {
      const f = window.disconnectTest, app = f.state();
      return {aborted:!!f.pending[0].signal?.aborted, busy:app.busy, sid:app.sessionId};
    });
    if (stage !== 'timeout') await page.evaluate(() => window.disconnectTest.notify(window.disconnectTest.ready));
    const reconnected = await page.waitForFunction(() => !window.disconnectTest.state().desktopBlocked,null,
      {timeout:2000}).then(() => true, () => false);
    const late = await page.evaluate(async () => {
      const f = window.disconnectTest, app = f.state();
      const before = app.busy, warning = app.error;
      app.busy = '新窗口的读取请求';
      app.error = '新窗口状态';
      f.pending[0].release();
      await f.work;
      return {before, warning, busy:app.busy, error:app.error, sid:app.sessionId, screen:app.screen, writes:f.writes};
    });
    const passed = offline.aborted && !offline.busy && !offline.sid && reconnected &&
      !late.before && late.warning.includes('不会自动重试') && late.busy === '新窗口的读取请求' && late.error === '新窗口状态' && !late.sid &&
      late.screen === 'launch' && late.writes.length === (stage === 'init' ? 2 : 1);
    cases.push({stage, offline, reconnected, late, passed});
  }
  return {cases, errors, passed:cases.every(item=>item.passed) && !errors.length};
}
