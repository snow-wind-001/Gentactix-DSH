import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {injectWebBootstrap} from '../inject_web_bootstrap.mjs';

const source = readFileSync(new URL('../../frontend/index.html',import.meta.url),'utf8');
const marker = '<!-- gentactix:container-bootstrap -->';

test('container HTML loads the same-origin script before the app and keeps the load recovery link',()=>{
  const result = injectWebBootstrap(source);
  const script = '<script src="/container-config.js"></script>';
  assert.equal(result,source.replace(marker,script));
  assert(result.includes('data-testid="startup-fallback"'));
  assert(result.includes('重新载入页面'));
  assert(result.indexOf(script)<result.indexOf('<script type="module"'));
  assert(!source.includes('/container-config.js'));
});

test('missing or ambiguous container bootstrap fails the build',()=>{
  assert.throws(()=>injectWebBootstrap(source.replace(marker,'')),/unused bootstrap marker/);
  assert.throws(()=>injectWebBootstrap(source+marker),/unused bootstrap marker/);
  assert.throws(()=>injectWebBootstrap(injectWebBootstrap(source)),/unused bootstrap marker/);
});
