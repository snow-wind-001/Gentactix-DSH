import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,engine,sid,out}=JSON.parse(raw);
assert([front,api].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) && /^[a-f0-9]{12}$/.test(sid));
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch();

async function verify(width) {
  const context=await browser.newContext({viewport:{width,height:850}});
  await context.route(u=>u.origin!==front && u.origin!==api,route=>route.abort());
  const page=await context.newPage();
  let release, announce;
  const held=new Promise(resolve=>{release=resolve;});
  const requested=new Promise(resolve=>{announce=resolve;});
  const writes=[], pageErrors=[];
  page.on('pageerror',error=>pageErrors.push(error.message));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  await page.route(api+'/api/battles',async route=>{
    if(route.request().method()!=='GET') return route.continue();
    announce();
    await held;
    await route.continue();
  });
  try {
    await page.goto(front+'/?backend='+encodeURIComponent(api));
    await Promise.race([requested,page.waitForTimeout(9000).then(()=>{throw Error('No catalog request');})]);
    const tab=page.getByRole('tab',{name:/已保存战局/});
    const before=await tab.boundingBox();
    assert(before && !await page.locator('.battle-option').count(),'Catalog arrived before the click started');
    await page.evaluate(()=>{
      window.__savedTabStartup=[];
      for(const name of ['pointerdown','pointerup','click']) document.addEventListener(name,event=>{
        const hit=event.target instanceof Element ? event.target.closest('button') : null;
        window.__savedTabStartup.push({name,id:hit?.id||null,trusted:event.isTrusted});
      },{capture:true,once:true});
    });
    await page.mouse.move(before.x+2,before.y+before.height/2);
    await page.mouse.down();
    release();
    await page.locator('.battle-option').first().waitFor();
    const after=await tab.boundingBox();
    await page.mouse.up();
    const events=await page.evaluate(()=>window.__savedTabStartup);
    const selected=(await tab.getAttribute('aria-selected'))==='true';
    assert(after,'Saved archive tab disappeared after catalog loading');
    const shiftX=Math.abs(after.x-before.x), shiftY=Math.abs(after.y-before.y);
    assert(Math.max(shiftX,shiftY)<=.5 && selected && events.some(e=>e.name==='click' && e.id==='launch-tab-recent' && e.trusted),
      `${width}px saved archive tab lost its click during catalog loading: ${JSON.stringify({shiftX,shiftY,selected,events})}`);
    const row=page.locator(`[data-session-id="${sid}"]`).getByRole('button',{name:/打开战局/});
    await row.click();
    await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
    assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),sid);
    assert.deepEqual(writes,[]);
    assert.deepEqual(pageErrors,[]);
    return {engine,width,shiftX,shiftY,selected,events,restoredEntry:1,extraWrites:0,pageErrors};
  } catch (error) {
    await page.screenshot({path:path.join(out,`saved-tab-${width}-failed.png`),timeout:2500}).catch(()=>{});
    throw error;
  } finally {
    release();
    await context.close();
  }
}

try {
  const rows=[];
  for(const width of [390,1200,1440]) rows.push(await verify(width));
  console.log(JSON.stringify(rows));
} finally {await browser.close();}
