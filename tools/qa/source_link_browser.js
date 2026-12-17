async (page, {url, port}) => {
  if (!/^http:\/\/127\.0\.0\.1:\d+\/[\w-]+\.html$/.test(url) || !Number.isInteger(port)) throw Error('local fixture required');
  const errors = [];
  page.on('pageerror', error => errors.push(String(error).slice(0,120)));
  await page.goto(url);
  const result = await page.evaluate(async port => {
    const path = '/src/components/HistoricalSourceLink.vue';
    const code = await (await fetch(path)).text();
    const {createApp, h} = await import(code.match(/from "([^"]*\/vue\.js\?[^"]+)"/)[1]);
    const {default: Link} = await import(path);
    const {historicalSourceUrl} = await import('/src/historicalSourceLinks.ts');
    const cases = [
      ['regular', 'https://example.invalid/path?document=3#title', 1],
      ['http', 'http://example.invalid/notes', 1],
      ['pinned copy', 'https://www.openstax.marxists.info/chinese/pdf/ccp/3/12.pdf#page=7', 2],
      ['offline', '馆藏·第 5 页', 0],
      ['empty', '', 0],
      ['mail', 'mailto:editor@example.invalid', 0],
      ['relative', '../notes', 0],
      ['login info', 'https://reader@example.invalid/notes', 0],
      ['missing slashes', 'https:example.invalid/notes', 0],
      ['empty host', 'https:///notes', 0],
      ['bad path separator', 'https://example.invalid/a\\b', 0],
      ['line break', 'https://example.invalid/a\nb', 0],
      ['array', ['https://example.invalid/notes'], 0],
      ['object', {}, 0],
    ];
    const failed = [];
    for (const [label, source, count] of cases) {
      const root = document.createElement('div');
      document.body.append(root);
      const text = '公开文书 <选编> & 资料';
      const app = createApp({render:()=>h(Link,{title:text,url:source})});
      app.mount(root);
      const links = [...root.querySelectorAll('a')];
      const goodCopy = label!=='pinned copy' || (links[0]?.href==='https://www.marxists.org/chinese/pdf/ccp/3/12.pdf#page=7' && links[1]?.href===source);
      if (!root.textContent.includes(text) || (!count && historicalSourceUrl(source)!==undefined)
          || links.length!==count || !goodCopy || links.some(link => link.target!=='_blank' || !link.relList.contains('noopener') || !link.relList.contains('noreferrer'))) failed.push(label);
      app.unmount(); root.remove();
    }
    const hosts = {};
    const violations = [];
    document.addEventListener('securitypolicyviolation', e => violations.push(e.effectiveDirective));
    for (const host of ['[::1]','localhost']) {
      try {
        const response = await fetch('http://'+host+':'+port+'/probe',{signal:AbortSignal.timeout(3000)});
        hosts[host] = response.ok && (await response.text())==='loopback-v6';
      } catch { hosts[host] = false; }
    }
    await new Promise(resolve=>setTimeout(resolve,50));
    return {tested:cases.length, failed, ipv6:hosts, violations};
  }, port);
  let sameOrigin = false;
  try {
    await page.goto('http://[::1]:'+port+'/reader',{timeout:6000});
    sameOrigin = await page.evaluate(async () => (await (await fetch('/probe')).text())==='loopback-v6');
  } catch (error) { errors.push(String(error).slice(0,100)); }
  const citationChecks = result.failed.length===0 && !errors.length;
  const front = url.slice(0,url.lastIndexOf("/"));
  await page.route('**/*', route => {
    const request = route.request().url();
    if (request.startsWith(front + '/') || request.startsWith('http://[::1]:'+port+'/')) return route.continue();
    return route.abort();
  });
  await page.goto(front+'/index.html?backend='+encodeURIComponent('http://[::1]:'+port));
  const warning = page.locator('#ipv6-connection-warning');
  let guided = false;
  if (!result.ipv6['[::1]']) {
    try {
      await warning.waitFor({state:'visible',timeout:4500});
      const message = await warning.textContent();
      await warning.getByRole('button',{name:'知道了'}).click({timeout:2000});
      guided = /localhost/.test(message) && /同源/.test(message) && !(await warning.isVisible());
    } catch { guided = false; }
  }
  return {...result, pageErrors:errors, sameOrigin, citationChecks,
    guided,
    crossPortLiteral:result.ipv6['[::1]']?'available':'unavailable',
    passed:citationChecks && !errors.length && sameOrigin && result.ipv6.localhost && (guided || result.ipv6['[::1]'])};
}
