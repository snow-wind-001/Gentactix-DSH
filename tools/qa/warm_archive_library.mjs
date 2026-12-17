import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {rename} from 'node:fs/promises';
import {join} from 'node:path';

const [module,raw]=process.argv.slice(2);
const {engine,front,api,original,peer,incoming,library,evidence,baseline}=JSON.parse(raw);
assert([front,api].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)));
assert([...original,...peer.map(row=>row.id)].every(id=>/^[a-f0-9]{12}$/.test(id)));
const total=original.length+peer.length;
const target=peer.at(-1);
const browser=await createRequire(import.meta.url)(module)[engine].launch();
const context=await browser.newContext({viewport:{width:390,height:844}});
context.setDefaultTimeout(15000);
await context.route(url=>![front,api].includes(url.origin),route=>route.abort());
const page=await context.newPage();
const listing=api+'/api/sessions';
const panel=page.getByRole('tabpanel',{name:/已保存战局/});
const row=id=>panel.locator('[data-session-id="'+id+'"]');
const refresh=page.getByRole('button',{name:'刷新存档列表',exact:true});
const search=panel.getByRole('searchbox',{name:'搜索已保存战局'});
const errors=[],writes=[],batches=[];
let gate, release;
const held=new Promise(resolve=>{release=resolve;});
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.url().startsWith(api+'/api/')&&!['GET','HEAD','OPTIONS'].includes(request.method())) writes.push(request.method());
});
const responseMatches=response=>response.url()===listing && response.request().method()==='GET';
async function read(apiUrl) {
  const response=await page.request.get(apiUrl);
  assert(response.ok());
  return response.json();
}

try {
  await page.goto(front+'/?backend='+encodeURIComponent(api));
  await page.getByRole('tab',{name:/战役资料库/}).press('End');
  await row(original[0]).waitFor();
  await refresh.and(page.locator('[aria-disabled="false"]')).waitFor();
  assert.equal((await read(api+'/api/health')).session_count,original.length);
  for (const item of peer) {
    const file=item.id+'.json';
    await rename(join(incoming,file),join(library,file));
  }
  if (baseline) {
    // The old UI can give up before eager decoding finishes. Measure that
    // same incremental request independently, without issuing it twice.
    const started=performance.now();
    const response=await page.request.get(listing,{headers:{'X-GenTactix-Session-List':'incremental'},timeout:45000});
    assert(response.ok());
    const first=await response.json();
    const elapsedMs=Math.round(performance.now()-started);
    const memory=(await read(api+'/api/health')).session_count;
    assert.equal(first.remaining_restore_count,0);
    assert.equal(first.sessions.length,total);
    assert.equal(memory,total);
    assert.deepEqual(writes,[]);
    console.log(JSON.stringify({engine,eagerlyDecoded:peer.length,firstVisible:first.sessions.length,
      firstPending:first.remaining_restore_count,loadedAfterListing:memory,elapsedMs,writes}));
  } else {
    await page.route(listing,async route=>{
      if (route.request().method()==='GET' && ++gate===2) await held;
      return route.continue();
    });
    gate=0;
    page.on('response',async response=>{
      if(responseMatches(response)&&response.ok()) {
        const value=await response.json();
        batches.push({visible:value.sessions.length,pending:value.remaining_restore_count});
      }
    });
    const [received]=await Promise.all([page.waitForResponse(responseMatches),refresh.press('Enter')]);
    assert(received.ok());
    const first=await received.json();
    const memory=(await read(api+'/api/health')).session_count;
    assert.equal(new URL(page.url()).origin,front);
    assert.equal(first.remaining_restore_count,peer.length-1);
    assert.equal(first.sessions.length,original.length+1);
    assert.equal(memory,original.length);
    assert(!first.sessions.some(item=>item.session_id===target.id));
    const widthId=target.id.toUpperCase().replace(/[0-9A-F]/g,ch=>String.fromCharCode(ch.charCodeAt(0)+0xfee0));
    await search.fill(widthId);
    await panel.getByText('当前已核验的存档中没有匹配项。',{exact:true}).waitFor();
    assert(await panel.getByText(/正在核验其余 2 份存档/).isVisible());
    if(engine==='chromium') await page.screenshot({path:join(evidence,'pending-search.png')});
    release();
    await row(target.id).waitFor();
    assert.equal(await search.inputValue(),widthId);
    await refresh.and(page.locator('[aria-disabled="false"]')).waitFor();
    assert.deepEqual(batches.map(item=>item.pending),[2,1,0]);
    assert.deepEqual(batches.map(item=>item.visible),[3,4,5]);
    assert.equal((await read(api+'/api/health')).session_count,original.length);
    await row(target.id).getByRole('button',{name:/打开战局/}).press('Enter');
    await page.locator('.workspace-clock').getByText('史料事件 67',{exact:true}).waitFor();
    const snapshot=await read(listing+'/'+target.id);
    assert.equal(snapshot.archive_identity.instance,target.instance);
    assert.equal(snapshot.turn_count,66);
    assert.equal((await read(api+'/api/health')).session_count,original.length+1);
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine,batches,loadedAfterListing:memory,onlyChosenArchiveLoaded:true,
      searchRetained:true,openedEntry:67,archiveIdentityMatched:true,writes,pageErrors:errors}));
  }
} catch(error) {
  await page.screenshot({path:join(evidence,'failed.png'),timeout:2000}).catch(()=>{});
  throw error;
} finally {
  release();
  await browser.close();
}
