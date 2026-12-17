const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { pathToFileURL } = require('node:url');

const entry = path.resolve(__dirname, '../../frontend/electron/main.cjs');
const code = fs.readFileSync(entry, 'utf8');

const launchId = 'f'.repeat(32);
function health(pid, launchIdentity) {
  return { ok: true, json: async () => ({ status: 'ok', engine: 'deepseek-harness', build: { pid, launch_id: launchIdentity } }) };
}

async function launch({ packaged = true, replies = [], childPid = 220, port = '18726', failedLoads = 0, failedProbeTime = 0 }) {
  const effects = { windows: 0, spawn: 0, quit: 0, errors: [], states: [], loads: [], dialogs: [] };
  const handlers = {};
  const windowHandlers = {};
  const contentsHandlers = {};
  const ipc = {};
  let contents, networkGate, dismissedDialog, permissionGate, downloadPolicy;
  let elapsed = 0;
  const children = [];
  const app = {
    isPackaged: packaged,
    requestSingleInstanceLock: () => true,
    whenReady: () => Promise.resolve(),
    getPath: () => '/tmp/desktop-fixture',
    getVersion: () => 'test',
    on: (event, callback) => { handlers[event] = callback; },
    quit: () => { effects.quit++; handlers['before-quit']?.(); },
  };
  class BrowserWindow {
    constructor() {
      effects.windows++;
      contents = this.webContents = {
        mainFrame:{url:''}, setWindowOpenHandler() {}, isDestroyed:()=>false,
        on:(name,callback)=>{contentsHandlers[name]=callback;},
        send:(channel,state)=>{ if (channel === 'gentactix:backend-state') effects.states.push(state); },
      };
    }
    async loadFile(file) {
      effects.loads.push(file);
      if (failedLoads > 0) { failedLoads--; throw Error('fixture load failure'); }
      contents.mainFrame.url = pathToFileURL(file).href;
    }
    isDestroyed() { return false; }
    on(event, fn) { windowHandlers[event] = fn; }
    close() {
      windowHandlers.close?.();
      windowHandlers.closed?.();
      handlers['window-all-closed']?.();
    }
  }
  const electron = {
    app, BrowserWindow, Menu: { buildFromTemplate() {}, setApplicationMenu() {} },
    dialog: { showErrorBox: (_title, message) => effects.errors.push(message),
      showMessageBox: (_parent, options) => new Promise(resolve => {
        effects.dialogs.push(options);
        dismissedDialog = response => resolve({response});
      }) },
    ipcMain: { handle: (channel, fn) => { ipc[channel] = fn; } },
    session: { defaultSession: {
      on(event, callback) { if (event === 'will-download') downloadPolicy = callback; },
      setPermissionRequestHandler(handler) { permissionGate = handler; }, webRequest: {
      onBeforeSendHeaders: (_filter, handler)=>{ networkGate = handler; },
    } } },
  };
  const files = new Map();
  const opened = new Map();
  let fileDescriptor = 5;
  const fsMock = {
    existsSync: () => false, accessSync() {}, constants: fs.constants,
    mkdtempSync: prefix => prefix + 'fixture',
    promises: { readdir: async () => [] },
    openSync: file => { const fd = fileDescriptor++; opened.set(fd, file); return fd; },
    closeSync: fd => opened.delete(fd), mkdirSync() {},
    readFileSync: file => {
      if (!files.has(file)) throw Object.assign(Error('missing'), { code: 'ENOENT' });
      return files.get(file);
    },
    writeFileSync: (fd, value) => files.set(opened.get(fd), value),
    fsyncSync: fd => assert(opened.has(fd)),
    renameSync: (from, to) => { files.set(to, files.get(from)); files.delete(from); },
  };
  const spawn = (file, args, options) => {
    effects.spawn++;
    effects.executable = file;
    effects.sessionDir = options.env.GENTACTIX_SESSION_DIR;
    effects.lifeline = options.env.GENTACTIX_DESKTOP_LIFELINE;
    effects.stdinMode = options.stdio[0];
    const events = {};
    const child = { pid: childPid ? childPid + effects.spawn - 1 : 0, exitCode: null, signalCode: null,
      stdin: { on() {}, end: () => { effects.lifelineEnded = true; } },
      on: (event, fn)=>{ events[event]=fn; },
      kill: () => { effects.childStopped = true; },
      exit: () => { child.exitCode = 1; events.exit?.(); },
    };
    children.push(child);
    return child;
  };
  vm.runInNewContext(code, {
    __dirname: path.dirname(entry), console: {...console, error() {}}, AbortSignal, URL, setImmediate,
    performance: { now: () => elapsed },
    setTimeout: (callback, period) => { elapsed += period; callback(); },
    process: { platform: 'linux', env: { GENTACTIX_PORT: port }, resourcesPath: '/tmp/qa-resources' },
    fetch: async () => {
      const result = replies.shift();
      if (!result) { elapsed += failedProbeTime; throw Error('Fixture port not ready'); }
      return await result;
    },
    require: (name) => {
      if (name === 'electron') return electron;
      if (name === 'node:child_process') return { spawn, spawnSync: () => ({ status: 0 }) };
      if (name === 'node:fs') return fsMock;
      if (name === 'node:path') return path;
      if (name === 'node:url') return { pathToFileURL };
      if (name === 'node:crypto') return {randomUUID:()=>'ffffffff-ffff-ffff-ffff-ffffffffffff'};
      if (name === './archive-target-stage.cjs') return {
        async pruneArchiveTargetStages() {},
        async createArchiveTargetStage() { throw Error('The ownership fixture has no native file chooser'); },
      };
      throw Error('Unexpected launcher dependency');
    },
  }, { filename: entry });
  await new Promise(resolve => setImmediate(resolve));
  effects.trusted = () => ({sender:contents,senderFrame:contents.mainFrame});
  effects.permission = (permission, details, sender=contents) => {
    let allowed;
    permissionGate(sender,permission,value=>{allowed=value;},details);
    return allowed;
  };
  effects.downloadStaging = (url, sender=contents, filename='GenTactix_T0_compact.json') => {
    let staging;
    downloadPolicy?.({preventDefault:()=>assert.fail('Trusted fixture download could not stage')}, {
      getURL: () => url, getFilename: () => filename,
      setSavePath: value => {staging=value;}, once: name => assert.equal(name,'done'),
    }, sender);
    return staging;
  };
  effects.restart = (...args) => ipc['gentactix:backend-restart'](...args);
  effects.status = event => ipc['gentactix:backend-status'](event);
  effects.readResume = (...args) => ipc['gentactix:resume-read'](...args);
  effects.writeResume = (...args) => ipc['gentactix:resume-write'](...args);
  effects.clearResume = (...args) => ipc['gentactix:resume-clear'](...args);
  effects.resumeFixture = value => files.set('/tmp/desktop-fixture/last-session.json', value);
  effects.pendingLaunch = action => (...args) => ipc['gentactix:fixed-launch-' + action](...args);
  effects.pendingDocumentaryLaunch = action => (...args) => ipc['gentactix:documentary-launch-' + action](...args);
  effects.pendingImport = action => (...args) => ipc['gentactix:fixed-import-' + action](...args);
  effects.pendingDelete = action => (...args) => ipc['gentactix:fixed-delete-' + action](...args);
  effects.exitChild = () => children.at(-1).exit();
  effects.gate = url => {
    let result;
    networkGate({url}, reply => {result = reply.cancel;});
    return result;
  };
  effects.reply = values => replies.push(...values);
  effects.elapsed = () => elapsed;
  effects.close = () => app.quit();
  effects.crashRenderer = () => contentsHandlers['render-process-gone']?.({}, {reason:'crashed', exitCode:1});
  effects.dismiss = index => dismissedDialog(index);
  return effects;
}

(async () => {
  const local = 'http://127.0.0.1:18726/api/sessions';
  let finishColdProbe;
  const waiting = await launch({ replies: [null, new Promise(resolve => { finishColdProbe = resolve; })] });
  assert.equal(waiting.windows, 1, 'Show the packaged window while its first child is still starting');
  assert.equal(waiting.spawn, 1);
  assert.equal(waiting.status(waiting.trusted()).phase, 'restarting');
  assert.equal(waiting.gate(local), true);
  finishColdProbe(health(220));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(waiting.windows, 1);
  assert.equal(waiting.spawn, 1);
  assert.equal(waiting.status(waiting.trusted()).phase, 'ready');
  assert.equal(waiting.gate(local), false);

  let finishAfterQuit;
  const coldClosing = await launch({ replies: [null, new Promise(resolve => { finishAfterQuit = resolve; })] });
  coldClosing.close();
  finishAfterQuit(health(220));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(coldClosing.windows, 1);
  assert.equal(coldClosing.spawn, 1);
  assert.equal(coldClosing.lifelineEnded, true);
  assert.equal(coldClosing.states.some(state => state.phase === 'ready'), false);
  assert.equal(coldClosing.gate(local), true);

  const timeout = await launch({ failedProbeTime: 1450 });
  assert.equal(timeout.windows, 1);
  assert.equal(timeout.spawn, 1);
  assert(timeout.elapsed() <= 62_000, 'Individual fetch timeouts must count against the overall startup budget');
  assert.deepEqual({...timeout.status(timeout.trusted())}, {phase:'offline',reason:'start_timeout',canRestart:true});
  assert.equal(timeout.childStopped, true);
  assert.equal(timeout.gate(local), true);

  const alreadyThere = await launch({ replies: [health(42)] });
  assert.equal(alreadyThere.windows, 1, 'An occupied packaged startup must leave a recoverable window');
  assert.equal(alreadyThere.spawn, 0);
  assert.equal(alreadyThere.quit, 0);
  assert.equal(alreadyThere.errors.length, 0);
  assert.deepEqual({...alreadyThere.status(alreadyThere.trusted())}, {phase:'offline',reason:'occupied',canRestart:true});
  assert.equal(alreadyThere.gate(local), true);
  alreadyThere.reply([health(42)]);
  assert.equal((await alreadyThere.restart(alreadyThere.trusted())).reason, 'occupied');
  assert.equal(alreadyThere.spawn, 0);
  assert.equal(alreadyThere.gate(local), true);
  alreadyThere.reply([null,health(220)]);
  assert.equal((await alreadyThere.restart(alreadyThere.trusted())).phase, 'ready');
  assert.equal(alreadyThere.gate(local), false);
  assert.equal(alreadyThere.windows, 1);
  assert.equal(alreadyThere.spawn, 1);

  const portRace = await launch({ replies: [null, health(42)] });
  assert.equal(portRace.windows, 1);
  assert.deepEqual({...portRace.status(portRace.trusted())}, {phase:'offline',reason:'occupied',canRestart:true});
  assert.equal(portRace.spawn, 1);
  assert.equal(portRace.childStopped, true);
  assert.equal(portRace.gate(local), true);

  const own = await launch({ replies: [null, health(220)] });
  assert.equal(own.windows, 1, own.errors.join(" "));
  assert.equal(own.spawn, 1);
  assert.equal(own.executable, '/tmp/qa-resources/backend/gentactix-backend');
  assert.equal(own.sessionDir, '/tmp/desktop-fixture/sessions');
  assert.equal(own.stdinMode, 'pipe');
  assert.equal(own.lifeline, 'stdin');
  assert.equal(own.errors.length, 0);
  const framePermission = {isMainFrame:true,requestingUrl:own.trusted().senderFrame.url};
  assert.equal(own.permission('fullscreen',framePermission),true);
  assert.equal(own.permission('fullscreen',{...framePermission,isMainFrame:false}),false);
  assert.equal(own.permission('fullscreen',{...framePermission,requestingUrl:'file:///other.html'}),false);
  assert.equal(own.permission('fullscreen',framePermission,{}),false);
  assert.equal(own.permission('automatic-fullscreen',framePermission),false);
  assert.equal(own.permission('display-capture',framePermission),false);
  const blob = 'blob:file:///9e1536cc-28f2-480c-91aa-33beef859657';
  assert.equal(own.downloadStaging(blob), '/tmp/desktop-fixture/archive-export-fixture/archive.json');
  assert.equal(own.downloadStaging(blob, {}), undefined);
  assert.equal(own.downloadStaging('https://example.test/archive.json'), undefined);
  assert.equal(own.downloadStaging(blob, own.trusted().sender, 'unrelated.json'), undefined);
  const trusted = own.trusted().senderFrame;
  const previousUrl = trusted.url;
  trusted.url = previousUrl+'#classroom';
  assert.equal(own.status(own.trusted()).phase, 'ready');
  assert.equal(own.status({...own.trusted(),senderFrame:{url:trusted.url}}),null);
  assert.equal(own.downloadStaging(blob), '/tmp/desktop-fixture/archive-export-fixture/archive.json');
  assert.equal(own.permission('fullscreen',{...framePermission,requestingUrl:trusted.url}),true);
  trusted.url = previousUrl+'?other=1#classroom';
  assert.equal(own.status(own.trusted()),null);
  assert.equal(own.downloadStaging(blob),undefined);
  assert.equal(own.permission('fullscreen',{...framePermission,requestingUrl:trusted.url}),false);
  trusted.url = 'file:///another.html';
  assert.equal(own.status(own.trusted()),null);
  assert.equal(own.downloadStaging(blob), undefined);
  trusted.url = previousUrl;
  const readLaunch = own.pendingLaunch('read');
  const writeLaunch = own.pendingLaunch('write');
  const clearLaunch = own.pendingLaunch('clear');
  const ticket = {launch_id:'a'.repeat(32),battle:'离线固定史料',source_version:'1.2.4'};
  const later = {...ticket,launch_id:'b'.repeat(32)};
  assert.equal(readLaunch(own.trusted()), null);
  assert.equal(writeLaunch(own.trusted(), {...ticket,unexpected:true}), false);
  assert.equal(writeLaunch(own.trusted(), ticket), true);
  assert.deepEqual({...readLaunch(own.trusted())}, ticket);
  assert.equal(readLaunch({sender:{},senderFrame:{url:'file:///other.html'}}), null);
  assert.equal(writeLaunch(own.trusted(), later), true);
  assert.equal(clearLaunch(own.trusted(), ticket.launch_id), false);
  assert.deepEqual({...readLaunch(own.trusted())}, later);
  assert.equal(clearLaunch(own.trusted(), later.launch_id), true);
  assert.equal(readLaunch(own.trusted()), null);

  const readDocumentary = own.pendingDocumentaryLaunch('read');
  const writeDocumentary = own.pendingDocumentaryLaunch('write');
  const clearDocumentary = own.pendingDocumentaryLaunch('clear');
  const documentary = {...ticket, documentary:{scenario:'公开文书讲解',time_step:'30分钟',use_rag:true,
    use_adjudicator:false,use_agent_tools:false,use_live_intel:false,persist_roles:true,agent_mode:'json'}};
  const otherWindow = {sender:{}, senderFrame:{url:'file:///other.html'}};
  assert.equal(writeDocumentary(otherWindow, documentary), false);
  assert.equal(writeDocumentary(own.trusted(), {...documentary, documentary:{...documentary.documentary,extra:true}}), false);
  assert.equal(writeDocumentary(own.trusted(), {...documentary, documentary:{...documentary.documentary,agent_mode:'invalid'}}), false);
  assert.equal(writeDocumentary(own.trusted(), documentary), true);
  assert.deepEqual(JSON.parse(JSON.stringify(readDocumentary(own.trusted()))), documentary);
  assert.equal(readDocumentary(otherWindow), null);
  assert.equal(clearDocumentary(otherWindow, documentary.launch_id), false);
  assert.equal(clearDocumentary(own.trusted(), later.launch_id), false);
  assert.equal(readLaunch(own.trusted()), null);
  assert.equal(clearDocumentary(own.trusted(), documentary.launch_id), true);
  assert.equal(readDocumentary(own.trusted()), null);

  let preloadApi;
  const calls = [];
  const preload = fs.readFileSync(path.join(path.dirname(entry), 'preload.cjs'), 'utf8');
  vm.runInNewContext(preload, {
    process:{env:{}}, require: name=>{
      assert.equal(name,'electron');
      return {contextBridge:{exposeInMainWorld:(name, api)=>{assert.equal(name,'gentactix');preloadApi=api;}},
        ipcRenderer:{invoke:(...args)=>{calls.push(args);return Promise.resolve(true);}}};
    },
  });
  assert.throws(()=>preloadApi.writePendingDocumentaryLaunch({...documentary, documentary:{...documentary.documentary,file:'/tmp/unrelated'}}),
    /Invalid documentary launch ticket/);
  assert.throws(()=>preloadApi.clearPendingDocumentaryLaunch('../unrelated'), /Invalid documentary launch ID/);
  assert.equal(calls.length, 0);
  await preloadApi.writePendingDocumentaryLaunch(documentary);
  await preloadApi.readPendingDocumentaryLaunch();
  await preloadApi.clearPendingDocumentaryLaunch(documentary.launch_id);
  assert.deepEqual(calls.map(args=>args[0]), ['gentactix:documentary-launch-write','gentactix:documentary-launch-read','gentactix:documentary-launch-clear']);

  const readImport = own.pendingImport('read'), writeImport = own.pendingImport('write'), clearImport = own.pendingImport('clear');
  const portable = {session_id:'a'.repeat(12),request_id:'b'.repeat(32),dataset_hash:'c'.repeat(64)};
  assert.equal(writeImport(own.trusted(), {...portable,document_json:'unexpected body'}), false);
  assert.equal(writeImport({sender:{},senderFrame:{}}, portable), false);
  assert.equal(writeImport(own.trusted(), portable), true);
  assert.deepEqual({...readImport(own.trusted())}, portable);
  assert.equal(clearImport(own.trusted(), portable.session_id, 'd'.repeat(32)), false);
  assert.equal(clearImport(own.trusted(), 'c'.repeat(12), portable.request_id), false);
  assert.equal(clearImport(own.trusted(), portable.session_id, portable.request_id), true);
  assert.equal(readImport(own.trusted()), null);
  const revision = {sequence:1234,tie:'d'.repeat(16)};
  const orderedImport = {...portable,revision};
  assert.throws(()=>preloadApi.writePendingFixedImport({...orderedImport,revision:{...revision,sequence:-1}}), /Invalid fixed import ticket/);
  for (const invalid of [null,{...revision,tie:'invalid'},{...revision,sequence:Number.MAX_SAFE_INTEGER},{...revision,extra:true}])
    assert.equal(writeImport(own.trusted(),{...orderedImport,revision:invalid}),false);
  assert.equal(writeImport(own.trusted(),orderedImport),true);
  assert.equal(readImport(own.trusted()).revision.sequence,1234);
  assert.equal(clearImport(own.trusted(), portable.session_id, portable.request_id), true);

  const readDeletes = own.pendingDelete('read'), writeDelete = own.pendingDelete('write'), clearDelete = own.pendingDelete('clear');
  const deletion = {session_id:'a'.repeat(12),instance:'b'.repeat(32),dataset_hash:'c'.repeat(64),label:'固定档案'};
  const replacementDeletion = {...deletion,instance:'d'.repeat(32)};
  assert.equal(writeDelete(own.trusted(),{...deletion,extra:true}),false);
  assert.equal(writeDelete({sender:{},senderFrame:{}},deletion),false);
  assert.equal(writeDelete(own.trusted(),deletion),true);
  assert.equal(writeDelete(own.trusted(),replacementDeletion),true);
  assert.equal(writeDelete(own.trusted(),deletion),true);
  assert.equal(readDeletes(own.trusted()).length,2);
  assert.equal(clearDelete(own.trusted(),deletion),true);
  assert.equal(clearDelete(own.trusted(),deletion),false);
  assert.deepEqual(Array.from(readDeletes(own.trusted()),item=>({...item})),[replacementDeletion]);

  const renderer = await launch({ replies: [null, health(220)] });
  const tick = () => new Promise(resolve => setImmediate(resolve));
  const original = renderer.loads[0];
  renderer.crashRenderer();
  await tick();
  assert.deepEqual(renderer.loads, [original, original]);
  assert.equal(renderer.spawn, 1, 'Renderer recovery restarted the backend');
  renderer.crashRenderer();
  renderer.crashRenderer();
  await tick();
  assert.equal(renderer.loads.length, 2, 'Repeated crashes caused an automatic loop');
  assert.equal(renderer.dialogs.length, 1);
  assert.deepEqual(Array.from(renderer.dialogs[0].buttons), ['重新打开', '退出应用']);
  renderer.dismiss(0);
  await tick();
  assert.deepEqual(renderer.loads, [original, original, original]);
  assert.equal(renderer.spawn, 1);
  renderer.crashRenderer();
  renderer.dismiss(1);
  await tick();
  assert.equal(renderer.quit, 1);
  renderer.crashRenderer();
  await tick();
  assert.equal(renderer.loads.length, 3, 'Quit must not reload a dead window');

  const missingRenderer = await launch({ replies: [null, health(220)], failedLoads: 1 });
  assert.equal(missingRenderer.dialogs.length, 1, 'A failed startup load left a blank window');
  missingRenderer.dismiss(0);
  await tick();
  assert.equal(missingRenderer.loads.length, 2);

  const failedSpawn = await launch({ childPid: 0 });
  assert.deepEqual({...failedSpawn.status(failedSpawn.trusted())}, {phase:'offline',reason:'start_failed',canRestart:true});
  assert.equal(failedSpawn.windows, 1);
  assert.equal(failedSpawn.gate(local), true);

  const dev = await launch({ packaged: false, replies: [health(42), health(42)] });
  assert.equal(dev.windows, 1);
  assert.equal(dev.spawn, 0);
  assert.equal(dev.errors.length, 0);
  assert.equal((await dev.restart(dev.trusted())).phase, 'ready');
  assert.equal(dev.spawn, 0);
  dev.close();
  assert.equal(dev.lifelineEnded, undefined);
  assert.equal(dev.childStopped, undefined);

  const otherDesktopInDev = await launch({packaged:false,replies:[health(42,launchId)]});
  assert.match(otherDesktopInDev.errors[0], /未打开其他实例的存档/);
  assert.equal(otherDesktopInDev.windows, 0);
  assert.equal(otherDesktopInDev.spawn, 0);
  assert.equal(otherDesktopInDev.childStopped, undefined);

  const wrapped = await launch({packaged:false,replies:[null,health(441,launchId)]});
  assert.equal(wrapped.windows, 1, wrapped.errors.join(' '));
  assert.equal(wrapped.status(wrapped.trusted()).phase, 'ready');

  // Restart requires an owned dead child and the actual controlled frame.
  assert.equal(own.gate(local), false);
  own.exitChild();
  assert.equal(own.states.at(-1).reason, 'exited');
  assert.equal(own.gate(local), true);
  assert.equal(own.gate('http://127.0.0.1:5173/'), false);
  const top = own.trusted();
  const invalidFrame = {sender:top.sender,senderFrame:{url:top.senderFrame.url}};
  assert.equal(own.readResume(top), undefined);
  assert.equal(own.writeResume(top, '../invalid'), false);
  assert.equal(own.writeResume(top, 'abcde1234567', '/tmp/other'), false);
  assert.equal(own.writeResume(invalidFrame, 'abcde1234567'), false);
  assert.equal(own.writeResume(top, 'abcde1234567'), true);
  assert.equal(own.readResume(top), 'abcde1234567');
  assert.equal(own.readResume(invalidFrame), undefined);
  const pin = (letter) => ({id:'abcde1234567',archiveIdentity:{instance:letter.repeat(32),dataset_hash:'e'.repeat(64)}});
  assert.equal(own.writeResume(top, {...pin('a'),unexpected:'field'}), false);
  assert.equal(own.writeResume(top, pin('Z')), false);
  assert.equal(own.writeResume(invalidFrame, pin('a')), false);
  assert.equal(own.writeResume(top, pin('a')), true);
  assert.deepEqual(JSON.parse(JSON.stringify(own.readResume(top))), pin('a'));
  assert.equal(own.writeResume(top, pin('b')), true);
  assert.equal(own.clearResume(top, pin('a')), false);
  assert.equal(own.clearResume(top, 'abcde1234567'), false);
  assert.equal(own.clearResume(invalidFrame, pin('b')), false);
  assert.equal(own.clearResume(top, null), false);
  assert.deepEqual(JSON.parse(JSON.stringify(own.readResume(top))), pin('b'));
  assert.equal(own.clearResume(top, pin('b')), true);
  assert.equal(own.readResume(top), null);
  assert.equal(own.writeResume(top, null), true);
  assert.equal(own.readResume(top), null);
  for (const damaged of ['{"id":', '{"id":"abcde1234567"}', '"invalid"']) {
    own.resumeFixture(damaged);
    assert.equal(own.readResume(top), 'unreadable', 'A damaged desktop marker is not an absent legacy marker');
    assert.equal(own.readResume(invalidFrame), undefined);
    assert.equal(own.clearResume(top, pin('b')), false, 'Do not clear a damaged marker based on a stale choice');
  }
  assert.equal(own.writeResume(top, pin('b')), true);
  assert.deepEqual(JSON.parse(JSON.stringify(own.readResume(top))), pin('b'));
  assert.equal(await own.restart({sender:top.sender,senderFrame:{url:top.senderFrame.url}}), null);
  assert.equal(await own.restart(top, {port:9}), null);
  assert.equal(await own.status({sender:{},senderFrame:top.senderFrame}), null);
  own.reply([health(99)]);
  assert.equal((await own.restart(top)).reason, 'occupied');
  assert.equal(own.gate(local), true);
  assert.equal(own.spawn, 1);
  own.reply([null,health(221)]);
  const [first, duplicate] = await Promise.all([own.restart(top),own.restart(top)]);
  assert.equal(first.phase, 'ready');
  assert.equal(duplicate.phase, 'ready');
  assert.equal(own.spawn, 2);
  assert.equal(own.windows, 1);
  assert.equal(own.gate(local), false);
  own.close();
  assert.equal(own.lifelineEnded, true);
  assert.equal(own.childStopped, undefined);
  assert.equal(own.gate(local), true);

  const closing = await launch({replies:[null,health(220)]});
  closing.exitChild();
  let finishProbe;
  closing.reply([new Promise(resolve => { finishProbe = resolve; })]);
  const interrupted = closing.restart(closing.trusted());
  closing.close();
  finishProbe(null);
  await interrupted;
  assert.equal(closing.spawn, 1, 'quitting during port probe must not orphan a replacement');
  assert.equal(closing.gate(local), true);

  await assert.rejects(launch({ port: '00' }), /Invalid backend port/);
  console.log('Desktop backend: ownership, wrapped interpreter, guarded recovery, and shutdown passed');
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
