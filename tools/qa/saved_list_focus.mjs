import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {front, api, engine, battle, version, out, baseline} = JSON.parse(raw);
assert([front,api].every(origin => /^http:\/\/127\.0\.0\.1:\d+$/.test(origin)));
const browser = await createRequire(import.meta.url)(modulePath)[engine].launch();
const listing = api+'/api/sessions';

async function verify(width) {
  const context = await browser.newContext({viewport:{width,height:800}});
  context.setDefaultTimeout(8000);
  await context.route(url=>url.origin!==front && url.origin!==api,route=>route.abort());
  const page = await context.newPage();
  const errors = [], writes = [];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.url());
  });
  const json = async response => {
    assert(response.ok(),response.status()+' '+response.url());
    return response.json();
  };
  const seed = () => context.request.post(listing+'/fixed-launch',{data:{
    launch_id:randomUUID().replaceAll('-',''),battle,source_version:version,
  }}).then(json);
  const row = id => page.locator('[data-session-id="'+id+'"]');
  const open = id => row(id).getByRole('button',{name:/打开战局/});
  const remove = id => row(id).getByRole('button',{name:'删除战局 '+id,exact:true});
  const search = page.getByRole('searchbox',{name:'搜索已保存战局',exact:true});
  const refresh = page.getByRole('button',{name:'刷新存档列表',exact:true});
  const dialog = page.getByRole('dialog',{name:'删除已保存战局',exact:true});
  const focus = async () => page.evaluate(() => {
    const el = document.activeElement;
    return {id:el?.id,tag:el?.tagName,archive:el?.closest('[data-session-id]')?.getAttribute('data-session-id')??null,
      label:el?.getAttribute('aria-label')};
  });
  const checkpoint = id => readFileSync(path.join(out,'session_dir',id+'.json'));
  let letResponseThrough;
  await page.route(listing,async route=>{
    if(route.request().method()==='GET' && letResponseThrough) await letResponseThrough.response;
    return route.continue();
  });
  const changeDuringRefresh = async action => {
    let release;
    const stage = {response:new Promise(resolve=>{release=resolve;})};
    letResponseThrough=stage;
    try {
      await refresh.press('Enter');
      await refresh.and(page.locator('[aria-disabled="true"]')).waitFor();
      await action();
      release();
      await refresh.and(page.locator('[aria-disabled="false"]')).waitFor();
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    } finally {
      release();
      letResponseThrough=undefined;
    }
  };

  try {
    const old=await seed(), other=await seed(), removed=await seed();
    const id=old.session_id, neighbor=other.session_id, gone=removed.session_id;
    const oldIdentity=old.archive_identity.instance;
    const backup=await context.request.get(listing+'/'+id+'/export?compact=true').then(json);
    const unchanged=checkpoint(neighbor);
    await page.goto(front+'/?backend='+encodeURIComponent(api));
    await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
    await row(id).waitFor();
    await search.fill(id);
    assert(!await row(neighbor).count());
    await changeDuringRefresh(async()=>{
      await remove(id).focus();
      assert.equal((await focus()).archive,id);
      await context.request.delete(listing+'/'+id).then(json);
      const reimported = await context.request.post(listing+'/import',{data:{export:backup}}).then(json);
      assert.equal(reimported.session_id,id);
    });
    const replacement=await context.request.get(listing+'/'+id).then(json);
    assert.notEqual(replacement.archive_identity.instance,oldIdentity);
    assert.equal(replacement.archive_identity.dataset_hash,old.archive_identity.dataset_hash);
    const replacementBytes=checkpoint(id);
    const replacedFocus=await focus();
    await page.keyboard.press('Enter');
    if(baseline){
      assert.equal(replacedFocus.archive,id,'Baseline did not keep focus on the replaced row');
      await dialog.waitFor();
      await page.screenshot({path:path.join(out,'replacement-dialog-'+width+'.png')});
      await dialog.getByRole('button',{name:'取消',exact:true}).press('Enter');
    } else {
      assert.equal(replacedFocus.id,'saved-library-search','A replaced archive did not move focus to the search');
      assert.equal(await dialog.count(),0,'Enter unexpectedly targeted the replacement archive');
      await page.getByRole('status').filter({hasText:'刚才聚焦的存档已从当前列表移除或替换'}).waitFor();
      await page.screenshot({path:path.join(out,'replacement-refocus-'+width+'.png')});
    }
    assert.equal(await search.inputValue(),id);
    await search.fill('');
    await changeDuringRefresh(async()=>{
      await open(gone).focus();
      assert.equal((await focus()).archive,gone);
      await context.request.delete(listing+'/'+gone).then(json);
    });
    await row(gone).waitFor({state:'detached'});
    const removedFocus=await focus();
    if(baseline) assert.equal(removedFocus.tag,'BODY','Baseline did not lose focus after the row was removed');
    else assert.equal(removedFocus.id,'saved-library-search','Removing a focused row left the keyboard outside the list');

    await changeDuringRefresh(async()=>{
      await open(neighbor).focus();
      await seed();
    });
    assert.equal((await focus()).archive,neighbor,'Refresh moved focus away from an unchanged archive');
    await changeDuringRefresh(async()=>{
      await search.focus();
      await page.keyboard.insertText('受降');
      await seed();
    });
    assert.equal((await focus()).id,'saved-library-search');
    assert.equal(await search.inputValue(),'受降');
    assert.deepEqual(checkpoint(neighbor),unchanged);
    assert.deepEqual(checkpoint(id),replacementBytes);
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    return {engine,width,replacedFocus,removedFocus,oldRowNotReused:!baseline,replacementStillPresent:true,
      survivingFocusPreserved:true,searchNotInterrupted:true,checkpointsUnchanged:true,browserWrites:0,pageErrors:errors};
  } catch(error) {
    await page.screenshot({path:path.join(out,'focus-failed-'+width+'.png'),timeout:3000}).catch(()=>{});
    throw error;
  } finally {await context.close();}
}

try {
  const rows=[];
  for(const width of [320,1200]) rows.push(await verify(width));
  console.log(JSON.stringify(rows));
} finally {await browser.close();}
