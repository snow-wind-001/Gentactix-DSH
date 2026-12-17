import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
import path from 'node:path';

const [modulePath, raw] = process.argv.slice(2);
const {api,debug,uri,owner,bounds,archive,python,out} = JSON.parse(raw);
assert([api,debug].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) && /^file:\/\/\//.test(uri));
assert(Number.isInteger(owner) && owner>1 && /^[a-f0-9]{12}$/.test(archive));
assert(/^0x[0-9a-f]+$/.test(bounds.window) && /^:\d+$/.test(process.env.DISPLAY));
const pw = createRequire(import.meta.url)(modulePath);
const browser = await pw.chromium.connectOverCDP(debug);
const page = browser.contexts()[0].pages().find(candidate=>candidate.url()===uri);
assert(page && await page.evaluate(()=>window.gentactix?.backendUrl)===api);
const send = key => execFileSync(python,['-c',
  'import os,sys; from tools.qa.x11_native_save import reader_menu_shortcut; reader_menu_shortcut(os.environ,int(sys.argv[1]),sys.argv[2],sys.argv[3])',
  String(owner),bounds.window,key]);
const box=page.locator('.scenario-window');
const collapse=page.getByRole('button',{name:'收起想定窗口',exact:true});
const settings=page.getByRole('dialog',{name:/LLM配置/});
const importer=page.getByRole('dialog',{name:'导入已保存战局',exact:true});
const entry=page.locator('.workspace-clock').getByText('史料事件 1',{exact:true});
const titleFocused=()=>page.waitForFunction(()=>document.activeElement?.id==='scenario-title');
const writes=[], errors=[];
page.on('request',r=>{
  if(r.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(r.method())) writes.push(r.method());
});
page.on('pageerror',e=>errors.push(e.message));

try {
  await page.waitForFunction(w=>innerWidth===w,bounds.width);
  await collapse.click();
  await box.waitFor({state:'hidden'});
  send('comma');
  await settings.waitFor();
  const model=page.locator('#llm-model:enabled');
  await model.waitFor();
  await model.focus();
  const duplicateRead=page.waitForRequest(r=>r.method()==='GET' && r.url()===api+'/api/llm/config',
                                          {timeout:750}).catch(()=>null);
  send('comma');
  assert.equal(await duplicateRead,null,'Ctrl+, repeated the configuration read');
  assert(await model.evaluate(node=>node===document.activeElement),'Ctrl+, disturbed the active input');
  const refresh=page.waitForRequest(r=>r.url()===api+'/api/sessions',{timeout:700}).catch(()=>null);
  send('n');
  assert.equal(await refresh,null,'Ctrl+N bypassed the settings modal');
  assert(await settings.isVisible() && !await box.isVisible());
  assert(await settings.evaluate(node=>node.contains(document.activeElement)));
  await settings.getByRole('button',{name:'完成',exact:true}).click();
  await settings.waitFor({state:'hidden'});
  await page.getByRole('button',{name:'导入战局',exact:true}).click();
  await importer.waitFor();
  const blockedRead=page.waitForRequest(r=>r.method()==='GET' && r.url()===api+'/api/llm/config',
                                        {timeout:750}).catch(()=>null);
  send('comma');
  assert.equal(await blockedRead,null,'Ctrl+, read settings behind the import modal');
  assert(await importer.isVisible() && !await settings.isVisible());
  assert.equal(await page.locator('dialog[open]').count(),1);
  assert(await importer.evaluate(node=>node.contains(document.activeElement)));
  await importer.getByRole('button',{name:'取消',exact:true}).click();
  await importer.waitFor({state:'hidden'});
  send('n');
  await box.waitFor();
  await titleFocused();

  await page.getByRole('textbox',{name:'搜索战役'}).fill('受降总览');
  await page.locator('.battle-option').first().click();
  await page.getByRole('button',{name:'阅读固定史料',exact:true}).click();
  const version=page.locator('#replay-source-version');
  await page.waitForFunction(()=>!!document.querySelector('#replay-source-version:enabled')?.value);
  const options=await version.locator('option').evaluateAll(nodes=>nodes.map(node=>node.value).filter(Boolean));
  assert(options.length>1,'Expected at least two readable archive editions');
  const edition=options.find(item=>item!==options[0]);
  await version.selectOption(edition);
  await collapse.click();
  await box.waitFor({state:'hidden'});
  send('n');
  await box.waitFor();
  await titleFocused();
  assert.equal(await version.inputValue(),edition,'Reopening changed the draft archive edition');
  await page.getByRole('button',{name:'返回选择',exact:true}).click();
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator(`[data-session-id="${archive}"]`).getByRole('button',{name:/打开战局/}).click();
  await entry.waitFor();
  send('n');
  await box.waitFor();
  await titleFocused();
  await page.getByRole('button',{name:'返回当前战局',exact:true}).click();
  await entry.waitFor();
  assert.equal(await page.evaluate(()=>localStorage.getItem('gentactix-session')),archive);
  assert.deepEqual(writes,[]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({opensSettings:true, modalStayedOpen:true, reopenedCollapsedLauncher:true,
    duplicateSettingsRead:false, settingsInputKeptFocus:true, importerStayedOpen:true, stackedSettingsDialog:false,
    titleFocused:true, draftEditionPreserved:true, returnedToOriginalArchive:true, writes, pageErrors:errors}));
} catch(error) {
  await page.screenshot({path:path.join(out,'native-shortcut-failure.png'),timeout:2500}).catch(()=>{});
  throw error;
} finally {await browser.close();}
