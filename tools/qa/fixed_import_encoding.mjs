import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [modulePath,input]=process.argv.slice(2);
const {engine,front,api,folder,baseline}=JSON.parse(input);
const origins=new Set([front,api]);
const assert=(value,message)=>{if(!value) throw Error(message);};
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)),'Use isolated local servers');
const playwright=createRequire(import.meta.url)(modulePath);
const browser=await playwright[engine].launch({headless:true});
try {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  const errors=[],writes=[];
  page.on('pageerror',error=>errors.push(error.name));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/') && request.method()==='POST') writes.push(new URL(request.url()).pathname);
  });
  const importPath='/api/sessions/import';
  async function fixture(advance){
    const made=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:crypto.randomUUID().replaceAll('-',''),
      battle:'抗日战争-全面反攻与受降总览-1945.08至1945.09',source_version:'1.4.0'}});
    assert(made.ok(),'Could not open the fixed public-source fixture');
    const id=(await made.json()).session_id;
    const path='/api/sessions/'+id;
    if(advance) assert((await page.request.post(api+path+'/next',{data:{expected_turn:0}})).ok(),'Could not save entry 2');
    return {id,path,disk:join(folder,'session_dir',id+'.json')};
  }
  const earlier=await fixture(false), target=await fixture(true);
  const original=await readFile(earlier.disk);
  const exported=await page.request.get(api+target.path+'/export');
  assert(exported.ok(),'The portable V1 archive could not be exported');
  const document=await exported.json();
  const scenario=document.session.scenario_input;
  const raw=Buffer.from(JSON.stringify(document));
  const invalid=Buffer.from(raw);
  const prefix=Buffer.from('"scenario_input":"');
  const firstByte=raw.indexOf(prefix)+prefix.length;
  assert(raw.indexOf(prefix)>=0 && raw[firstByte]>=0xc0 && document.format==='gentactix-session-v1',
    'Fixture must contain a multibyte character in the original description');
  invalid[firstByte]=0xff;
  assert((await page.request.delete(api+target.path)).ok(),'Could not release the fixture ID for import');
  await page.goto(front+'/?backend='+api);
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="'+earlier.id+'"]').locator('.open-battle').click();
  await page.getByTestId('top-controls').click();
  await page.getByRole('navigation',{name:'工作台菜单'}).getByRole('button',{name:'导入战局',exact:true}).click();
  const dialog=page.getByRole('dialog',{name:'导入已保存战局'});
  const file=dialog.getByLabel('战局 JSON 文件',{exact:true});
  const confirm=dialog.getByTestId('import-confirm');
  const preview=dialog.getByTestId('import-preview');
  const error=dialog.getByTestId('import-error');
  const choose=(picker,name,buffer)=>picker.setInputFiles({name,mimeType:'application/json',buffer});
  await choose(file,'portable.json',invalid);
  if(baseline) {
    await preview.getByRole('heading',{name:/�/}).waitFor();
    await confirm.click();
    await dialog.waitFor({state:'hidden'});
    const stored=await (await page.request.get(api+target.path)).json();
    assert(stored.scenario!==scenario && stored.scenario.includes('�') && stored.turn_count===1 && !errors.length,
      'Baseline did not silently persist the altered text');
    console.log(JSON.stringify({engine,malformedFilePreviewed:true,malformedFileCommitted:true,scenarioChanged:true,pageErrors:errors}));
  } else {
    await error.filter({hasText:'文件不是有效的 UTF-8'}).waitFor();
    assert(await confirm.isDisabled() && !await preview.count() && await file.inputValue()==='' && !writes.length,
      'Invalid UTF-8 remained confirmable or started a backend request');
    assert((await page.request.get(api+target.path)).status()===404,'The damaged file created an archive');

    // A syntactically valid file can still corrupt the saved position. Only
    // change the current copy, leaving the correct trajectory and source.
    assert(document.session.war_state.history_replay.cursor===1 &&
      document.session.trajectory.at(-1).after.history_replay.cursor===1,'Need the second saved entry');
    document.session.war_state.history_replay.cursor=true;
    const [badPosition]=await Promise.all([
      page.waitForResponse(r=>r.url()===api+importPath+'/preview' && r.request().method()==='POST'),
      choose(file,'wrong-reading-position.json',Buffer.from(JSON.stringify(document))),
    ]);
    assert(badPosition.status()===422,'An invalid saved position previewed successfully');
    await error.filter({hasText:'当前存档的史料条号或总条数无效'}).waitFor();
    assert(await confirm.isDisabled() && !await preview.count() &&
      (await page.request.get(api+target.path)).status()===404 && (await readFile(earlier.disk)).equals(original),
      'Invalid saved position changed the target library');

    // A BOM emitted by an editor is compatible with a valid backup. Reusing
    // the same name also verifies the native file control was cleared.
    const bom=Buffer.concat([Buffer.from([0xef,0xbb,0xbf]),raw]);
    await choose(file,'portable.json',bom);
    await preview.getByRole('heading',{name:scenario,exact:true}).waitFor();
    await dialog.getByText('旧版导出兼容',{exact:true}).click();
    const side=dialog.getByLabel('原会话快照 JSON',{exact:true});
    await choose(side,'original-snapshot.json',invalid);
    await error.filter({hasText:'文件不是有效的 UTF-8'}).waitFor();
    assert(await confirm.isDisabled() && !await preview.count() && await side.inputValue()==='' && writes.length===2,
      'The legacy companion path accepted malformed UTF-8');
    await choose(file,'portable.json',bom);
    await preview.getByRole('heading',{name:scenario,exact:true}).waitFor();
    await confirm.press('Enter');
    await dialog.waitFor({state:'hidden'});
    await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
    const stored=await (await page.request.get(api+target.path)).json();
    assert(stored.scenario===scenario && stored.turn_count===1 && !errors.length &&
      (await readFile(earlier.disk)).equals(original) && writes.filter(x=>x===importPath).length===1 && writes.length===4,
      'A valid UTF-8 backup did not restore its exact description and position exactly once');
    console.log(JSON.stringify({engine,invalidFilesRejectedLocally:2,invalidReadingPositionRejected:true,
      validBomImported:true,importedId:target.id,scenario,
      cursor:stored.turn_count,otherArchiveUnchanged:true,pageErrors:errors}));
  }
} finally { await browser.close(); }
