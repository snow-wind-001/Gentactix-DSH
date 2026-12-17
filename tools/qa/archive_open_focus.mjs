import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import path from 'node:path';

const [module, raw] = process.argv.slice(2);
const {front, api, engine, width, out, baseline, nativeDebug} = JSON.parse(raw);
const origins = [api, nativeDebug ?? front];
assert(origins.every(value=>/^http:\/\/127\.0\.0\.1:\d+$/.test(value)) && (!nativeDebug || engine==='chromium'));
const playwright = createRequire(import.meta.url)(module);
const browser = nativeDebug ? await playwright.chromium.connectOverCDP(nativeDebug) : await playwright[engine].launch();
let page;

async function tabTo(selector, visit = () => {}) {
  for (let step=0; step<30; step++) {
    if (await page.evaluate(s=>document.activeElement?.matches(s)===true,selector)) return;
    await page.keyboard.press('Tab');
    visit(await page.evaluate(()=>!!document.activeElement?.closest('.launch-map')));
  }
  assert.fail(`Tab did not reach ${selector}`);
}

async function launcherKeyboard(width, writes) {
  const heading='#scenario-title';
  const map='.launch-map .map-fill.leaflet-container';
  const cover='.launch-map[inert]';
  const catalog='.catalog-body input[aria-label="搜索战役"]';
  const read='.selection-summary button';
  const version='#replay-source-version:enabled';
  const focus = async selector => {
    try { await page.waitForFunction(s=>document.activeElement?.matches(s)===true,selector); }
    catch (cause) {
      const active=await page.evaluate(()=>document.activeElement?.tagName+'#'+document.activeElement?.id);
      throw new Error(`Focus did not reach ${selector}; active element is ${active}`,{cause});
    }
  };
  const enter = () => page.keyboard.press('Enter');
  const narrow=width===390;
  let initialMapStops=0;
  await page.locator(map).waitFor();
  await page.locator('.battle-option').first().waitFor();
  if (narrow) {
    await tabTo('button[aria-label="收起想定窗口"]',inMap=>{if(inMap)initialMapStops++;});
    assert.equal(initialMapStops,0,'Tab entered covered overview-map controls');
    await enter();
    await focus(map);
    await tabTo('.launch-map .leaflet-control-zoom-in');
    await tabTo('[aria-label="应用菜单"] button.active');
    await enter();
    await focus(heading);
  } else {
    await tabTo(map);
    initialMapStops=1;
    await page.setViewportSize({width:390,height:844});
    await focus(heading);
    await page.locator(cover).waitFor();
    await page.setViewportSize({width,height:844});
    await page.locator(cover).waitFor({state:'detached'});
    await focus(heading);
  }
  await tabTo(catalog);
  await page.keyboard.insertText('万家岭');
  await page.locator('.battle-option strong').filter({hasText:'万家岭'}).first().waitFor();
  await tabTo('.battle-option');
  await enter();
  assert(await page.evaluate(()=>document.activeElement?.getAttribute('aria-pressed')==='true'));
  await tabTo(read);
  await enter();
  await focus(heading);
  assert.equal(await page.locator(heading).textContent(),'确认想定参数');
  assert.equal(await page.locator('#draft-executor').inputValue(),'source');
  await page.waitForFunction(()=>!!document.querySelector('#replay-source-version:enabled')?.value);
  await tabTo(version);
  const defaultVersion=await page.locator(version).inputValue();
  await page.keyboard.press('ArrowDown');
  const selectedVersion=await page.locator(version).inputValue();
  assert(selectedVersion && selectedVersion!==defaultVersion,'Keyboard did not change the readable archive edition');
  await tabTo('.scenario-window .window-footer button:first-child');
  assert.equal(await page.evaluate(()=>document.activeElement?.textContent),'返回选择');
  await enter();
  await focus(read);
  assert.equal(await page.locator(catalog).inputValue(),'万家岭');
  assert(await page.locator('.battle-option[aria-pressed="true"]').isVisible());
  await enter();
  await focus(heading);
  assert.equal(await page.locator(version).inputValue(),selectedVersion,'Returning lost the chosen readable edition');
  await page.screenshot({path:path.join(out,'launcher-edition-focus.png')});
  assert.deepEqual(writes,[]);
  await tabTo('[data-testid="launch-start"]');
  return {initialMapStops, mapFocusRecoveredOnResize:!narrow, overviewRestoredAfterCollapse:narrow,
          configureHeadingFocused:true, selectedButtonRefocused:true, beforeLaunchWrites:writes.length,
          defaultVersion, selectedVersion};
}

try {
  const context = nativeDebug ? browser.contexts()[0] : await browser.newContext({viewport:{width,height:844}});
  context.setDefaultTimeout(12000);
  if (nativeDebug) {
    page = context.pages().find(candidate=>candidate.url().startsWith('file://'));
    assert(page && await page.evaluate(()=>window.gentactix?.backendUrl)===api,'Use the owned Electron renderer');
    await page.waitForFunction(width=>innerWidth===width,width);
  } else {
    await context.route(url=>!origins.includes(url.origin), route=>route.abort());
    page = await context.newPage();
  }
  const writes=[], pageErrors=[];
  page.on('pageerror',e=>pageErrors.push(e.message));
  page.on('request', req=>{
    if(req.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(req.method()))
      writes.push(new URL(req.url()).pathname);
  });
  const button = (scope,name) => scope.getByRole('button',{name,exact:true});
  const summary = page.locator('.workspace-clock');
  const advance = button(page,'推进下一史料事件');
  const focusState = () => page.evaluate(()=>{
    const active=document.activeElement;
    return {tag:active?.tagName, summary:active?.matches('.workspace-clock')===true,
            label:active?.getAttribute('aria-label') ?? null};
  });
  if (!nativeDebug) await page.goto(front+'/?backend='+encodeURIComponent(api));
  let keyboard;
  if (!nativeDebug && !baseline) keyboard=await launcherKeyboard(width,writes);
  else {
    await page.getByRole('textbox',{name:'搜索战役'}).fill('万家岭');
    await page.locator('.battle-option').first().press('Enter');
    await button(page,'阅读固定史料').press('Enter');
  }
  const start = button(page,'进入回溯分析');
  await page.waitForFunction(()=>!document.querySelector('[data-testid="launch-start"]')?.disabled);
  const [created] = await Promise.all([
    page.waitForResponse(r=>r.url()===api+'/api/sessions/fixed-launch' && r.request().method()==='POST'),
    keyboard ? page.keyboard.press('Enter') : start.press('Enter'),
  ]);
  assert(created.ok());
  const archive = await created.json();
  if(keyboard) {
    keyboard.submittedVersion=created.request().postDataJSON().source_version;
    assert.equal(keyboard.submittedVersion,keyboard.selectedVersion);
    keyboard.savedVersion=archive.war_state?.historical_initial?.version;
    assert.equal(keyboard.savedVersion,keyboard.selectedVersion);
  }
  const {session_id:id} = archive;
  assert(/^[a-f0-9]{12}$/.test(id));
  await summary.getByText('史料事件 1',{exact:true}).waitFor();
  await advance.and(page.locator('button:enabled')).waitFor();
  let first = await focusState();
  const assertSummary = async n => {
    await page.waitForFunction(()=>document.activeElement?.matches('.workspace-clock'));
    const focus=await focusState();
    assert(focus.label?.includes(`史料事件 ${n}`),'Focus does not identify the saved reading position');
    const savedDate=await summary.getAttribute('title');
    if (savedDate) assert(focus.label.includes(savedDate),'The reading date is not part of the summary label');
    if (nativeDebug) {
      const accessibility=await summary.ariaSnapshot();
      assert(accessibility.includes(`group "${focus.label}"`),'The Electron accessibility tree does not expose the focused group name');
      focus.ariaGroupVerified=true;
    }
    return focus;
  };
  if (!baseline) {
    first = await assertSummary(1);
    // On the non-action summary, a second Enter must not advance the archive.
    await page.keyboard.press('Enter');
    assert.deepEqual(writes,['/api/sessions/fixed-launch']);
    await page.keyboard.press('Tab');
    assert(await advance.evaluate(node=>document.activeElement===node),'Tab did not reach the next-event button');
    await page.keyboard.press('Enter');
  } else await advance.press('Enter');
  await summary.getByText('史料事件 2',{exact:true}).waitFor();
  const manager = async () => {
    const controls = button(page,'阅读操作');
    if (await controls.getAttribute('aria-expanded')!=='true') await controls.press('Enter');
    await button(page.getByRole('navigation',{name:'工作台菜单'}),'想定管理').and(page.locator('button:enabled')).press('Enter');
    await page.getByRole('navigation',{name:'应用菜单'}).waitFor();
  };
  await manager();
  await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
  await page.locator(`[data-session-id="${id}"]`).getByRole('button',{name:/打开战局/}).press('Enter');
  await summary.getByText('史料事件 2',{exact:true}).waitFor();
  const reopened = baseline ? await focusState() : await assertSummary(2);
  await manager();
  await button(page,'返回当前战局').press('Enter');
  await summary.getByText('史料事件 2',{exact:true}).waitFor();
  const returned = baseline ? await focusState() : await assertSummary(2);
  let modalFocusPreserved;
  if (!baseline) {
    await manager();
    await page.getByRole('tab',{name:/已保存战局/}).press('Enter');
    const url=api+`/api/sessions/${id}`;
    let gotRequest, release;
    const requested = new Promise(resolve=>{gotRequest=resolve;});
    const held = new Promise(resolve=>{release=resolve;});
    await page.route(url,async route=>{gotRequest(); await held; await route.continue();},{times:1});
    const modal = page.getByRole('dialog',{name:'DSH · LLM配置'});
    const done = button(modal,'完成');
    try {
      await page.locator(`[data-session-id="${id}"]`).getByRole('button',{name:/打开战局/}).press('Enter');
      await Promise.race([requested,page.waitForTimeout(6000).then(()=>{throw Error('Manual archive read did not start');})]);
      await button(page,'模型配置').press('Enter');
      await done.focus();
    } finally { release(); }
    await page.getByTestId('map-workbench').waitFor();
    modalFocusPreserved = await done.evaluate(node=>document.activeElement===node);
    assert(modalFocusPreserved,'Archive activation took focus from the open modal');
    await done.press('Enter');
  }
  const state = await (await page.request.get(api+'/api/health')).json();
  assert(!state.harness_started);
  assert.deepEqual(writes,['/api/sessions/fixed-launch',`/api/sessions/${id}/next`]);
  assert.deepEqual(pageErrors,[]);
  console.log(JSON.stringify({engine,width,baseline,id,nativeRenderer:!!nativeDebug,first,reopened,returned,
    tabReachedAdvance:!baseline, reopenedAtSavedEntry:2, modalFocusPreserved, launcherKeyboard:keyboard, writes, pageErrors}));
} catch(error) {
  if(page) await page.screenshot({path:path.join(out,'focus-failure.png')}).catch(()=>{});
  throw error;
} finally { await browser.close(); }
