// Privileged desktop boundary: local renderer, allowlisted menus, bundled backend.
const { app, BrowserWindow, Menu, shell, dialog, session, ipcMain } = require('electron');
const { execFile, spawn, spawnSync } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const { pathToFileURL } = require('node:url');
const fs = require('node:fs');
const path = require('node:path');
const { createArchiveTargetStage, pruneArchiveTargetStages } = require('./archive-target-stage.cjs');
if (process.env.GENTACTIX_DESKTOP_DATA) {
  const data = path.resolve(process.env.GENTACTIX_DESKTOP_DATA);
  fs.mkdirSync(data, { recursive: true }); app.setPath('userData', data);
}
const ROOT = path.resolve(__dirname, '..', '..');
function projectRoot() {
  if (process.env.GENTACTIX_PROJECT_ROOT) return path.resolve(process.env.GENTACTIX_PROJECT_ROOT);
  if (!app.isPackaged) return ROOT;
  const directory = path.dirname(process.env.APPIMAGE || app.getPath('exe'));
  let candidate = directory;
  for (let i = 0; i < 5; i++) {
    if (fs.existsSync(path.join(candidate, 'AGENTS.md')) && fs.existsSync(path.join(candidate, 'gentactix'))) return candidate;
    candidate = path.dirname(candidate);
  }
  // A .deb installs binaries in /opt, where an ordinary user cannot save the
  // encrypted settings. Give installed apps a writable project workspace.
  try { fs.accessSync(directory, fs.constants.W_OK); return directory; }
  catch {
    const workspace = path.join(app.getPath('userData'), 'project');
    fs.mkdirSync(workspace, { recursive: true });
    return workspace;
  }
}
function afsimRoot() {
  const explicit = process.env.GENTACTIX_AFSIM_ROOT;
  const packagedVendor = process.resourcesPath
    ? path.join(process.resourcesPath, 'vendor', 'afsim') : '';
  const candidates = [
    explicit,
    path.join(projectRoot(), 'vendor', 'afsim'),
    path.join(projectRoot(), 'afsim'),
    path.join(app.getPath('userData'), 'afsim'),
    path.join(app.getPath('userData'), 'vendor', 'afsim'),
    packagedVendor,
    '/opt/GenTactix-DSH/vendor/afsim',
    '/usr/local/share/gentactix/afsim',
  ].filter(Boolean).map(value => path.resolve(value));
  return candidates.find(candidate => {
    const roots = [path.join(candidate, 'local', 'afsim'), candidate];
    return roots.some(root => {
      if (fs.existsSync(path.join(root, 'runtime', 'afsim-2.9.0-win64', 'bin', 'mission.exe'))) return true;
      const mission = path.join(root, 'runtime', 'afsim-2.9.0-linux-x86_64', 'bin', 'mission');
      if (!fs.existsSync(mission)) return false;
      try { fs.accessSync(mission, fs.constants.X_OK); return true; } catch { return false; }
    });
  }) || explicit || '';
}
const PORT = String(process.env.GENTACTIX_PORT || '8700');
if (!/^\d{1,5}$/.test(PORT) || +PORT < 1 || +PORT > 65535) throw new Error('Invalid backend port');
// Match the preload URL while preserving the existing receipt filenames.
const BACKEND_URL = `http://127.0.0.1:${Number(PORT)}`;
const CONDA_ENV = process.env.GENTACTIX_CONDA_ENV || 'wargame';
const BACKEND_START_BUDGET_MS = 60_000;
// Windows/Linux use a frameless dark title bar with native Window Controls
// Overlay; the renderer supplies the matching menu/drag strip. macOS keeps
// its native title bar and application menu.
const CUSTOM_CHROME = process.platform === 'win32' || process.platform === 'linux';
const TITLEBAR_HEIGHT = 36;
const TITLEBAR_COLOR = '#082034';
const TITLEBAR_SYMBOL_COLOR = '#dbe8f0';
const WINDOW_ACTIONS = new Set([
  'new-scenario', 'open-llm-settings', 'quit', 'about', 'project-home', 'upstream',
  'zoom-reset', 'zoom-in', 'zoom-out', 'toggle-fullscreen',
  'window-minimize', 'window-toggle-maximize', 'window-close',
]);
let backend = null;
let mainWindow = null;
let rendererUrl = null;
let backendOwner = 'managed';
let backendStatus = { phase: 'restarting', reason: '', canRestart: false };
let recovery = null;
let quitting = false;
const externalHosts = new Set(['github.com', 'api-docs.deepseek.com', 'www.openstreetmap.org', 'www.naturalearthdata.com', 'leafletjs.com', 'www.esri.com', 'opentopomap.org', 'www.opentopomap.org']);
let showingLinkNotice = false;
async function openExternal(url) {
  if (typeof url !== 'string' || !/^https?:\/\/[^/\\\s]/i.test(url) || /[\\\u0000-\u001f\u007f]/.test(url)) return;
  let parsed;
  try { parsed = new URL(url); } catch { return; }
  if (parsed.username || parsed.password) return;
  let detail = '桌面应用仅允许直接打开指定的 HTTPS 站点。请根据出处标题查阅原文。';
  if (parsed.protocol === 'https:' && !parsed.port && externalHosts.has(parsed.hostname)) {
    try { await shell.openExternal(parsed.href); return; }
    catch { detail = '系统浏览器未能打开该网页。请检查默认浏览器设置后重试。'; }
  }
  if (showingLinkNotice || quitting || !mainWindow || mainWindow.isDestroyed()) return;
  showingLinkNotice = true;
  try {
    await dialog.showMessageBox(mainWindow, {
      type: 'info', title: 'GenTactix-DSH', message: '未打开外部网页',
      detail, buttons: ['知道了'], noLink: true,
    });
  } catch { /* The window can close before the dialog is shown. */ }
  finally { showingLinkNotice = false; }
}
function sendAction(action) {
  if (mainWindow && ['new-scenario', 'open-llm-settings'].includes(action)) mainWindow.webContents.send('gentactix:menu', action);
}
function showAbout() {
  return dialog.showMessageBox(mainWindow, {
    type: 'info', title: '关于 GenTactix-DSH', message: `GenTactix-DSH ${app.getVersion()}`,
    detail: '沈阳理工大学装备工程学院深度学习实验室\n\n基于 pystrategylab/Gentactix 扩展，感谢原作者开源。保留 MIT 版权与许可证。\n\n历史教学与推演研究工具。',
    buttons: ['确定'],
  });
}
function runWindowAction(action, win, contents) {
  switch (action) {
    case 'new-scenario':
    case 'open-llm-settings':
      sendAction(action);
      return true;
    case 'quit':
      app.quit();
      return true;
    case 'about':
      void showAbout();
      return true;
    case 'project-home':
      void openExternal('https://github.com/snow-wind-001/Gentactix-DSH');
      return true;
    case 'upstream':
      void openExternal('https://github.com/pystrategylab/Gentactix');
      return true;
    case 'zoom-reset':
      contents.setZoomLevel(0);
      return true;
    case 'zoom-in':
      contents.setZoomLevel(Math.min(9, contents.getZoomLevel() + 0.5));
      return true;
    case 'zoom-out':
      contents.setZoomLevel(Math.max(-5, contents.getZoomLevel() - 0.5));
      return true;
    case 'toggle-fullscreen':
      win.setFullScreen(!win.isFullScreen());
      return true;
    case 'window-minimize':
      win.minimize();
      return true;
    case 'window-toggle-maximize':
      if (win.isMaximized()) win.unmaximize();
      else win.maximize();
      return true;
    case 'window-close':
      win.close();
      return true;
    default:
      return false;
  }
}
function shortcutAction(input) {
  const key = String(input.key || '').toLowerCase();
  if (key === 'f11') return 'toggle-fullscreen';
  const modifier = input.control || input.meta;
  if (!modifier || input.alt) return '';
  if (key === 'n') return 'new-scenario';
  if (key === ',') return 'open-llm-settings';
  if (key === '0') return 'zoom-reset';
  if (key === '+' || key === '=') return 'zoom-in';
  if (key === '-') return 'zoom-out';
  return '';
}
function installMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: '想定', submenu: [
      { label: '选择 / 创建战役', accelerator: 'CmdOrCtrl+N', click: () => sendAction('new-scenario') },
      { type: 'separator' }, { role: 'quit', label: '退出' },
    ] },
    { label: '配置', submenu: [{ label: 'DSH · LLM配置', accelerator: 'CmdOrCtrl+,', click: () => sendAction('open-llm-settings') }] },
    { label: '视图', submenu: [{ role: 'resetZoom', label: '实际大小' }, { role: 'zoomIn', label: '放大' }, { role: 'zoomOut', label: '缩小' }, { role: 'togglefullscreen', label: '全屏' }] },
    { label: '帮助', submenu: [
      { label: '项目主页', click: () => openExternal('https://github.com/snow-wind-001/Gentactix-DSH') },
      { label: '上游项目与致谢', click: () => openExternal('https://github.com/pystrategylab/Gentactix') },
      { label: '关于', click: showAbout },
    ] },
  ]));
}
function healthyRuntime(value) {
  return value?.engine === 'deepseek-harness' && value?.status === 'ok';
}
function isRunning(child) {
  return !!child?.pid && child.exitCode === null && child.signalCode === null;
}
function publishBackend(phase, reason = '') {
  backendStatus = { phase, reason, canRestart: phase === 'offline' && backendOwner !== 'external' && !quitting };
  if (mainWindow && !mainWindow.webContents.isDestroyed()) {
    mainWindow.webContents.send('gentactix:backend-state', backendStatus);
  }
  return backendStatus;
}
function occupiedPort() {
  return Object.assign(new Error(`端口 ${PORT} 已被其他服务占用。请关闭冲突服务，或通过 GENTACTIX_PORT 指定其他端口。未打开其他实例的存档。`),
    { code: 'occupied' });
}
function sourcePythonCommand(args) {
  if (process.env.GENTACTIX_PYTHON) return {executable:process.env.GENTACTIX_PYTHON,commandArgs:args,wrapped:false};
  const probe = spawnSync('conda', ['run', '-n', CONDA_ENV, 'python', '-V'], { encoding: 'utf8' });
  if (probe.status === 0) {
    return {executable:'conda',commandArgs:['run', '--no-capture-output', '-n', CONDA_ENV, 'python', ...args],wrapped:true};
  }
  return {executable:path.join(process.env.HOME || '', 'anaconda3', 'envs', CONDA_ENV, 'bin', 'python'),commandArgs:args,wrapped:false};
}
async function startBackend(allowExisting) {
  let response;
  try { response = await fetch(`${BACKEND_URL}/api/health`, { redirect: 'manual', signal: AbortSignal.timeout(1500) }); } catch { /* Start local backend. */ }
  if (quitting) throw new Error('Desktop is closing');
  if (response) {
    // Source development may supply its own API. An installed app must only
    // use the frozen process it starts with this profile's data directory.
    if (!allowExisting) throw occupiedPort();
    let value;
    try { value = await response.json(); } catch { /* A different service may own this port. */ }
    if (response.ok && healthyRuntime(value) && !value.build?.launch_id) { backendOwner = 'external'; return null; }
    throw occupiedPort();
  }
  const args = ['-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', PORT];
  const launchId = randomUUID().replaceAll('-', '');
  let wrapped = false;
  let executable, commandArgs, cwd = ROOT, env = { ...process.env, GENTACTIX_PORT: PORT, GENTACTIX_PROJECT_ROOT: projectRoot(),
    GENTACTIX_AFSIM_ROOT: afsimRoot(), GENTACTIX_BACKEND_LAUNCH_ID: launchId, GENTACTIX_DESKTOP_LIFELINE: 'stdin' };
  if (app.isPackaged) {
    executable = path.join(process.resourcesPath, 'backend', 'gentactix-backend'); commandArgs = [];
    const data = app.getPath('userData');
    env = { ...env, GENTACTIX_SESSION_DIR: path.join(data, 'sessions'), GENTACTIX_TRACE_DIR: path.join(data, 'trajectories'),
      GENTACTIX_LLM_CONFIG: process.env.GENTACTIX_LLM_CONFIG || path.join(projectRoot(), '.gentactix-llm.enc'), GENTACTIX_DSH_HOME: path.join(data, 'dsh-home'),
      GENTACTIX_DSH_WORKSPACE: path.join(data, 'dsh-workspace'), GENTACTIX_ROLE_INDEX: path.join(data, 'roles.json') };
    fs.mkdirSync(data, { recursive: true }); cwd = data;
  } else {
    ({executable,commandArgs,wrapped} = sourcePythonCommand(args));
  }
  const logDirectory = path.join(app.getPath('userData'), 'logs'); fs.mkdirSync(logDirectory, { recursive: true });
  const log = fs.openSync(path.join(logDirectory, 'backend.log'), 'a');
  let child;
  try { child = spawn(executable, commandArgs, { cwd, env, stdio: ['pipe', log, log] }); }
  finally { fs.closeSync(log); }
  backend = child;
  const gone = () => {
    if (backend !== child) return;
    backend = null;
    if (!quitting && backendStatus.phase === 'ready') publishBackend('offline', 'exited');
  };
  child.on('exit', gone);
  child.on('error', () => { console.error('Backend launch failed; see the local log.'); gone(); });
  child.stdin.on('error', () => { /* The child can exit while its lifeline is closing. */ });
  return { child, wrapped, launchId };
}
async function waitForBackend(expected) {
  const deadline = performance.now() + BACKEND_START_BUDGET_MS;
  const alive = () => !quitting && (!expected || (backend === expected.child && isRunning(expected.child)));
  while (alive()) {
    const remaining = Math.ceil(deadline - performance.now());
    if (remaining <= 0) return 'start_timeout';
    let value;
    try {
      const response = await fetch(`${BACKEND_URL}/api/health`, {
        redirect: 'manual', signal: AbortSignal.timeout(Math.min(1500, remaining)),
      });
      if (response.ok) value = await response.json();
    } catch { /* Wait for local startup. */ }
    if (!alive()) break;
    const timeLeft = deadline - performance.now();
    if (timeLeft <= 0) return 'start_timeout';
    if (healthyRuntime(value)) {
      if (expected && (expected.wrapped ? value.build?.launch_id !== expected.launchId : value.build?.pid !== expected.child.pid)) {
        throw occupiedPort();
      }
      return '';
    }
    await new Promise(resolve => setTimeout(resolve, Math.min(500, timeLeft)));
  }
  return 'start_failed';
}
function stopOwnedBackend(graceful = false) {
  if (!isRunning(backend)) return;
  // On normal quit, use the same shutdown notification as a desktop crash.
  // A failed startup might not have installed the watcher yet.
  backend.stdin.end();
  if (!graceful) {
    try { backend.kill('SIGTERM'); } catch { /* An exit may already be in progress. */ }
  }
}
async function connectBackend(allowExisting, recoverProbeError = true) {
  try {
    const expected = await startBackend(allowExisting);
    const failure = await waitForBackend(expected);
    if (quitting) return backendStatus;
    if (!failure) return publishBackend('ready');
    stopOwnedBackend();
    return publishBackend('offline', failure);
  } catch (error) {
    if (quitting) return backendStatus;
    stopOwnedBackend();
    if (!recoverProbeError) throw error;
    return publishBackend('offline', error?.code === 'occupied' ? 'occupied' : 'start_failed');
  }
}
function restartBackend() {
  if (recovery) return recovery;
  if (quitting || backendOwner === 'external' || backendStatus.phase !== 'offline') return backendStatus;
  if (isRunning(backend)) return publishBackend('offline', 'stopping');
  publishBackend('restarting');
  recovery = connectBackend(false).finally(() => { recovery = null; });
  return recovery;
}
function isTrustedRendererDocument(url) {
  // Receipt pointers are client-side fragments of the same document. Keep
  // the scheme, authority, path and query pinned to the configured renderer.
  return typeof url === 'string' && !!rendererUrl && url.split('#',1)[0] === rendererUrl.split('#',1)[0];
}
function trustedRenderer(event) {
  const contents = mainWindow?.webContents, frame = event.senderFrame;
  return !!contents && event.sender === contents && !!frame && frame === contents.mainFrame && isTrustedRendererDocument(frame.url);
}
let archiveSaveQueue = Promise.resolve();
let lastArchiveDirectory;
const ARCHIVE_SAVE_TITLE = '保存战局备份';

function archiveSaveFeedback(error) {
  switch (error?.code) {
    case 'ARCHIVE_DESTINATION_CHANGED':
    case 'EEXIST':
      return { title: '目标备份已变化', message: '这次没有覆盖目标文件',
        detail: '同名文件可能已被修改、移走或重新创建。请核对后重新选择保存位置。' };
    case 'ARCHIVE_DESTINATION_KIND':
      return { title: '备份目标不可用', message: '所选目标不是可替换的普通文件',
        detail: '请选择其他文件名或目录。' };
    case 'ARCHIVE_ATOMIC_CREATE_UNAVAILABLE':
      return { title: '此位置无法安全新建备份', message: '没有覆盖目标文件',
        detail: '请改用支持安全新建文件的磁盘，然后重新导出。' };
    case 'EACCES':
    case 'EPERM':
    case 'EROFS':
      return { title: '备份目录不可写', message: '没有权限写入所选位置',
        detail: '请改用有写入权限的目录，然后重新导出。' };
    case 'ENOSPC':
    case 'EDQUOT':
      return { title: '备份磁盘空间不足', message: '存储空间不足或已达到配额',
        detail: '请释放空间或换一个磁盘，然后重新导出。' };
    case 'EIO':
      return { title: '备份磁盘写入失败', message: '备份未能写入所选位置',
        detail: '请先核对所选目录，再检查磁盘连接或改用其他保存位置。' };
    case 'ARCHIVE_DIRECTORY_SYNC_UNCONFIRMED':
      return { type: 'warning', title: '备份已保存，存储同步未确认', message: '新备份已出现在所选位置',
        detail: '无法确认磁盘已记录这次保存。请先检查所选位置的文件，再拔出磁盘或退出程序。' };
    default:
      return { title: '备份未保存', message: '未能完成本次保存',
        detail: '请重新导出，或改用其他保存位置。' };
  }
}

function archiveDestinationChanged() {
  return Object.assign(new Error('Archive destination changed'), { code: 'ARCHIVE_DESTINATION_CHANGED' });
}

function publishNewArchive(pending, destination) {
  const {executable,commandArgs} = app.isPackaged
    ? {executable:path.join(process.resourcesPath,'backend','gentactix-backend'),
       commandArgs:['--publish-new-archive',pending,destination]}
    : sourcePythonCommand(['-m','tools.archive_publish_linux',pending,destination]);
  const env = app.isPackaged ? process.env : {...process.env,
    PYTHONPATH:[ROOT,process.env.PYTHONPATH].filter(Boolean).join(path.delimiter)};
  const availableErrors = ['EEXIST','EACCES','EPERM','EROFS','ENOSPC','EDQUOT','EIO'];
  return new Promise((resolve,reject) => {
    execFile(executable,commandArgs,{cwd:app.isPackaged ? app.getPath('userData') : ROOT,env,maxBuffer:1024},
      (error, stdout) => {
        let result;
        if (!error) try { result = JSON.parse(stdout); } catch { /* No destination paths in errors. */ }
        if (result?.ok === true) return resolve();
        const code = availableErrors.includes(result?.error) ? result.error : 'ARCHIVE_ATOMIC_CREATE_UNAVAILABLE';
        reject(Object.assign(Error('Could not publish the completed archive'),{code}));
      });
  });
}

async function pruneInterruptedArchiveDownloads() {
  const profile = app.getPath('userData');
  const entries = await fs.promises.readdir(profile, { withFileTypes: true }).catch(() => []);
  for (const entry of entries) {
    if (!entry.isDirectory() || !/^archive-export-[a-z0-9]{6}$/i.test(entry.name)) continue;
    const directory = path.join(profile, entry.name);
    try {
      const info = await fs.promises.lstat(directory);
      if (!info.isDirectory() || info.uid !== process.getuid() || (info.mode & 0o777) !== 0o700) continue;
      const files = await fs.promises.readdir(directory, { withFileTypes: true });
      // The singleton owns these staging folders after restart. Never follow
      // symlinks or recursively remove folders with unfamiliar contents.
      if (!files.every(file => file.isFile() &&
          (file.name === 'archive.json' || file.name === 'archive.json.crdownload'))) continue;
      for (const file of files) await fs.promises.unlink(path.join(directory, file.name));
      await fs.promises.rmdir(directory);
    } catch {
      // Removable staging data must not prevent a cold start.
    }
  }
}

async function saveStagedArchive(window, staged, filename) {
  const available = () => !quitting && mainWindow === window && !window.isDestroyed();
  if (!available()) return;
  const { canceled, filePath: selectedPath } = await dialog.showSaveDialog(window, {
    title: ARCHIVE_SAVE_TITLE,
    defaultPath: lastArchiveDirectory ? path.join(lastArchiveDirectory, filename) : filename,
  });
  if (canceled || !selectedPath || !available()) return;
  const targetDirectory = await fs.promises.realpath(path.dirname(selectedPath));
  const filePath = path.join(targetDirectory,path.basename(selectedPath));
  let existing;
  try {
    existing = await fs.promises.lstat(filePath, { bigint: true });
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  if (existing) {
    if (!existing.isFile()) {
      throw Object.assign(new Error('Invalid archive destination'), { code: 'ARCHIVE_DESTINATION_KIND' });
    }
    const { response } = await dialog.showMessageBox(window, {
      type: 'warning', title: '确认覆盖备份', message: '此位置已有同名文件',
      detail: `是否用新备份替换「${path.basename(filePath)}」？`,
      buttons: ['保留现有文件', '替换'], cancelId: 0, defaultId: 0, noLink: true,
    });
    if (response !== 1 || !available()) return;
  }
  // Copy and flush the staged file on the selected filesystem before making
  // it visible. Writeback can report a failure that copyFile did not see.
  const {pending,cleanup} = await createArchiveTargetStage(app.getPath('userData'),targetDirectory);
  try {
    await fs.promises.copyFile(staged, pending, fs.constants.COPYFILE_EXCL);
    if (!available()) return;
    const pendingFile = await fs.promises.open(pending, fs.constants.O_RDWR | fs.constants.O_NOFOLLOW);
    try {
      if (existing) await pendingFile.chmod(Number(existing.mode & 0o777n));
      await pendingFile.sync();
    } finally { await pendingFile.close(); }
    if (!available()) return;
    if (existing) {
      const current = await fs.promises.lstat(filePath, { bigint: true }).catch(error => {
        if (error.code === 'ENOENT') throw archiveDestinationChanged();
        throw error;
      });
      if (current.dev !== existing.dev || current.ino !== existing.ino ||
          current.ctimeNs !== existing.ctimeNs) throw archiveDestinationChanged();
      await fs.promises.rename(pending, filePath);
    } else {
      // A file may have appeared since the chooser returned. Never replace it.
      try {
        await fs.promises.link(pending, filePath);
      } catch (error) {
        if (!['EPERM', 'ENOSYS', 'ENOTSUP', 'EOPNOTSUPP'].includes(error.code)) throw error;
        await publishNewArchive(pending,filePath);
      }
    }
    lastArchiveDirectory = targetDirectory;
    // Publication already happened. Do not call this an unsaved backup or
    // try to roll it back if the directory update cannot be synchronized.
    try {
      const directory = await fs.promises.open(targetDirectory,
        fs.constants.O_RDONLY | fs.constants.O_DIRECTORY | fs.constants.O_NOFOLLOW);
      try { await directory.sync(); }
      finally { await directory.close(); }
    } catch (cause) {
      throw Object.assign(new Error('Archive directory synchronization could not be confirmed', { cause }),
        { code: 'ARCHIVE_DIRECTORY_SYNC_UNCONFIRMED' });
    }
  } finally {
    await cleanup();
  }
}

function protectArchiveDownload(event, item, contents) {
  if (quitting || !contents || contents !== mainWindow?.webContents ||
      !isTrustedRendererDocument(contents.mainFrame?.url)) return;
  const origin = new URL(rendererUrl);
  const blobPrefix = origin.protocol === 'file:' ? 'blob:file:///' : `blob:${origin.origin}/`;
  if (!item.getURL().startsWith(blobPrefix)) return;
  const filename = path.basename(item.getFilename());
  if (!/^GenTactix_.+\.json$/u.test(filename)) return;
  const window = mainWindow;
  const showFailure = error => {
    if (!quitting && mainWindow === window && !window.isDestroyed()) {
      return dialog.showMessageBox(window, { type: 'error', ...archiveSaveFeedback(error) });
    }
  };
  let staging;
  try {
    // Let Chromium receive the Blob without opening its default save chooser.
    // Some Linux file choosers return existing files without confirmation.
    staging = fs.mkdtempSync(path.join(app.getPath('userData'), 'archive-export-'));
    const staged = path.join(staging, 'archive.json');
    item.setSavePath(staged);
    item.once('done', (_event, state) => {
      archiveSaveQueue = archiveSaveQueue.then(async () => {
        try {
          if (state === 'completed') await saveStagedArchive(window, staged, filename);
          else if (state !== 'cancelled') await showFailure();
        } catch (error) {
          await showFailure(error);
        } finally {
          await fs.promises.rm(staging, { recursive: true, force: true });
        }
      }).catch(() => {});
    });
  } catch (error) {
    event.preventDefault();
    if (staging) void fs.promises.rm(staging, { recursive: true, force: true }).catch(() => {});
    void Promise.resolve(showFailure(error)).catch(() => {});
  }
}
function validResumeId(value) {
  return typeof value === 'string' && /^[a-f0-9]{12}$/.test(value);
}
function validResumeSelection(value) {
  if (value === null || validResumeId(value)) return true;
  if (!value || typeof value !== 'object' || Object.keys(value).length !== 2 ||
      !Object.hasOwn(value, 'id') || !Object.hasOwn(value, 'archiveIdentity') || !validResumeId(value.id)) return false;
  const identity = value.archiveIdentity;
  return !!identity && typeof identity === 'object' && Object.keys(identity).length === 2 &&
    Object.hasOwn(identity, 'instance') && Object.hasOwn(identity, 'dataset_hash') &&
    typeof identity.instance === 'string' && /^[a-f0-9]{32}$/.test(identity.instance) &&
    typeof identity.dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(identity.dataset_hash);
}
function clearResumeIfSelected(expected) {
  const current = readResumeId();
  const same = (typeof current === 'string' || typeof expected === 'string')
    ? current === expected
    : current?.id === expected.id && current.archiveIdentity.instance === expected.archiveIdentity.instance &&
      current.archiveIdentity.dataset_hash === expected.archiveIdentity.dataset_hash;
  return !!same && writeResumeId(null);
}
function resumeMarker() {
  return path.join(app.getPath('userData'), 'last-session.json');
}
function readResumeId() {
  try {
    const value = JSON.parse(fs.readFileSync(resumeMarker(), 'utf8'));
    if (validResumeSelection(value)) return value;
  } catch (error) {
    // Only a truly absent marker may authorize legacy browser migration.
    if (error?.code === 'ENOENT') return undefined;
  }
  console.warn('Could not read the desktop resume marker.');
  return 'unreadable';
}
function writeResumeId(value) {
  return writeDesktopMarker(resumeMarker(), value);
}
function writeDesktopMarker(target, value) {
  const temp = target + '.' + randomUUID() + '.tmp';
  let fd;
  try {
    fd = fs.openSync(temp, 'wx', 0o600);
    try {
      fs.writeFileSync(fd, JSON.stringify(value), 'utf8');
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
    fs.renameSync(temp, target);
    return true;
  } catch {
    if (fd !== undefined) { try { fs.unlinkSync(temp); } catch { /* Best-effort cleanup. */ } }
    console.warn('Could not save a desktop state marker.');
    return false;
  }
}
function validLaunchId(id) { return typeof id === 'string' && /^[a-f0-9]{32}$/.test(id); }
function validPendingLaunch(ticket) {
  return !!ticket && typeof ticket === 'object' && Object.keys(ticket).length === 3 &&
    Object.hasOwn(ticket, 'launch_id') && validLaunchId(ticket.launch_id) &&
    Object.hasOwn(ticket, 'battle') && typeof ticket.battle === 'string' && !!ticket.battle.trim() && ticket.battle.length <= 400 &&
    Object.hasOwn(ticket, 'source_version') && (ticket.source_version === null ||
      typeof ticket.source_version === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/.test(ticket.source_version));
}
function fixedLaunchMarker() {
  return path.join(app.getPath('userData'), 'pending-fixed-launch-' + PORT + '.json');
}
function readPendingArchiveMarker(target, validTicket) {
  try {
    const value = JSON.parse(fs.readFileSync(target, 'utf8'));
    return validTicket(value) ? value : null;
  } catch (error) {
    if (error?.code !== 'ENOENT') console.warn('Could not read the pending archive marker.');
    return null;
  }
}
function readPendingLaunch() { return readPendingArchiveMarker(fixedLaunchMarker(), validPendingLaunch); }
function validPendingDocumentaryLaunch(ticket) {
  if (!ticket || typeof ticket !== 'object' || Object.keys(ticket).length !== 4 ||
      !['launch_id','battle','source_version','documentary'].every(key=>Object.hasOwn(ticket,key)) ||
      !validPendingLaunch({launch_id:ticket.launch_id,battle:ticket.battle,source_version:ticket.source_version})) return false;
  const options = ticket.documentary;
  const flags = ['use_rag', 'use_adjudicator', 'use_agent_tools', 'use_live_intel', 'persist_roles'];
  return !!options && typeof options === 'object' && Object.keys(options).length === 8 &&
    Object.hasOwn(options,'scenario') && typeof options.scenario === 'string' && !!options.scenario.trim() && options.scenario.length <= 16000 &&
    Object.hasOwn(options,'time_step') && typeof options.time_step === 'string' && !!options.time_step.trim() && options.time_step.length <= 32 &&
    Object.hasOwn(options,'agent_mode') && ['json', 'native'].includes(options.agent_mode) &&
    flags.every(name=>Object.hasOwn(options,name) && typeof options[name] === 'boolean');
}
function documentaryLaunchMarker() {
  return path.join(app.getPath('userData'), 'pending-documentary-launch-' + PORT + '.json');
}
function readPendingDocumentaryLaunch() { return readPendingArchiveMarker(documentaryLaunchMarker(), validPendingDocumentaryLaunch); }
const MAX_DOCUMENTARY_ANNOTATION_TICKETS = 256;
const validDocumentaryAnnotationKey = key => typeof key === 'string' && /^[a-f0-9]{64}$/.test(key);
function documentaryAnnotationsMarker() {
  return path.join(app.getPath('userData'), 'pending-documentary-annotations-' + PORT + '.json');
}
function readPendingDocumentaryAnnotations() {
  return readPendingArchiveMarker(documentaryAnnotationsMarker(), value => {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
    const entries = Object.entries(value);
    return entries.length <= MAX_DOCUMENTARY_ANNOTATION_TICKETS &&
      entries.every(([key, id]) => validDocumentaryAnnotationKey(key) && validLaunchId(id));
  }) ?? {};
}
function updatePendingDocumentaryAnnotation(key, id, clear = false) {
  const entries = readPendingDocumentaryAnnotations();
  if (clear && entries[key] !== id) return false;
  if (!clear && entries[key] === id) return true;
  delete entries[key];
  if (!clear) {
    entries[key] = id;
    const keys = Object.keys(entries);
    if (keys.length > MAX_DOCUMENTARY_ANNOTATION_TICKETS) delete entries[keys[0]];
  }
  return writeDesktopMarker(documentaryAnnotationsMarker(), entries);
}
function validPendingFixedImport(ticket) {
  if (!ticket || typeof ticket !== 'object') return false;
  const hasReader = Object.hasOwn(ticket,'reader');
  const hasRevision = Object.hasOwn(ticket,'revision');
  const revision = ticket.revision;
  const ordered = !hasRevision || (!!revision && typeof revision === 'object' && Object.keys(revision).length === 2 &&
    Object.hasOwn(revision,'sequence') && Number.isSafeInteger(revision.sequence) && revision.sequence > 0 &&
    revision.sequence < Number.MAX_SAFE_INTEGER && Object.hasOwn(revision,'tie') &&
    typeof revision.tie === 'string' && /^[a-f0-9]{16}$/.test(revision.tie));
  return Object.keys(ticket).length === 3 + Number(hasReader) + Number(hasRevision) && ordered &&
    (!hasReader || ticket.reader === 'dsh') &&
    Object.hasOwn(ticket, 'session_id') && validResumeId(ticket.session_id) &&
    Object.hasOwn(ticket, 'request_id') && validLaunchId(ticket.request_id) &&
    Object.hasOwn(ticket, 'dataset_hash') && typeof ticket.dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(ticket.dataset_hash);
}
function fixedImportMarker() {
  return path.join(app.getPath('userData'), 'pending-fixed-import-' + PORT + '.json');
}
function readPendingImport() { return readPendingArchiveMarker(fixedImportMarker(), validPendingFixedImport); }
function validPendingFixedDelete(ticket) {
  return !!ticket && typeof ticket === 'object' && Object.keys(ticket).length === 4 &&
    Object.hasOwn(ticket, 'session_id') && validResumeId(ticket.session_id) &&
    Object.hasOwn(ticket, 'instance') && validLaunchId(ticket.instance) &&
    Object.hasOwn(ticket, 'dataset_hash') && typeof ticket.dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(ticket.dataset_hash) &&
    Object.hasOwn(ticket, 'label') && typeof ticket.label === 'string' && ticket.label.length <= 400;
}
function fixedDeleteMarker() {
  return path.join(app.getPath('userData'), 'pending-fixed-deletes-' + PORT + '.json');
}
function readPendingFixedDeletes() {
  return readPendingArchiveMarker(fixedDeleteMarker(), values =>
    Array.isArray(values) && values.every(validPendingFixedDelete)) ?? [];
}
function updatePendingFixedDelete(ticket, keep) {
  const saved = readPendingFixedDeletes();
  const remaining = saved.filter(item => item.session_id !== ticket.session_id ||
    item.instance !== ticket.instance || item.dataset_hash !== ticket.dataset_hash);
  if (keep) remaining.push(ticket);
  else if (remaining.length === saved.length) return false;
  return writeDesktopMarker(fixedDeleteMarker(), remaining);
}
function createWindow() {
  const win = new BrowserWindow({ width: 1530, height: 980, minWidth: 900, minHeight: 650,
    title: `GenTactix-DSH ${app.getVersion()} · 历史战役推演工作台`, backgroundColor: '#071522',
    icon: path.join(__dirname, '..', 'public', 'icons', 'gentactix.png'),
    ...(CUSTOM_CHROME ? {
      titleBarStyle: 'hidden',
      titleBarOverlay: { color: TITLEBAR_COLOR, symbolColor: TITLEBAR_SYMBOL_COLOR, height: TITLEBAR_HEIGHT },
      autoHideMenuBar: true,
    } : {}),
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  mainWindow = win;
  if (CUSTOM_CHROME) {
    win.webContents.on('before-input-event', (event, input) => {
      if (input.type !== 'keyDown' || input.isAutoRepeat) return;
      const action = shortcutAction(input);
      if (action && runWindowAction(action, win, win.webContents)) event.preventDefault();
    });
  }
  const dev = process.env.VITE_DEV_SERVER_URL;
  let localUrl = null;
  if (dev && !app.isPackaged) {
    const parsed = new URL(dev);
    if (parsed.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(parsed.hostname)) localUrl = parsed.href;
  }
  win.webContents.setWindowOpenHandler(({ url }) => { openExternal(url); return { action: 'deny' }; });
  win.webContents.on('will-navigate', (event, url) => {
    if (url !== win.webContents.getURL()) { event.preventDefault(); openExternal(url); }
  });
  const localFile = path.join(__dirname, '..', 'dist', 'index.html');
  rendererUrl = localUrl || pathToFileURL(localFile).href;
  let closing = false;
  let loadGeneration = 0;
  let attemptedAt = -Infinity;
  let prompting = false;
  const available = () => !closing && !quitting && mainWindow === win && !win.isDestroyed();

  function showRendererFailure() {
    if (!available() || prompting) return;
    prompting = true;
    void dialog.showMessageBox(win, {
      type: 'error', title: 'GenTactix-DSH 窗口恢复',
      message: '工作台窗口未能正常打开',
      detail: '可以重新打开窗口。已保存的进度不受影响，尚未提交的操作不会自动重做。',
      buttons: ['重新打开', '退出应用'], defaultId: 0, cancelId: 1,
    }).then(({ response }) => {
      prompting = false;
      if (!available()) return;
      if (response === 0) {
        attemptedAt = Date.now();
        loadTrustedRenderer();
      } else win.close();
    }, () => { if (available()) win.close(); });
  }

  function loadTrustedRenderer() {
    const generation = ++loadGeneration;
    const loaded = localUrl ? win.loadURL(localUrl) : win.loadFile(localFile);
    void loaded.catch(() => {
      if (generation === loadGeneration) showRendererFailure();
    });
  }

  win.webContents.on('render-process-gone', (_event, details) => {
    if (!available() || details.reason === 'clean-exit') return;
    ++loadGeneration; // Ignore a rejected load from the now-dead renderer.
    console.error('Desktop renderer exited:', details.reason, details.exitCode);
    if (prompting) return;
    const now = Date.now();
    if (now - attemptedAt < 30_000) {
      showRendererFailure();
      return;
    }
    attemptedAt = now;
    // Only reopen the original trusted frontend. The owned backend and the
    // committed resume marker remain untouched, so no operation is replayed.
    setImmediate(() => { if (available() && !prompting) loadTrustedRenderer(); });
  });
  win.on('close', () => { closing = true; });
  win.on('closed', () => { mainWindow = null; rendererUrl = null; });
  loadTrustedRenderer();
}
if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => { if (mainWindow) { if (mainWindow.isMinimized()) mainWindow.restore(); mainWindow.focus(); } });
  app.whenReady().then(async () => {
    if (process.platform === 'linux') {
      await pruneInterruptedArchiveDownloads();
      // A disconnected export volume must not hold up the workbench.
      void pruneArchiveTargetStages(app.getPath('userData'));
      session.defaultSession.on('will-download', protectArchiveDownload);
    }
    session.defaultSession.setPermissionRequestHandler((contents, permission, callback, details) => {
      // Gesture-driven fullscreen is permitted only for the exact workbench
      // document. Keep automatic fullscreen and all other requests denied.
      callback(!quitting && permission === 'fullscreen' && !!contents && contents === mainWindow?.webContents &&
        details?.isMainFrame === true && isTrustedRendererDocument(details.requestingUrl));
    });
    const backendOrigin = new URL(BACKEND_URL).origin;
    session.defaultSession.webRequest.onBeforeSendHeaders({ urls: ['http://127.0.0.1/*'] }, (details, callback) => {
      const ourPort = new URL(details.url).origin === backendOrigin;
      const ready = backendStatus.phase === 'ready' && (backendOwner === 'external' || isRunning(backend));
      callback({ cancel: ourPort && (!ready || quitting) });
    });
    ipcMain.handle('gentactix:backend-status', event => trustedRenderer(event) ? backendStatus : null);
    ipcMain.handle('gentactix:backend-restart', (event, ...args) =>
      trustedRenderer(event) && !args.length ? restartBackend() : null);
    ipcMain.handle('gentactix:resume-read', (event, ...args) =>
      trustedRenderer(event) && !args.length ? readResumeId() : undefined);
    ipcMain.handle('gentactix:resume-write', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validResumeSelection(args[0]) && writeResumeId(args[0]));
    ipcMain.handle('gentactix:resume-clear', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && args[0] !== null &&
      validResumeSelection(args[0]) && clearResumeIfSelected(args[0]));
    ipcMain.handle('gentactix:fixed-launch-read', (event, ...args) =>
      trustedRenderer(event) && !args.length ? readPendingLaunch() : null);
    ipcMain.handle('gentactix:fixed-launch-write', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validPendingLaunch(args[0]) &&
      writeDesktopMarker(fixedLaunchMarker(), args[0]));
    ipcMain.handle('gentactix:fixed-launch-clear', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validLaunchId(args[0]) &&
      readPendingLaunch()?.launch_id === args[0] && writeDesktopMarker(fixedLaunchMarker(), null));
    ipcMain.handle('gentactix:documentary-launch-read', (event, ...args) =>
      trustedRenderer(event) && !args.length ? readPendingDocumentaryLaunch() : null);
    ipcMain.handle('gentactix:documentary-launch-write', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validPendingDocumentaryLaunch(args[0]) &&
      writeDesktopMarker(documentaryLaunchMarker(), args[0]));
    ipcMain.handle('gentactix:documentary-launch-clear', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validLaunchId(args[0]) &&
      readPendingDocumentaryLaunch()?.launch_id === args[0] && writeDesktopMarker(documentaryLaunchMarker(), null));
    ipcMain.handle('gentactix:documentary-annotation-read', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validDocumentaryAnnotationKey(args[0])
        ? readPendingDocumentaryAnnotations()[args[0]] ?? null : null);
    ipcMain.handle('gentactix:documentary-annotation-write', (event, ...args) =>
      trustedRenderer(event) && args.length === 2 && validDocumentaryAnnotationKey(args[0]) &&
      validLaunchId(args[1]) && updatePendingDocumentaryAnnotation(args[0], args[1]));
    ipcMain.handle('gentactix:documentary-annotation-clear', (event, ...args) =>
      trustedRenderer(event) && args.length === 2 && validDocumentaryAnnotationKey(args[0]) &&
      validLaunchId(args[1]) && updatePendingDocumentaryAnnotation(args[0], args[1], true));
    ipcMain.handle('gentactix:fixed-import-read', (event, ...args) =>
      trustedRenderer(event) && !args.length ? readPendingImport() : null);
    ipcMain.handle('gentactix:fixed-import-write', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validPendingFixedImport(args[0]) &&
      writeDesktopMarker(fixedImportMarker(), args[0]));
    ipcMain.handle('gentactix:fixed-import-clear', (event, ...args) => {
      if (!trustedRenderer(event) || args.length !== 2 || !validResumeId(args[0]) || !validLaunchId(args[1])) return false;
      const pending = readPendingImport();
      return pending?.session_id === args[0] && pending.request_id === args[1] &&
        writeDesktopMarker(fixedImportMarker(), null);
    });
    ipcMain.handle('gentactix:fixed-delete-read', (event, ...args) =>
      trustedRenderer(event) && !args.length ? readPendingFixedDeletes() : []);
    ipcMain.handle('gentactix:fixed-delete-write', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validPendingFixedDelete(args[0]) &&
      updatePendingFixedDelete(args[0], true));
    ipcMain.handle('gentactix:fixed-delete-clear', (event, ...args) =>
      trustedRenderer(event) && args.length === 1 && validPendingFixedDelete(args[0]) &&
      updatePendingFixedDelete(args[0], false));
    ipcMain.handle('gentactix:window-action', (event, ...args) => {
      if (!trustedRenderer(event) || args.length !== 1 || typeof args[0] !== 'string' || !WINDOW_ACTIONS.has(args[0])) return false;
      const win = BrowserWindow.fromWebContents(event.sender);
      return win ? runWindowAction(args[0], win, event.sender) : false;
    });
    if (CUSTOM_CHROME) Menu.setApplicationMenu(null);
    else installMenu();
    if (quitting) return;
    if (app.isPackaged) {
      // Give the user a visible startup state while the owned process warms up.
      // Renderer requests stay gated until that child is verified.
      createWindow();
      await connectBackend(false);
    } else {
      await connectBackend(true, false);
      if (!quitting) createWindow();
    }
  }).catch(error => { stopOwnedBackend(); dialog.showErrorBox('GenTactix-DSH 启动失败', String(error.message || error)); app.quit(); });
}
app.on('window-all-closed', () => app.quit());
app.on('before-quit', () => { quitting = true; stopOwnedBackend(true); });
