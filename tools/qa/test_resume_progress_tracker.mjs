import assert from 'node:assert/strict';
import {installResumeProgress} from './archive_resume_mirror_browser.js';

const api='http://127.0.0.1:12112';
const address=api+'/api/sessions/abcde1234567/progress';
function document() {
  globalThis.window={fetch:async (_,options)=>new Response('fixture', {status:options?.status ?? 200})};
  installResumeProgress(api);
  return window;
}

const previous=document();
const abandoned=await previous.fetch(address);
assert.deepEqual(previous.__qaResumeProgress(address),{pending:1,completed:0},'Headers alone are not completion');
const current=document();
assert.deepEqual(current.__qaResumeProgress(address),{pending:0,completed:0},'No pending requests carry over on navigation');
await abandoned.text();
assert.deepEqual(current.__qaResumeProgress(address),{pending:0,completed:0},'Retired body reads must not count');

await (await current.fetch(address,{method:'OPTIONS'})).text();
await (await current.fetch(address.replace('abcde1234567','1bcde1234567'))).text();
await (await current.fetch(address,{status:502})).text();
assert.deepEqual(current.__qaResumeProgress(address),{pending:0,completed:0},'Wrong requests and failed reads must not count');
const consumed=await current.fetch(address);
const next=await current.fetch(address);
assert.equal(await consumed.text(),'fixture');
assert.deepEqual(current.__qaResumeProgress(address),{pending:1,completed:1},'Another unfinished request still prevents unloading');
await next.text();
assert.deepEqual(current.__qaResumeProgress(address),{pending:0,completed:2});
