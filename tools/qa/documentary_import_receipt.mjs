import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [modulePath,input]=process.argv.slice(2);
const {engine,front,api,archive,folder,baseline}=JSON.parse(input);
const endpoints=new Set([front,api]);
if(![...endpoints].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url))) throw Error('Use isolated local servers');
const playwright=createRequire(import.meta.url)(modulePath);
const run=new Function('return ('+await readFile(new URL('./documentary_import_receipt_browser.js',import.meta.url),'utf8')+')')();
const browser=await playwright[engine].launch({headless:true});
try {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!endpoints.has(url.origin),route=>route.abort());
  const page=await context.newPage();
  const fixture=await page.request.post(api+'/api/sessions/fixed-launch',{data:{launch_id:crypto.randomUUID().replaceAll('-',''),
    battle:'抗日战争-全面反攻与受降总览-1945.08至1945.09',source_version:'1.4.0'}});
  if(!fixture.ok()) throw Error('Could not create the first public archive');
  const oldId=(await fixture.json()).session_id;
  await page.goto(front+'/?backend='+api);
  const config={api,archive,oldId,baseline};
  const saved=await run(page,{phase:'prepare',...config});
  const ticketKey='gentactix-fixed-import:'+api;
  const pending=await page.evaluate(key=>sessionStorage.getItem(key),ticketKey);
  if(baseline ? pending!==null : !pending || JSON.parse(pending).reader!=='dsh' || JSON.parse(pending).request_id!==saved.requestId)
    throw Error('Wrong retained browser receipt for the documentary import');
  const checkpoint=join(folder,'session_dir',saved.id+'.json');
  const before=await readFile(checkpoint);
  await page.reload();
  const result=await run(page,{phase:'restore',...config,...saved});
  if(!baseline) await page.waitForFunction(key=>sessionStorage.getItem(key)===null,ticketKey);
  if(!(await readFile(checkpoint)).equals(before)) throw Error('Reload changed the saved archive');
  process.stdout.write(JSON.stringify({engine,...result,checkpointUnchanged:true,receiptMarkerCleared:!baseline}));
} finally { await browser.close(); }
