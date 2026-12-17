const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const [directory, origin, stage] = process.argv.slice(2);
const fingerprint = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');

async function checkArchive(browser, {profile, battle, version, total, coverage, entries, dates}) {
  const midpoint = Math.ceil(total / 2);
  assert.ok(midpoint > 1 && midpoint < total, 'Archive needs a nonterminal midpoint');
  const caseName = profile + '@' + version;
  const checkpoint = path.join(directory, caseName + '.json');
  const ctx = await browser.newContext({viewport: {width: 1440, height: 980}});
  const errors = [];
  const page = await ctx.newPage();
  try {
    await ctx.route('**/*', route => new URL(route.request().url()).origin === origin
      ? route.continue() : route.abort());
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(origin + '/preview/?backend=' + origin);
    let sid, identity;
    if (stage === 'start') {
      await page.getByRole('textbox', {name: '搜索战役'}).fill(battle);
      await page.locator('.battle-option').click();
      await page.getByRole('button', {name: '阅读固定史料',exact: true}).click();
      await page.locator('#replay-source-version').selectOption(version);
      const label = page.getByTestId('archive-deployment-strength');
      await label.waitFor();
      const coverageText = await label.innerText();
      for (const [label, flag] of [['初始部署', coverage.opening_deployment_complete], ['兵力人数', coverage.strength_complete]]) {
        const status = flag === true ? '已完整收录' : flag === false ? '收录不全' : '本版未说明';
        assert.ok(coverageText.includes(label + status), 'Unexpected coverage label for ' + label);
      }
      const initialized = page.waitForResponse(r => r.request().method()==='POST' &&
        new URL(r.url()).pathname==='/api/sessions/fixed-launch');
      await page.getByTestId('launch-start').click();
      const response = await initialized;
      assert.ok(response.ok(), 'Initialization failed: HTTP ' + response.status());
      const state = await response.json();
      assert.equal(state.settings.history_source_only, true);
      assert.equal(state.war_state.historical_initial.version, version);
      sid = state.session_id;
      identity = state.archive_identity;
    } else {
      const previous = JSON.parse(fs.readFileSync(checkpoint));
      sid = previous.sid;
      identity = previous.identity;
      assert.equal(fingerprint(path.join(directory,'session_dir',sid+'.json')),previous.file_sha256,
        'Saved checkpoint changed between processes');
      await page.getByRole('tab', {name: /已保存战局/}).click();
      const saved = page.locator('[data-session-id="' + sid + '"] .open-battle');
      assert.ok((await saved.innerText()).includes('史料第 ' + midpoint + ' / ' + total + ' 条 · 档案 ' + version));
      const loaded = page.waitForResponse(r => new URL(r.url()).pathname === '/api/sessions/' + sid);
      await saved.click();
      const state = await (await loaded).json();
      assert.equal(state.session_id, sid);
      assert.equal(state.settings.history_source_only, true);
      assert.equal(state.war_state.historical_initial.version, version);
      assert.equal(state.turn_count,midpoint-1);
      assert.deepEqual(state.archive_identity,identity);
    }
    const first = stage === 'start' ? 1 : midpoint;
    const last = stage === 'start' ? midpoint : total;
    await page.getByTestId('analysis-tab-history').click();
    const panel = page.getByTestId('history-replay');
    const advance = page.getByRole('button', {name: '推进下一史料事件', exact: true});
    for (let entry = first; entry <= last; entry++) {
      if (entry > first) await advance.click();
      await panel.getByText('史料重现 · ' + entry + ' / ' + total, {exact: true}).waitFor();
      const text = await panel.locator('h3.entry-heading + p').textContent();
      assert.equal(text.trim(), entries[entry - 1].trim(), 'Archive content at entry ' + entry);
      if (dates) {
        const [date, precision] = dates[entry - 1];
        const labels = {minute:'分钟', hour:'小时', day:'日', period:'时段', range:'日期范围'};
        const heading = panel.locator('h3.entry-heading');
        const dateText = await heading.evaluate(el => [...el.childNodes]
          .filter(node => node.nodeType === Node.TEXT_NODE).map(node => node.textContent).join('').trim());
        assert.equal(dateText, date, 'Archive date at entry ' + entry);
        const metadata = await panel.locator('h3.entry-heading + p + p').innerText();
        assert.ok(metadata.startsWith('档案条目精度：' + (labels[precision] ?? precision) + ' · 证据：'),
          'Archive precision at entry ' + entry);
      }
      const gaps = panel.getByTestId('history-unit-scope-gaps');
      if (await gaps.isVisible()) {
        const labels = await gaps.locator('span').allTextContents();
        assert.ok(labels.length > 0 && labels.every(label =>
          / · (本条未登记各单位投入范围|本条仅登记了其他单位的投入范围|投入范围待核)$/.test(label)));
      }
    }
    const position = await page.request.get(origin+'/api/sessions/'+sid+'/history-position?'+new URLSearchParams({
      dataset_hash:identity.dataset_hash,expected_archive_instance:identity.instance,
    }));
    assert.ok(position.ok());
    const durable = await position.json();
    assert.equal(durable.committed_cursor,last-1);
    assert.deepEqual(durable.archive_identity,identity);
    if (stage === 'start') {
      fs.writeFileSync(checkpoint, JSON.stringify({sid, midpoint, total, version, identity,
        file_sha256:fingerprint(path.join(directory,'session_dir',sid+'.json'))}));
    } else {
      await panel.getByText('已读至本版档案末条', {exact: true}).waitFor();
      assert.ok(await page.getByRole('button', {name:'固定史料已读完',exact:true}).isDisabled());
      await page.screenshot({path: path.join(directory, caseName + '-end.png')});
    }
    assert.deepEqual(errors, []);
    if(stage==='restore'){
      fs.writeFileSync(path.join(directory,caseName+'-complete.json'),
        JSON.stringify({profile,version,sid,midpoint,total,entry:last,identity,page_errors:errors.length}));
    }
    console.log(stage, battle, version, first, last);
  } catch (error) {
    const details = {errors, visibleText: await page.locator('body').innerText({timeout: 3000}).catch(() => '')};
    fs.writeFileSync(path.join(directory, caseName + '-' + stage + '-failure.json'), JSON.stringify(details));
    throw error;
  } finally {
    await ctx.close();
  }
}

async function main() {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH});
  try {
    for (const archive of JSON.parse(fs.readFileSync(path.join(directory, 'cases.json')))) {
      if (stage==='restore' && !fs.existsSync(path.join(directory,archive.profile+'@'+archive.version+'.json'))) {
        process.exitCode = 1;
        continue;
      }
      try {
        await checkArchive(browser, archive);
      } catch (error) {
        console.error(archive.profile,archive.version,stage,error);
        process.exitCode = 1;
      }
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
