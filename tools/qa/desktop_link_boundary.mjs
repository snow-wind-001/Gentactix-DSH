/** Run the actual entry modules with a closed app and a recording OS adapter. */
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';

function load(name, port, refuse = false) {
  const path = new URL('../../frontend/electron/' + name + '.cjs', import.meta.url);
  const localRequire = createRequire(path);
  const opened = [], notices = [];
  let published;
  const electron = {
    app: { requestSingleInstanceLock:()=>false, quit(){}, on(){} },
    contextBridge: {exposeInMainWorld(key,value) { assert.equal(key, 'gentactix'); published = value; }},
    shell: {async openExternal(link) {
      opened.push(link);
      if (refuse) throw Error('No application');
    }},
    dialog: {async showMessageBox(...args) { notices.push(args.at(-1)); return {response:0}; }},
  };
  const context = {
    require: module => module==='electron' ? electron : localRequire(module),
    process: {env:port===undefined?{}:{GENTACTIX_PORT:port},platform:'linux'},
    __dirname: fileURLToPath(new URL('.',path)), URL, console,
  };
  const exports = name === 'main' ?
    '\nmainWindow={isDestroyed:()=>false}; globalThis.testMain = {BACKEND_URL,openExternal};' : '';
  runInNewContext(readFileSync(path,'utf8') + exports, context, {filename:path.pathname});
  return {main:context.testMain, published, opened, notices};
}

let failures = 0;
async function check(label, fn) {
  try { await fn(); console.log('PASS', label); }
  catch (error) { failures++; console.error('FAIL:', label, String(error).slice(0,120)); }
}
for (const port of [undefined,'','1','80','443','8700','08700','12345','65535']) {
  await check('port '+JSON.stringify(port), () => {
    const expected = 'http://127.0.0.1:'+Number(port||8700);
    assert.equal(load('main',port).main.BACKEND_URL, expected);
    assert.equal(load('preload',port).published.backendUrl, expected);
  });
}
for (const port of ['0','00000','65536','99999','000001','1.0',' 80','80 ','-1','+1','8000x','abc']) {
  await check('reject '+JSON.stringify(port), () => {
    for (const name of ['main','preload']) assert.throws(()=>load(name,port), /Invalid backend port/, name);
  });
}
await check('allowed source', async () => {
  const {main,opened,notices} = load('main');
  await main.openExternal('https://github.com/example');
  assert.deepEqual(opened,['https://github.com/example']);
  assert.equal(notices.length,0);
});
await check('unavailable source gives feedback', async () => {
  const {main,opened,notices} = load('main');
  await main.openExternal('https://example.invalid/record?query=private#page=2');
  assert.equal(opened.length,0);
  assert.equal(notices.length,1);
  assert(!JSON.stringify(notices).includes('private'));
});
await check('unsupported and malformed references', async () => {
  const {main,opened} = load('main');
  for (const input of ['mailto:editor@example.invalid','纸本第七页','https://reader@github.com/path','https://github.com:8642/']) {
    await main.openExternal(input);
  }
  assert.equal(opened.length,0);
});
if (process.argv.includes('--with-os-refusal')) {
  await check('OS refusal gives feedback', async () => {
    const {main,opened,notices} = load('main',undefined,true);
    await main.openExternal('https://github.com/');
    assert.equal(opened.length,1);
    assert.equal(notices.length,1);
  });
}
if (failures) process.exitCode = 1;
