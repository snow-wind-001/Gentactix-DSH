async (page, origin) => {
  // Mount the real Vite components with deferred local promises. Never call a product API.
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) throw Error('Expected loopback Vite origin');
  const errors = [];
  page.on('pageerror', error => errors.push(String(error)));
  await page.route('**/*', route => {
    const url = route.request().url();
    if (url === origin + '/qa-isolation') return route.fulfill({contentType:'text/html', body:'<!doctype html><body></body>'});
    if (!url.startsWith(origin + '/') || url.startsWith(origin + '/api/')) {
      errors.push('Unexpected network request');
      return route.abort();
    }
    return route.continue();
  });
  await page.goto(origin + '/qa-isolation');
  const results = await page.evaluate(async () => {
    const url = name => '/src/components/' + name + '.vue';
    const code = await (await fetch(url('MissionPanel'))).text();
    const vue = code.match(/from "([^"]*\/vue\.js\?[^"]+)"/)[1];
    const {createApp, reactive, h, nextTick} = await import(vue);
    const {api} = await import('/src/api.ts');
    const original = {...api};
    const tests = [];
    const assert = (value, message) => { if (!value) throw Error(message); };
    const flush = async () => { await new Promise(resolve => setTimeout(resolve, 0)); await nextTick(); };
    function deferred() {
      let resolve, reject;
      const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
      return {promise, resolve, reject};
    }
    async function test(name, component, extra, run) {
      const {default: Panel} = await import(url(component));
      const root = document.createElement('main');
      document.body.append(root);
      const busy = [], opened = [];
      const state = reactive({sessionId:'archive-A', busy:false, ...extra});
      const app = createApp({render: () => h(Panel, {...state, onBusy:v => busy.push(v), onSnapshot:v => opened.push(v)})});
      let mounted = false;
      const mount = async () => { app.mount(root); mounted = true; await flush(); };
      const unmount = () => { if (mounted) { app.unmount(); mounted = false; } };
      const find = selector => {
        const el = root.querySelector(selector);
        assert(el, 'Missing element ' + selector);
        return el;
      };
      const switchTo = async id => { state.sessionId = id; await flush(); };
      try {
        const setup = () => app._instance.subTree.component.setupState;
        await run({root, find, mount, unmount, switchTo, busy, opened, state, setup});
        tests.push({name, passed:true});
      } catch (error) {
        tests.push({name, passed:false, reason:String(error)});
      } finally { unmount(); root.remove(); Object.assign(api, original); }
    }
    const mission = {turn:1, reason:'截止回合目标未达成', ledger:[], definition:{id:'HO-fixture'}};
    for (const phase of ['before create','after create','same id restored','turn changed','unmounted','normal']) {
      await test('branch ' + phase, 'MissionPanel', {mission:{...mission}}, async ({mount, unmount, find, switchTo, busy, opened, state}) => {
        const first = deferred(), last = deferred(), calls = [];
        api.phaseCandidates = () => first.promise;
        api.objectiveBranch = (id, version) => { calls.push([id, version]); return last.promise; };
        await mount();
        find('[data-testid=continue-by-objectives]').click();
        assert(busy[0] === true, 'no start');
        if (phase === 'before create') await switchTo('archive-B');
        if (phase === 'unmounted') unmount();
        if (phase === 'turn changed') { state.mission.turn++; await flush(); }
        first.resolve({world_version:'version-A'}); await flush();
        if (phase === 'after create' || phase === 'same id restored') await switchTo('archive-B');
        if (phase === 'same id restored') await switchTo('archive-A');
        last.resolve({session_id:'copy-A'}); await flush();
        const started = ['after create','same id restored','normal'].includes(phase);
        assert(JSON.stringify(calls) === JSON.stringify(started ? [['archive-A','version-A']] : []), 'unexpected create ' + JSON.stringify(calls));
        assert(opened.length === (phase === 'normal' ? 1 : 0), 'stale copy opened');
        assert(JSON.stringify(busy) === '[true,false]', 'busy was not released exactly once');
      });
    }
    const option = {id:'doc',label:'测试条目',start:'测试日期'};
    const list = {world_version:'one',items:[option]};
    await test('switch during list request', 'PhaseContinuation', {}, async ({mount, find, switchTo}) => {
      const old = deferred();
      api.phaseCandidates = id => id === 'archive-A' ? old.promise : Promise.resolve(list);
      await mount(); find('button').click(); await switchTo('archive-B');
      old.reject(Error('stale list')); await flush();
      assert(!find('button').disabled, 'reload remains disabled');
      find('button').click(); await flush();
      assert(find('select').options.length === 2, 'cannot reload');
    });
    await test('reload clears obsolete selection', 'PhaseContinuation', {}, async ({mount, find, root}) => {
      api.phaseCandidates = async () => list;
      await mount(); find('button').click(); await flush();
      const select = find('select');
      select.value = 'doc'; select.dispatchEvent(new Event('change')); await flush();
      api.phaseCandidates = async () => ({world_version:'two',items:[]});
      find('button').click(); await flush();
      assert(root.querySelectorAll('button').length === 1, 'obsolete preview action still enabled');
    });
    const saved = label => ({revision:1, turn:1, world_version:'one', unit_symbols:{},units:[],
      items:[{id:'doc',symbol_id:'hq',team:'neutral',status:'observed',label,visible:true,points:[]}]});
    await test('annotation switch while new load fails', 'MilitaryPlottingPanel', {turn:1}, async ({mount, find, switchTo,root}) => {
      const load = deferred(), writes = [];
      api.plotting = id => id === 'archive-A' ? Promise.resolve(saved('前档笔记')) : load.promise;
      api.savePlotting = async (id, payload) => { writes.push(id); return saved('测试'); };
      await mount();
      assert(root.textContent.includes('前档笔记'), 'fixture missing');
      await switchTo('archive-B');
      load.reject(Error('读取失败')); await flush();
      const stale = root.textContent.includes('前档笔记');
      root.querySelector('.saved-plots article button:nth-of-type(2)')?.click(); await flush();
      assert(!writes.length, 'previous data sent to ' + writes.join(','));
      assert(!stale, 'previous notes visible on load failure');
      assert(find('[role=alert]').textContent.includes('读取失败'), 'missing failure');
    });
    await test('late annotation response', 'MilitaryPlottingPanel', {turn:1}, async ({mount, find, switchTo,root,busy}) => {
      const reply = deferred();
      api.plotting = async id => saved(id);
      api.proposePlotting = () => reply.promise;
      await mount(); const text = find('textarea');
      text.value = '公开阅读笔记'; text.dispatchEvent(new Event('input')); await flush();
      find('[data-testid=plot-generate]').click(); await flush();
      assert(busy[0], 'fixture action did not start');
      await switchTo('archive-B');
      reply.resolve({items:[],explanation:'前档草稿'}); await flush();
      assert(!root.textContent.includes('前档草稿') && !find('textarea').value, 'draft crossed archive boundary');
      assert(busy.length===2 && busy[1]==='', 'busy leaked');
    });
    const evidence = scope => ({scope, timeline:[{id:'doc',turn:1,runs:[],decisions:[]}], attributions:[],turning_points:[]});
    const analysis = {snap:{turn_count:1,adjudication:{enabled:false}},busy:''};
    await test('no previous evidence on load error', 'CausalPanel', analysis, async ({mount, root, switchTo, find}) => {
      api.analysis = async id => { if (id==='archive-B') throw Error('读取失败'); return evidence('前档材料'); };
      await mount(); assert(root.textContent.includes('前档材料'),'fixture missing');
      await switchTo('archive-B');
      assert(!root.textContent.includes('前档材料'),'another archive still visible');
      assert(find('[role=alert]').textContent.includes('读取失败'), 'missing read error');
      api.analysis = async () => evidence('本档材料');
      find('button').click(); await flush();
      assert(root.textContent.includes('本档材料'),'reload missing');
    });
    await test('late receipt after A-B-A switch', 'CausalPanel', analysis, async ({mount, find, root, switchTo}) => {
      const old = deferred();
      api.analysis = async id => evidence(id);
      api.trace = () => old.promise;
      await mount(); find('.trace button').click(); await switchTo('archive-B'); await switchTo('archive-A');
      old.reject(Error('旧核验')); await flush();
      assert(!root.textContent.includes('旧核验'), 'old receipt overwrote new instance');
    });
    for (const change of ['battle', 'timeStep', 'executionBackend', 'unmount']) {
      await test('saved configuration ' + change, 'HistoricalScenarioComposer',
          {battle:'',timeStep:'1小时',executionBackend:'narrative'}, async ({mount, unmount, setup, state, busy, root}) => {
        const read = deferred();
        api.historicalScenarioBasis = async () => { throw Error('新选择'); };
        api.readHistoricalScenario = () => read.promise;
        await mount();
        const task = setup().restoreCompleted({id:'empty-fixture'});
        await flush();
        assert(busy.length===1 && busy[0], 'read did not start');
        if (change === 'unmount') unmount();
        else state[change] = {battle:'new-source',timeStep:'2小时',executionBackend:'afsim'}[change];
        await flush();
        const cleared = busy.length===2 && busy[1]==='';
        read.reject(Error('旧配置读取失败'));
        await task; await flush();
        assert(!root.textContent.includes('旧配置读取失败'), 'old error displayed');
        assert(cleared && busy.length===2, 'read blocked replacement or cleared a later activity');
      });
    }
    await test('source changed during preparation', 'ScenarioComposer',
        {missionId:'first',executionBackend:'narrative'}, async ({mount, setup, state}) => {
      const old = deferred(), calls = [];
      api.scenarioBasis = id => id === 'first' ? old.promise : Promise.resolve({
        basis:{scope:'测试资料', units:[], unknowns:[]}, configuration:{teams:{red:[],blue:[]}}, preview_world:{red_units:[],blue_units:[]},
      });
      api.buildScenario = async id => { calls.push(id); throw Error('unexpected request'); };
      api.cancelScenario = async () => {};
      await mount();
      const pending = setup().prepare();
      state.missionId = 'second'; await flush();
      old.reject(Error('first failed'));
      assert(!await pending, 'old preparation should stop');
      assert(!calls.length, 'old click started a new request for ' + calls.join(','));
    });
    await test('derived request engine changed', 'ScenarioComposer',
        {missionId:'',sourceDraftId:'fixture',executionBackend:'narrative'}, async ({mount, state, root}) => {
      const old = deferred(), engines = [];
      api.cancelScenario = async () => {};
      api.deriveHistoricalScenario = (_,id,engine) => {
        engines.push(engine);
        if (engine === 'narrative') return old.promise;
        return Promise.reject(Error('当前请求'));
      };
      await mount(); state.executionBackend='afsim'; await flush();
      old.reject(Error('上次请求')); await flush();
      assert(engines.length===2 && root.textContent.includes('当前请求') && !root.textContent.includes('上次请求'), 'wrong request retained');
    });
    await test('failed manual refresh keeps typed text', 'MilitaryPlottingPanel', {turn:1}, async ({mount,find}) => {
      api.plotting = async () => saved('公开笔记');
      await mount();
      const input = find('[aria-label="标注名称"]');
      input.value = '尚未保存的手稿'; input.dispatchEvent(new Event('input')); await flush();
      api.plotting = async () => { throw Error('未读到更新'); };
      find('button').click(); await flush();
      assert(find('[role=alert]').textContent.includes('未读到更新'), 'missing retry feedback');
      assert(input.value === '尚未保存的手稿', 'draft lost during failed refresh');
    });
    await test('same turn receipts finish in reverse order', 'CausalPanel', analysis, async ({mount,root,find}) => {
      const a = deferred(), b = deferred(), replies = [a,b];
      api.analysis = async id => evidence(id);
      api.trace = () => replies.shift().promise;
      await mount(); find('.trace button').click(); find('.trace button').click();
      b.resolve({persistence:[{status:'最新回执'}]}); await flush();
      a.reject(Error('旧错误')); await flush();
      assert(root.textContent.includes('最新回执') && !root.textContent.includes('旧错误'), 'stale receipt won');
    });
    await test('old operation cannot unlock a new one', 'MissionPanel', {mission:{...mission}}, async ({mount,find,busy,opened,switchTo}) => {
      const old = deferred(), active = deferred();
      api.phaseCandidates = async id => ({world_version:id});
      api.objectiveBranch = id => id==='archive-A' ? old.promise : active.promise;
      await mount();
      const button = find('[data-testid=continue-by-objectives]');
      button.click(); await flush(); await switchTo('archive-B');
      assert(!button.disabled, 'previous operation blocked new one');
      button.click(); await flush();
      old.reject(Error('stale')); await flush();
      assert(button.disabled && JSON.stringify(busy)==='[true,false,true]', 'late reply released current busy');
      active.resolve({session_id:'copy-B'}); await flush();
      assert(opened.length===1 && opened[0].session_id==='copy-B' && !button.disabled, 'current completion lost');
    });
    for (const swap of [false,true]) {
      await test('open saved note while loading' + (swap?' then switch':''), 'MilitaryPlottingPanel',
          {turn:1}, async ({mount, setup, find, switchTo,root}) => {
        const pending = deferred();
        api.plotting = id => id === 'archive-A' ? pending.promise : Promise.resolve(saved('另一份资料'));
        await mount();
        setup().edit('doc');
        if (swap) await switchTo('archive-B');
        pending.resolve(saved('原始记录')); await flush();
        assert(find('[aria-label="标注名称"]').value === (swap?'':'原始记录'), 'selection lost or carried into a different archive');
        assert(!swap || !root.textContent.includes('原始记录'), 'archive changed while reading');
      });
    }
    return tests;
  });
  return {passed:errors.length===0 && results.every(x=>x.passed), errors, results};
}
