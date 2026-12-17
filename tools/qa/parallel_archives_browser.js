// Run with playwright-cli against the isolated read-only API on 18732.
async page => {
  const server = 'http://127.0.0.1:18732';
  const ui = 'http://127.0.0.1:15174/?backend=' + server;
  const browser = page.context().browser();
  const contexts = await Promise.all(Array.from({length: 4}, () => browser.newContext({viewport: {width: 390, height: 844}})));
  const errors = [];
  try {
    const readers = await Promise.all(contexts.map(async context => {
      const reader = await context.newPage();
      reader.on('pageerror', error => errors.push(error.name));
      await reader.goto(ui);
      await reader.getByRole('textbox', {name:'搜索战役'}).fill('第二次长沙');
      await reader.locator('.battle-option').first().click();
      await reader.getByRole('button', {name:'阅读固定史料',exact:true}).click();
      const edition = reader.locator('#replay-source-version');
      await edition.locator('option[value="1.2.4"]').waitFor({state:'attached'});
      await edition.selectOption('1.2.4');
      const note = reader.getByLabel('固定史料说明');
      if (await note.isEditable() || !(await note.inputValue()).includes('第二次长沙会战') ||
          await reader.locator('#draft-step').count() || await reader.getByText('本地史料约束', {exact:true}).count())
        throw Error('Fixed archive configuration misrepresents its editable fields');
      return reader;
    }));
    const items = await Promise.all(readers.map(async reader => {
      const [created] = await Promise.all([
        reader.waitForResponse(response => response.url() === server + '/api/sessions/fixed-launch' && response.request().method() === 'POST'),
        reader.getByTestId('launch-start').click(),
      ]);
      if (!created.ok()) throw Error('Could not create an independent fixed archive');
      const {session_id: id} = await created.json();
      await reader.getByRole('button', {name:'推进下一史料事件'}).waitFor();
      return {reader, id};
    }));
    const started = Date.now();
    await Promise.all(items.map(async ({reader, id}) => {
      const [response] = await Promise.all([
        reader.waitForResponse(res => res.url() === server + '/api/sessions/'+id+'/next' && res.request().method() === 'POST'),
        reader.getByRole('button', {name:'推进下一史料事件'}).click(),
      ]);
      if (!response.ok()) throw Error('Independent archive failed to advance, HTTP ' + response.status());
      await reader.locator('.workspace-clock').filter({hasText:/史料事件 2/}).waitFor();
    }));
    const snapshots = await Promise.all(items.map(async ({reader, id}) => {
      const current = await reader.evaluate(() => localStorage.getItem('gentactix-session'));
      const state = await (await reader.request.get(server + '/api/sessions/'+id)).json();
      if (current !== id || state.session_id !== id || state.turn_count !== 1 ||
          !state.settings.history_source_only || state.war_state.historical_initial.version !== '1.2.4')
        throw Error('Workspace did not retain its own archive');
      return {id, entry:state.turn_count+1};
    }));
    if (new Set(snapshots.map(row => row.id)).size !== 4 || errors.length) throw Error('Shared state or unhandled browser error');
    return {contexts:4, width:390, cursorByReader:snapshots.map(row => row.entry), distinctIds:true,
      fixedSettingsReadOnly:true, elapsedMs:Date.now()-started,pageErrors:errors};
  } finally {
    await Promise.all(contexts.map(context => context.close()));
  }
}
