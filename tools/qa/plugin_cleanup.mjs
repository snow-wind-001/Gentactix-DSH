/** Local lifecycle fixtures. No model, external network, tools or simulator. */
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { randomUUID } from 'node:crypto';
import { apply } from '../../plugins/dsh-gentactix/index.mjs';

const dir = await mkdtemp(join(tmpdir(), 'gentactix-cleanup-'));
const token = randomUUID();
process.env.GENTACTIX_CONTROL_TOKEN = token;
process.env.GENTACTIX_TOOL_BRIDGE = 'http://127.0.0.1:1';
process.env.GENTACTIX_CONTROL_FILE = join(dir, 'ready.json');
const events = new Map(), live = new Map(), disposed = [], masks = new Set();
const parent = 'gentactix-notebook';
live.set(parent, { session: { id: parent, header: {}, snapshotEvents: () => [{ type: 'turn/end' }] } });
function release(agent) {
  live.delete(agent.session.id);
  events.get('agent/disposed')?.({ agent });
}
const ctx = {
  on(key, callback) { events.set(key, callback); return () => events.delete(key); },
  tools: { register: () => () => {} },
  agents: {
    get: id => live.get(id),
    async create({ sessionId: id }) {
      assert(!live.has(id));
      const agent = {
        session: { id, header: {}, snapshotEvents: () => [] },
        ctx: { tools: { restrict() {
          masks.add(agent);
          return () => masks.delete(agent);
        } } },
        followup() {},
        async whenIdle() {
          if (id.endsWith('-idle')) throw Error('idle failure');
          if (id.endsWith('-external')) release(agent);
        },
      };
      live.set(id, agent);
      events.get('agent/created')({ agent });
      return { agent, async dispose() {
        disposed.push(id);
        if (id.endsWith('-retry') && disposed.filter(key => key === id).length === 1)
          throw Error('still registered');
        release(agent);
        if (id.endsWith('-throw')) throw Error('dispose failure');
      } };
    },
  },
};

let failed = 0;
async function check(name, test) {
  try { await test(); console.log('PASS', name); }
  catch (error) { failed++; console.error('FAIL:', name, error.message); }
}
try {
  apply(ctx);
  let address;
  for (let i = 0; i < 100; i++) {
    try { address = JSON.parse(await readFile(process.env.GENTACTIX_CONTROL_FILE, 'utf8')); break; }
    catch { await new Promise(resolve => setTimeout(resolve, 10)); }
  }
  assert(address);
  async function call(path, body) {
    const response = await fetch('http://127.0.0.1:' + address.port + path, {
      method: 'POST', headers: { Authorization: 'Bearer ' + token, Connection: 'close' },
      body: JSON.stringify(body), signal: AbortSignal.timeout(2500),
    });
    return { status: response.status, data: await response.json() };
  }
  const valid = { allowed_tools: [] }, invalid = { allowed_tools: 'invalid' };
  const fork = (id, policy = valid) => call('/fork-run', { session_id: id, parent_session_id: parent,
    boundary: 0, prompt: '公开笔记', policy });
  const create = (id, policy = valid) => call('/unit-session', { session_id: id, operation: 'create', policy });
  for (const [suffix, code] of [['ok', 200], ['idle', 400], ['external', 200], ['invalid', 400]]) {
    await check('fork ' + suffix, async () => {
      const id = 'gentactix-note-' + suffix;
      const reply = await fork(id, suffix === 'invalid' ? invalid : valid);
      assert.equal(reply.status, code);
      assert(!live.has(id), 'child still live');
      assert.equal(disposed.filter(key => key === id).length, suffix === 'external' ? 0 : 1);
      assert(![...masks].some(agent => agent.session.id === id));
    });
  }
  await check('rejected creation', async () => {
    const id = 'gentactix-unit-note';
    assert.equal((await create(id, invalid)).status, 400);
    assert(!live.has(id), 'child still live');
  });
  await check('single reply on dispose exception', async () => {
    const reply = await fork('gentactix-note-throw');
    assert.equal(reply.status, 400);
    assert.equal(reply.data.error, 'dispose failure');
    assert.equal((await call('/health', {})).status, 200);
  });
  await check('retry when registry keeps a live handle', async () => {
    const id = 'gentactix-unit-retry';
    assert.equal((await create(id)).status, 200);
    const close = () => call('/unit-session', { session_id: id, operation: 'dispose' });
    assert.equal((await close()).status, 400);
    assert.equal((await close()).status, 200);
    assert(!live.has(id));
  });
  await check('repeated cleanup and policy release', async () => {
    const id = 'gentactix-note-repeated';
    for (let i = 0; i < 50; i++) {
      assert.equal((await fork(id, { allowed_tools: [], max_tokens: 23 })).status, 200);
      const config = await events.get('agent/request')({ agent: { session: { id } } }, async () => ({}));
      assert.deepEqual(config, {});
      assert(!live.has(id));
    }
    assert.equal(disposed.filter(key => key === id).length, 50);
  });
  await check('shutdown after one disposer rejects', async () => {
    for (const name of ['throw', 'second']) assert.equal((await create('gentactix-unit-' + name)).status, 200);
    await assert.rejects(events.get('dispose')(), /dispose failure/);
    assert.deepEqual([...live.keys()], [parent]);
    assert.equal(masks.size, 0);
    await assert.rejects(call('/health', {}), error => error.cause?.code === 'ECONNREFUSED');
  });
} finally {
  await rm(dir, { recursive: true, force: true });
}
if (failed) process.exit(1);
