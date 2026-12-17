import {createRequire} from 'node:module';
import {execFileSync} from 'node:child_process';

const [modulePath,raw]=process.argv.slice(2);
const {front,api,sid,engine,baseline,nativeChrome,nativeDesktop,python}=JSON.parse(raw);
const origins=new Set([front,api]);
const assert=(condition,message)=>{if(!condition) throw Error(message);};
assert([...origins].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)),'Use the isolated document reader');
const playwright=createRequire(import.meta.url)(modulePath);
const browser=nativeDesktop?await playwright.chromium.connectOverCDP(nativeDesktop.debug):await playwright[engine].launch(nativeChrome?{
  headless:false,executablePath:nativeChrome,args:['--ozone-platform=x11','--password-store=basic'],
}:{headless:true});
const archive=api+'/api/sessions/'+sid;
const chat=archive+'/chat';
try {
  const context=nativeDesktop?browser.contexts()[0]:await browser.newContext({viewport:{width:390,height:844}});
  await context.route(url=>!origins.has(url.origin) && !(nativeDesktop && url.protocol==='file:'),route=>route.abort());
  const page=nativeDesktop?context.pages().find(item=>item.url()===nativeDesktop.page):await context.newPage();
  assert(page,'Expected the original isolated desktop workbench');
  const messages=[],errors=[],writes=[];
  page.on('pageerror',error=>errors.push(error.name));
  page.on('request',r=>{
    if(r.url()===chat && r.method()==='POST') messages.push(r.postDataJSON().message);
    if(r.url().startsWith(api+'/api/') && !['GET','HEAD','OPTIONS'].includes(r.method())) writes.push(r);
  });
  if(nativeDesktop) assert(await page.evaluate(()=>window.gentactix?.backendUrl)===api,'The workbench is attached to a different backend');
  else await page.goto(front+'/?backend='+api);
  const native=nativeChrome||nativeDesktop;
  let keys,focusPinyin,searchAndSettings;
  if(native) {
    await page.bringToFront();
    keys=(...names)=>execFileSync(python,['-m','tools.qa.x11_test_keys',...names],{timeout:8000,stdio:'pipe'});
    focusPinyin=async input=>{
      await input.waitFor();
      keys('--focus-workbench',String(nativeDesktop?.owner??''));
      await input.click();
      await page.waitForFunction(()=>document.hasFocus());
      execFileSync('fcitx5-remote',['-s','pinyin'],{timeout:3000});
      let state;
      for(let attempt=0;attempt<20;attempt++) {
        // The native input context can arrive just after DOM focus. Activate
        // it on the private test bus once it has actually been registered.
        execFileSync('fcitx5-remote',['-o'],{timeout:3000});
        state=execFileSync('fcitx5-remote',[],{timeout:3000,encoding:'utf8'}).trim();
        if(state==='2')break;
        await new Promise(resolve=>setTimeout(resolve,100));
      }
      assert(state==='2','Fcitx5 Pinyin is not active');
      await input.evaluate(element=>{
        window.__imeEvents=[];
        if(element.dataset.qaIme) return;
        element.dataset.qaIme='recorded';
        for(const type of ['compositionstart','compositionend','keydown','keyup']) element.addEventListener(type, event=>{
          window.__imeEvents.push({type:event.type,key:event.key,composing:!!event.isComposing,
            keyCode:event.keyCode,repeat:!!event.repeat,trusted:event.isTrusted});
        });
      });
    };
    if(!baseline) {
      const search=page.getByRole('textbox',{name:'搜索战役',exact:true});
      await search.fill('');
      await focusPinyin(search);
      keys('c','h','a','n','g','s','h','a','space');
      try {
        await page.waitForFunction(()=>window.__imeEvents.some(e=>e.type==='compositionstart'&&e.trusted) &&
          document.querySelector('[aria-label="搜索战役"]')?.value==='长沙',undefined,{timeout:6500});
      } catch {
        throw Error('Pinyin search candidate was not committed: '+JSON.stringify({value:await search.inputValue(),
          nativeEvents:await page.evaluate(()=>window.__imeEvents)}));
      }
      const results=page.locator('.battle-option');
      await results.filter({hasText:'长沙'}).first().waitFor();
      assert((await results.allTextContents()).every(text=>text.includes('长沙')), 'Chinese search did not filter after committing a candidate');
      keys('Return');
      assert(await search.evaluate(node=>document.activeElement===node) && !writes.length,
        'Native search Enter moved focus or submitted');

      await page.getByRole('button',{name:'模型配置',exact:true}).click();
      const dialog=page.getByRole('dialog',{name:'DSH · LLM配置'});
      const config=api+'/api/llm/config';
      const before=await (await page.request.get(config)).json();
      const model=dialog.locator('#llm-model:enabled');
      await model.fill('');
      await focusPinyin(model);
      keys('z','h','o','n','g');
      await page.waitForFunction(()=>window.__imeEvents.some(e=>e.type==='compositionstart'&&e.trusted));
      keys('Return');
      // Chromium's GTK input context can finish through Vue's change fallback.
      await page.waitForFunction(()=>window.__imeEvents.some(e=>e.type==='compositionend'),undefined,{timeout:7000});
      await dialog.getByText(/有未保存的更改/).waitFor();
      const after=await (await page.request.get(config)).json();
      assert(!writes.length && before.model===after.model && before.configuration_revision===after.configuration_revision,
        'Native candidate Enter saved unconfirmed model settings');
      assert(await model.inputValue(),'The model draft disappeared on candidate confirmation');
      await dialog.getByRole('button',{name:'撤销未保存更改',exact:true}).click();
      assert(await model.inputValue()===before.model,'Discard did not restore the saved model');
      await dialog.getByRole('button',{name:'完成',exact:true}).click();
      await dialog.waitFor({state:'hidden'});
      searchAndSettings={chineseSearchFiltered:true,searchDidNotSubmit:true,
        candidateDidNotSaveSettings:true,draftWasDiscarded:true};
    }
  }
  await page.getByRole('tab',{name:/已保存战局/}).click();
  await page.locator('[data-session-id="'+sid+'"]').locator('.open-battle').click();
  await page.getByTestId('analysis-tab-chat').click();
  const input=page.getByRole('textbox',{name:'史料问题'});
  await input.fill('');
  const response=()=>page.waitForResponse(r=>r.url()===chat&&r.request().method()==='POST');
  if(native) {
    await focusPinyin(input);
    keys('z','h','o','n','g');
    await page.waitForFunction(()=>window.__imeEvents.some(e=>e.type==='compositionstart'&&e.trusted));
    keys('Return');
    try {
      // Chromium with the GTK input context can end through Vue's change
      // fallback. The composition start and physical keys were trusted.
      await page.waitForFunction(()=>window.__imeEvents.some(e=>e.type==='compositionend'),undefined,{timeout:7000});
    } catch {
      const events=await page.evaluate(()=>window.__imeEvents);
      throw Error('The native Pinyin candidate did not commit: '+JSON.stringify(events));
    }
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    const candidate=await page.evaluate(()=>window.__imeEvents);
    if(baseline) {
      process.stdout.write(JSON.stringify({engine,version:browser.version(),nativeInputMethod:'Fcitx5 Pinyin',
        candidateConfirmationSubmitted:messages.length>0,events:candidate,pageErrors:errors}));
    } else {
      assert(await input.inputValue() && !messages.length,'Fcitx candidate confirmation submitted or lost the draft');
      await input.fill('');
      await focusPinyin(input);
      keys('z','h','o','n','g','space');
      await page.waitForFunction(()=>window.__imeEvents.some(e=>e.type==='compositionstart'&&e.trusted) &&
        /\p{Script=Han}/u.test(document.querySelector('.chat-input input')?.value??''),undefined,{timeout:7000});
      const finalText=await input.inputValue();
      const saved=response();
      keys('Return');
      assert((await saved).ok() && messages.length===1 && messages[0]===finalText && writes.length===1 && !errors.length,
        'A separate native Enter did not send the Chinese text exactly once');
      process.stdout.write(JSON.stringify({engine,version:browser.version(),host:nativeDesktop?'Electron':'Chrome',nativeInputMethod:'Fcitx5 Pinyin',
        candidateConfirmationDidNotSubmit:true,explicitEnterPostedOnce:true,posts:messages.length,
        ...searchAndSettings,candidateEvents:candidate,pageErrors:errors}));
    }
  } else {
    const compose=async (text,legacy)=>{
      return input.evaluate((element,{text,legacy})=>{
        element.focus();
        element.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));
        element.value=text;
        element.dispatchEvent(new InputEvent('input',{bubbles:true,data:text,isComposing:true,inputType:'insertCompositionText'}));
        const down=new KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true,cancelable:true,isComposing:!legacy});
        Object.defineProperty(down,'keyCode',{value:legacy?229:13});
        element.dispatchEvent(down);
        element.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true,data:text}));
        element.dispatchEvent(new KeyboardEvent('keyup',{key:'Enter',code:'Enter',bubbles:true,cancelable:true,isComposing:false}));
        return down.defaultPrevented;
      },{text,legacy});
    };
    const first='请核对公开文书的题录日期。';
    const second='请核对公开文书的公布出处。';
    if(baseline) {
      const [submitted]=await Promise.all([response(),compose(first,false)]);
      assert(submitted.ok() && messages.length===1 && messages[0]===first && !errors.length,
        'The original keyup handler did not reproduce a candidate-triggered submission');
      process.stdout.write(JSON.stringify({engine,candidateConfirmationSubmitted:true,posts:messages.length,pageErrors:errors}));
    } else {
      assert(!await compose(first,false),'The app intercepted the composing key');
      assert(await input.inputValue()===first&&!messages.length,'Candidate confirmation submitted or lost the draft');
      assert(!await compose(second,true),'The app intercepted the legacy IME key');
      assert(await input.inputValue()===second&&!messages.length,'The legacy IME sequence submitted or lost the draft');
      await input.evaluate(element=>element.dispatchEvent(new KeyboardEvent('keydown',{
        key:'Enter',code:'Enter',bubbles:true,cancelable:true,repeat:true})));
      assert(await input.inputValue()===second&&!messages.length,'Holding the candidate key submitted the draft');
      const [keyboard]=await Promise.all([response(),input.press('Enter')]);
      assert(keyboard.ok() && messages.length===1 && messages[0]===second,'An explicit Enter did not submit the accepted draft once');
      await input.fill(first);
      const [button]=await Promise.all([response(),page.getByRole('button',{name:'发送',exact:true}).click()]);
      const saved=await (await page.request.get(archive)).json();
      assert(button.ok() && messages.length===2 && messages[1]===first && !errors.length && saved.chat_messages.length===4,
        'The send button did not preserve the normal submission path');
      process.stdout.write(JSON.stringify({engine,candidateConfirmationDidNotSubmit:true,legacy229DidNotSubmit:true,
        heldEnterDidNotSubmit:true,explicitEnterPostedOnce:true,sendButtonPostedOnce:true,posts:messages.length,pageErrors:errors}));
    }
  }
} finally { await browser.close(); }
