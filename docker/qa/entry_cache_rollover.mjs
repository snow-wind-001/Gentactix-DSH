import assert from 'node:assert/strict';
import {access,writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

const [module,raw]=process.argv.slice(2);
const {origin,engine,sid,folder,baseline,oldAsset,newAsset,previousPolicy}=JSON.parse(raw);
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)&&/^[a-f0-9]{12}$/.test(sid));
const browser=await createRequire(import.meta.url)(module)[engine].launch();
// Do not install Playwright network routing here: that would turn off HTTP caching.
const context=await browser.newContext({viewport:{width:1024,height:860},
  proxy:{server:'http://127.0.0.1:9',bypass:'127.0.0.1'}});
context.setDefaultTimeout(25000);
const page=await context.newPage(), writes=[], errors=[], documents=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>{
  if(request.url().startsWith(origin+'/api/')&&!['GET','OPTIONS'].includes(request.method()))
    writes.push([request.method(),new URL(request.url()).pathname]);
});
page.on('response',response=>{
  if(response.request().isNavigationRequest()&&response.url().startsWith(origin+'/')) documents.push(response.status());
});
const asset=()=>page.evaluate(()=>new URL(document.querySelector('script[type="module"][src]').src).pathname);
const entry=page.locator('.workspace-clock').getByText('史料事件 2',{exact:true});
const saved=()=>page.evaluate(()=>localStorage.getItem('gentactix-session'));

try{
  await page.goto(origin+'/');
  assert.equal(await asset(),oldAsset);
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator('[data-session-id="'+sid+'"]').getByRole('button',{name:/打开战局/}).press('Enter');
  await entry.waitFor();
  assert.equal(await saved(),sid);
  await writeFile(join(folder,'browser-ready'),'');
  const limit=Date.now()+85000;
  while(!await access(join(folder,'gateway-replaced')).then(()=>true,()=>false)){
    assert(Date.now()<limit,'Timed out waiting for the new gateway');
    await delay(150);
  }

  await page.reload({waitUntil:'load'});
  const reloaded=await asset();
  assert([oldAsset,newAsset].includes(reloaded));
  let freshUrlNeeded=false;
  if(baseline) assert.equal(reloaded,oldAsset);
  if(!baseline){
    if(reloaded===oldAsset){
      // A response cached by the old server can still be used without a
      // network visit. Explicitly request a fresh shell on the same origin.
      assert.equal(previousPolicy,'legacy');
      freshUrlNeeded=true;
      await page.goto(origin+'/?refresh='+Date.now(),{waitUntil:'load'});
    }
    assert.equal(await asset(),newAsset);
    await entry.waitFor();
    assert.equal(await saved(),sid);
    assert.equal(await page.getByTestId('startup-fallback').count(),0);
    assert.deepEqual(errors,[]);
  }
  assert.deepEqual(writes,[]);
  await writeFile(join(folder,'browser-result.json'),JSON.stringify({engine,oldAsset,assetAfterReload:reloaded,
    staleShellAfterReload:reloaded===oldAsset,freshUrlNeeded,finalAsset:await asset(),
    restoredEntry:baseline?null:2,writes,documents,pageErrors:errors})+'\n');
}finally{await browser.close();}
