/** Exercise the local JSON transport using public text and an empty runtime. */
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import http from 'node:http';
import { randomUUID } from 'node:crypto';
import { apply } from '../../plugins/dsh-gentactix/index.mjs';

const paired = process.argv.includes('--paired');
const token = paired ? process.env.GENTACTIX_CONTROL_TOKEN : randomUUID();
const dir = await mkdtemp(join(tmpdir(), 'gentactix-json-'));
if (!paired) {
  process.env.GENTACTIX_CONTROL_TOKEN = token;
  process.env.GENTACTIX_TOOL_BRIDGE = 'http://127.0.0.1:1';
  process.env.GENTACTIX_CONTROL_FILE = join(dir, 'ready.json');
}
const events = new Map();
let failed = 0;
async function check(name, test) {
  try { await test(); console.log('PASS', name); }
  catch (error) { failed++; console.error('FAIL:', name, error.message.slice(0, 140)); }
}
function padded(bytes) {
  const id = 'gentactix-资料';
  const extra = bytes - Buffer.byteLength(JSON.stringify({ session_id: id, note: '' }));
  return { session_id: id, note: '文'.repeat(Math.floor(extra / 3)) + 'x'.repeat(extra % 3) };
}
try {
  apply({
    on(key, callback) { events.set(key, callback); return () => events.delete(key); },
    tools: { register: () => () => {} },
    agents: { get: () => undefined },
  });
  let port;
  for (let i = 0; i < 100; i++) {
    try { ({ port } = JSON.parse(await readFile(process.env.GENTACTIX_CONTROL_FILE, 'utf8'))); break; }
    catch { await new Promise(resolve => setTimeout(resolve, 10)); }
  }
  assert(port);
  function post(bytes, cut = bytes.length) {
    return new Promise((resolve, reject) => {
      const req = http.request({ host: '127.0.0.1', port, method: 'POST', path: '/session-state',
        headers: { Authorization: 'Bearer ' + token, Connection: 'close' },
        signal: AbortSignal.timeout(5000) }, res => {
        let raw = '';
        res.setEncoding('utf8');
        res.on('data', fragment => { raw += fragment; });
        res.on('end', () => resolve({ status: res.statusCode, data: JSON.parse(raw) }));
      });
      req.on('error', reject);
      if (cut === bytes.length) req.end(bytes);
      else {
        req.write(bytes.subarray(0, cut));
        setTimeout(() => req.end(bytes.subarray(cut)), 30);
      }
    });
  }
  await check('split UTF-8', async () => {
    const id = 'gentactix-资料📖';
    const data = Buffer.from(JSON.stringify({ session_id: id }));
    for (const char of ['资', '📖']) {
      const result = await post(data, data.indexOf(char) + 1);
      assert.equal(result.status, 200);
      assert.equal(result.data.session_id, id);
    }
  });
  await check('invalid UTF-8', async () => {
    const data = Buffer.from(JSON.stringify({ session_id: 'gentactix-资料' }));
    data[data.indexOf('资')] = 255;
    assert.equal((await post(data)).status, 400);
  });
  await check('control request 4,000,000 bytes', async () => {
    const payload = padded(4_000_000);
    const result = await post(Buffer.from(JSON.stringify(payload)));
    assert.equal(result.status, 200);
    assert.equal(result.data.session_id, payload.session_id);
  });
  await check('control request 4,000,001 bytes', async () => {
    assert.equal((await post(Buffer.from(JSON.stringify(padded(4_000_001))))).status, 400);
  });
  await check('callback 2,000,000 and 2,000,001 bytes', async () => {
    const { encodeCallback } = await import('../../plugins/dsh-gentactix/bridge-json.mjs');
    assert.equal(Buffer.byteLength(encodeCallback(padded(2_000_000))), 2_000_000);
    assert.throws(() => encodeCallback(padded(2_000_001)), /2000000/);
    if (paired) {
      const url = process.env.GENTACTIX_TOOL_BRIDGE;
      assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/);
      const reply = await fetch(url + '/tool', {
        method: 'POST', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: encodeCallback(padded(2_000_000)), signal: AbortSignal.timeout(7500),
      });
      assert.equal(reply.status, 200);
      assert.deepEqual(await reply.json(), { session_id: 'gentactix-资料', live: false });
    }
  });
} finally {
  await events.get('dispose')?.();
  await rm(dir, { recursive: true, force: true });
}
if (failed) process.exitCode = 1;
