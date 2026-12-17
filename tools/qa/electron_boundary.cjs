// Exercise the actual main-process startup functions without launching a model.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const mainPath = path.resolve(__dirname, '../../frontend/electron/main.cjs');
const mainRequire = require('node:module').createRequire(mainPath);
const source = fs.readFileSync(mainPath, 'utf8');
let spawns = 0;
const app = { requestSingleInstanceLock: () => false, quit() {}, on() {} };
function context(fetch, overrides = {}) {
  const sandbox = {
    require(name) {
      if (name === 'electron') return { app: overrides.app || app };
      if (name === 'node:fs' && overrides.fs) return overrides.fs;
      if (name === 'node:child_process') return { spawn: () => { spawns++; }, spawnSync: () => { throw new Error('unexpected process probe'); } };
      return mainRequire(name);
    },
    process: { env: {} }, __dirname: path.resolve(__dirname, '../../frontend/electron'),
    fetch, AbortSignal, URL, setTimeout, console,
  };
  vm.createContext(sandbox); vm.runInContext(source, sandbox); return sandbox;
}
(async () => {
  let signalSeen = false;
  await context(async (_url, options) => {
    signalSeen = options.signal instanceof AbortSignal;
    return {ok:true, json:async () => ({engine:'deepseek-harness',status:'ok'})};
  }).startBackend(true);
  assert.equal(spawns, 0); assert(signalSeen);
  await assert.rejects(context(async () => ({ok:true,json:async () => ({service:'unrelated'})})).startBackend(), /已被其他服务占用/);
  await assert.rejects(context(async () => ({ok:false,json:async () => {throw new Error('not JSON');}})).startBackend(), /已被其他服务占用/);
  assert.equal(spawns, 0);
  let created;
  const installedApp = { ...app, isPackaged: true, getPath: kind => kind === 'exe' ? '/opt/GenTactix-DSH/gentactix-dsh' : '/home/test/.config/GenTactix-DSH' };
  const installed = context(null, { app: installedApp, fs: { ...fs,
    existsSync: () => false, accessSync: () => { throw new Error('EACCES'); },
    mkdirSync: directory => { created = directory; } } });
  assert.equal(installed.projectRoot(), '/home/test/.config/GenTactix-DSH/project');
  assert.equal(created, installed.projectRoot());
  const portable = context(null, { app: installedApp, fs: { ...fs, existsSync: () => false, accessSync() {} } });
  assert.equal(portable.projectRoot(), '/opt/GenTactix-DSH');
  const feedback = portable.archiveSaveFeedback;
  for (const [code,title] of [
    ['ARCHIVE_DESTINATION_CHANGED','目标备份已变化'], ['EEXIST','目标备份已变化'],
    ['EACCES','备份目录不可写'], ['EROFS','备份目录不可写'],
    ['ENOSPC','备份磁盘空间不足'], ['EDQUOT','备份磁盘空间不足'], ['EIO','备份磁盘写入失败'],
    ['ARCHIVE_DIRECTORY_SYNC_UNCONFIRMED','备份已保存，存储同步未确认'],
    ['ARCHIVE_DESTINATION_KIND','备份目标不可用'], ['OTHER','备份未保存'],
    ['ARCHIVE_ATOMIC_CREATE_UNAVAILABLE','此位置无法安全新建备份'],
  ]) {
    const userMessage=feedback({code,message:'/private/test-only/path'});
    assert.equal(userMessage.title,title);
    assert(!JSON.stringify(userMessage).includes('/private/'));
  }
  const syncWarning = feedback({code:'ARCHIVE_DIRECTORY_SYNC_UNCONFIRMED'});
  assert.equal(syncWarning.type,'warning');
  assert.equal(syncWarning.message,'新备份已出现在所选位置');
  console.log(JSON.stringify({existing_backend_reused:true,bounded_probe:true,foreign_service_rejected:true,invalid_health_rejected:true,installed_workspace_writable:true,portable_workspace_preserved:true}));
})().catch(error => { console.error(error); process.exitCode = 1; });
