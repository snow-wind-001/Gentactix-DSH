async (page, {front, primary, peer, sid, documentName}) => {
  if (![front,primary,peer].every(url=>/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) || !/^[a-f0-9]{12}$/.test(sid))
    throw Error('Expected isolated local fixtures');
  const other = await page.context().newPage();
  const errors = [], responses = [];
  const path = '/api/sessions/' + sid + '/plotting';
  const setup = async (tab, origin) => {
    tab.setDefaultTimeout(8000);
    tab.on('pageerror', e => errors.push(String(e)));
    tab.on('requestfailed', r => errors.push([r.method(),r.failure()?.errorText]));
    tab.on('response', r => {
      if (r.url()===origin+path && r.request().method()==='PUT') responses.push(r.status());
    });
    await tab.route('**/*', route => {
      const url = route.request().url();
      if (url.startsWith(front+'/') || url===origin+path) return route.continue();
      errors.push('Unexpected network request');
      return route.abort();
    });
    await tab.goto(front+'/'+documentName+'?backend='+encodeURIComponent(origin));
    await tab.evaluate(async sessionId => {
      const path = '/src/components/MilitaryPlottingPanel.vue';
      const code = await (await fetch(path)).text();
      const {createApp, h} = await import(code.match(/from "([^"]*\/vue\.js\?[^"]+)"/)[1]);
      const {default: Panel} = await import(path);
      createApp({render:()=>h(Panel,{sessionId,turn:1,busy:false})}).mount('main');
    },sid);
    await tab.locator('.saved-plots article, [role=alert]').first().waitFor();
    if (await tab.getByRole('alert').count())
      throw Error((origin===primary?'primary':'peer')+' load: '+await tab.getByRole('alert').first().textContent());
    await tab.locator('.saved-plots article').getByText('初版读书笔记',{exact:true}).waitFor();
  };
  const edit = async (tab, label) => {
    await tab.getByRole('button',{name:'编辑',exact:true}).click();
    await tab.getByLabel('标注名称',{exact:true}).fill(label);
    await tab.getByTestId('plot-save').click();
  };
  try {
    await setup(page,primary); await setup(other,peer);
    await edit(page,'第一窗口保存');
    await page.locator('.saved-plots article').getByText('第一窗口保存',{exact:true}).waitFor();
    await edit(other,'第二窗口未保存文字');
    await other.getByRole('alert').waitFor();
    const textPreserved = (await other.getByLabel('标注名称',{exact:true}).inputValue())==='第二窗口未保存文字';
    await other.getByRole('button',{name:'刷新并开始新标注'}).click();
    await other.locator('.saved-plots article').getByText('第一窗口保存',{exact:true}).waitFor();
    await edit(other,'复核后修订');
    await other.locator('.saved-plots article').getByText('复核后修订',{exact:true}).waitFor();
    await page.getByRole('button',{name:'刷新并开始新标注'}).click();
    await page.locator('.saved-plots article').getByText('复核后修订',{exact:true}).waitFor();
    return {textPreserved, responses, pageErrors:errors,
      passed:textPreserved && responses.join(',')==='200,409,200' && errors.length===0};
  } catch (e) {
    return {passed:false, responses, pageErrors:errors, reason:String(e)};
  } finally { await other.close(); }
}
