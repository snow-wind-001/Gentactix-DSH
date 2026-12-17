async (page, {phase,width,height,api,screenshot}) => {
  const requireThat=(ok,message)=>{if(!ok) throw Error(message);};
  const desktop=await page.evaluate(()=>window.gentactix?.backendUrl);
  requireThat(desktop===api && /^http:\/\/127\.0\.0\.1:\d+$/.test(api) && page.url().startsWith('file://'),
    'Expected the owned packaged reader');
  // The X11 client rectangle includes the application menu, which is
  // outside Chromium's content viewport.
  try {
    await page.waitForFunction(size=>innerWidth===size.width && innerHeight<=size.height &&
      innerHeight>=size.height-80,{width,height},{timeout:8000});
  } catch {
    const actual=await page.evaluate(()=>({width:innerWidth,height:innerHeight}));
    throw Error(`${phase} client ${width}x${height} did not match renderer ${actual.width}x${actual.height}`);
  }
  const map=page.locator('.workbench-canvas');
  const rail=page.getByTestId('analysis-tab-history');
  const right=page.getByTestId('analysis-panel');
  const history=page.getByTestId('history-replay');
  const preview=page.getByTestId('archival-preview-heading');
  const restore=map.getByTestId('map-base-status').locator('button');
  const isFocused=locator=>locator.evaluate(node=>node===document.activeElement);
  const waitFocus=selector=>page.waitForFunction(query=>document.activeElement?.matches(query),selector);
  const waitBlock=blocked=>page.waitForFunction(state=>document.querySelector('.workbench-canvas')?.inert===state,blocked);
  const writes=[],errors=[];
  page.on('pageerror',error=>errors.push(error.name));
  page.on('request',request=>{
    if(request.url().startsWith(api+'/api/') && !['GET','OPTIONS'].includes(request.method())) writes.push(request.method());
  });
  if(phase==='wide-start'){
    await waitBlock(false);
    await rail.press('Enter');
    await history.getByText('查找史料条目',{exact:true}).press('Enter');
    await history.getByRole('button',{name:'查看第 5 条史料',exact:true}).press('Enter');
    await preview.getByText('只读预览 · 第 5 条',{exact:true}).waitFor();
    await restore.waitFor();
    requireThat(await restore.evaluate(node=>{
      const b=node.getBoundingClientRect();
      return node.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2));
    }),'The wide preview blocked the map control');
    await restore.focus();
    requireThat(await isFocused(restore),'Map restore was not focusable on the wide screen');
  } else if(phase==='narrow'){
    await waitBlock(true);
    await waitFocus('[data-testid="analysis-tab-history"]');
    requireThat(await preview.isVisible(),'Native resize closed the preview');
    requireThat(!await map.getByRole('region',{name:'战场态势地图',exact:true}).count(),
      'The covered map remained in the accessibility tree');
    if(screenshot) await page.screenshot({path:screenshot});
    await right.evaluate(panel=>{
      [...panel.querySelectorAll('button,input,select,summary,a[href],[tabindex]')]
        .filter(node=>node.tabIndex>=0 && !node.disabled && node.getClientRects().length).at(-1)?.focus();
      if(!panel.contains(document.activeElement)) throw Error('No drawer control could take focus');
    });
    for(let at=0;at<26;at++){
      await page.keyboard.press('Tab');
      requireThat(!await map.evaluate(node=>node.contains(document.activeElement)),
        'Tab moved into the covered desktop map');
    }
    await preview.focus();
  } else if(phase==='wide-again'){
    await waitBlock(false);
    requireThat(await preview.isVisible() && await isFocused(preview),
      'Widening the desktop took focus from the reader');
    await page.keyboard.press('Escape');
    await right.waitFor({state:'hidden'});
    await waitFocus('[data-testid="analysis-tab-history"]');
    await page.getByTestId('focus-map').press('Enter');
    await waitFocus('.workbench-canvas .map-fill');
    await restore.focus();
    requireThat(await isFocused(restore),'Returning to the map did not restore keyboard access');
  } else throw Error('Unknown native focus phase');
  requireThat(await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).isVisible(),
    'The focus test changed the reader position');
  requireThat(!writes.length && !errors.length,'The native viewport test wrote an archive or raised an exception');
  return {phase,...await page.evaluate(()=>({width:innerWidth,height:innerHeight})),writes:0,pageErrors:errors};
}
