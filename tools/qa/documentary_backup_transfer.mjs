import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';

const [pw,input]=process.argv.slice(2);
const {engine,front,source,compact,expanded,sid,out}=JSON.parse(input);
const playwright=createRequire(import.meta.url)(pw);
const browser=await playwright[engine].launch({headless:true});
const origins=new Set([front,source,compact,expanded]);
const base='/api/sessions/'+sid;
const assert=(ok,message)=>{if(!ok) throw Error(message);};
assert([...origins].every(origin=>/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)),'Use isolated local backends');
const errors=[];
const navigation=page=>page.getByRole('navigation',{name:'工作台菜单'});
const entry=page=>page.locator('.workspace-clock').getByText('史料事件 3',{exact:true});
const tab=async(page,name)=>{
  const toggle=page.getByTestId('analysis-tab-'+name);
  if(await toggle.getAttribute('aria-expanded')!=='true') await toggle.click();
};
async function open(api,width=390) {
  const context=await browser.newContext({viewport:{width,height:900}});
  await context.route(url=>!origins.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.name));
  await page.goto(front+'/?backend='+api);
  return page;
}
async function saved(page) {
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
  await entry(page).waitFor();
}
async function get(page,api,path=base) {
  const response=await page.request.get(api+path);
  assert(response.ok(),'Could not read the public source archive');
  return response.json();
}
const fromBytes=(name,buffer)=>({name,mimeType:'application/json',buffer});

try {
  const initial=await open(source);
  const record=await get(initial,source);
  await saved(initial);
  if(!await navigation(initial).isVisible()) await initial.getByTestId('top-controls').click();
  const files={};
  for(const [file,label] of [['compact','导出战局'],['expanded','兼容导出']]) {
    const [download]=await Promise.all([initial.waitForEvent('download'),navigation(initial).getByRole('button',{name:label,exact:true}).click()]);
    const target=out+'/'+file+'.json';
    await download.saveAs(target);
    assert(!await download.failure(),'Archive download failed');
    files[file]=await readFile(target);
  }
  const formats=[];
  for(const [file,api] of [['compact',compact],['expanded',expanded]]) {
    const page=await open(api,file==='compact'?390:1440);
    const writes=[];
    page.on('request',r=>{if(r.url().startsWith(api+'/api/')&&!['GET','OPTIONS'].includes(r.method())) writes.push(new URL(r.url()).pathname);});
    await page.getByRole('button',{name:'导入战局',exact:true}).click();
    const picker=page.getByLabel('战局 JSON 文件',{exact:true});
    const confirm=page.getByTestId('import-confirm');
    if(file==='expanded') {
      const invalid=JSON.parse(files.expanded);
      invalid.session.chat_messages.at(-1).archive_context.cursor=0;
      await picker.setInputFiles(fromBytes('wrong-origin.json',Buffer.from(JSON.stringify(invalid))));
      await page.getByTestId('import-error').filter({hasText:'史料问答与所属档案条目不一致'}).waitFor();
      assert(await confirm.isDisabled(),'Wrong question source enabled confirmation');
    }
    await picker.setInputFiles(fromBytes(file+'.json',files[file]));
    await page.getByTestId('import-replay-details').getByText(/第 3 条/).waitFor();
    await confirm.click();
    await entry(page).waitFor();
    const imported=await get(page,api);
    for(const key of ['chat_messages','review','history_commentary','history']) {
      assert(JSON.stringify(imported[key])===JSON.stringify(record[key]),'Backup changed '+key);
    }
    assert(imported.archive_identity.instance!==record.archive_identity.instance,'Portable archive reused local registration');
    assert(imported.archive_identity.dataset_hash===record.archive_identity.dataset_hash,'Backup selected another dataset');
    await page.reload();
    await entry(page).waitFor();
    await tab(page,'history');
    await page.getByTestId('archive-commentary').getByRole('heading',{name:'DSH 讲解 · 模型生成'}).waitFor();
    await tab(page,'review');
    const review=page.getByTestId('review-archive-context');
    await review.getByText('复盘依据第 3 条史料',{exact:true}).waitFor();
    await review.getByRole('button',{name:'查看复盘所依据的史料'}).click();
    const heading=page.getByTestId('archival-preview-heading');
    await heading.getByText('只读预览 · 第 3 条',{exact:true}).waitFor();
    await page.getByRole('button',{name:'返回已保存位置',exact:true}).click();
    await heading.waitFor({state:'hidden'});
    await tab(page,'chat');
    const question=page.getByTestId('chat-archive-context').getByRole('button',{name:/第 3 条/});
    await question.waitFor();
    const [response]=await Promise.all([page.waitForResponse(r=>r.url().startsWith(api+base+'/history-events/2?')&&
      r.request().method()==='GET'),question.click()]);
    assert(response.ok(),'Question source link must resolve to the saved public document');
    await heading.getByText('只读预览 · 第 3 条',{exact:true}).waitFor();
    assert(writes.filter(p=>p==='/api/sessions/import').length===1 && writes.every(p=>p.startsWith('/api/sessions/import')),
      'Reading an imported file caused an unexpected write');
    formats.push({file,bytes:files[file].length,entry:3,questionSourceOpened:true,reviewSourceOpened:true});
  }
  assert(!errors.length,'Unexpected browser page exception');
  process.stdout.write(JSON.stringify({engine,version:browser.version(),formats,wrongQuestionSourceRejected:true,pageErrors:errors}));
} finally { await browser.close(); }
