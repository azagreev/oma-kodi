// node prototypes/red/landing/v2/qa-tour-scroll.cjs [--capture]
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const {browser,local} = require('../../../../design/island/capture.cjs');

async function check(file) {
  const context = await browser({showScrollbars:true});
  try {
    const page = context.pages()[0];
    const errors = [];
    page.on('pageerror', e => errors.push(e.message.slice(0,200)));
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.setViewportSize({width:1550,height:990});
    await page.goto(pathToFileURL(local('design/exports',file)).href+'#house-tour', {timeout:60000});
    const host = page.locator('#house-tour');
    const toggle = host.locator('> dialog > button');
    const tour = page.frameLocator('#house-tour iframe');
    const rooms = tour.locator('.rooms a');
    await rooms.nth(4).click();
    await tour.locator('body').evaluate(async () => {await document.fonts.ready});
    assert.equal(await rooms.count(),8);

    // Check the actual gutter too. A track can remain with zero scroll range.
    async function fit(label) {
      const sizes = await host.locator('iframe').evaluate(async iframe => {
        for (let i=0;i<3;i++) await new Promise(resolve => requestAnimationFrame(resolve));
        const doc = iframe.contentDocument, win = iframe.contentWindow, root = doc.documentElement;
        const panel = iframe.parentElement;
        return {
          gutter:win.innerWidth-root.clientWidth,
          overflowY:root.scrollHeight-root.clientHeight,
          overflowX:root.scrollWidth-root.clientWidth,
          clipped:panel.scrollHeight-panel.clientHeight,
          scroll:win.scrollY,
          navFits:doc.querySelector('.rooms').getBoundingClientRect().bottom <= root.clientHeight
        };
      });
      assert.deepEqual(sizes,{gutter:0,overflowY:0,overflowX:0,clipped:0,scroll:0,navFits:true},file+' '+label+' '+JSON.stringify(sizes));
    }

    await fit('05');
    for (const zoom of [1.25,1.5,2,1]) {
      await page.setViewportSize({width:Math.round(1550*zoom),height:Math.round(990*zoom)});
      await page.evaluate(value => {document.documentElement.style.zoom=value},zoom);
      await fit('05 zoom '+zoom);
    }
    for (const width of [1440,1190,930,768,390,320]) {
      await page.setViewportSize({width,height:width<700 ? 640 : 1080});
      for (let i=0;i<8;i++) {
        const link=rooms.nth(i);
        await link.evaluate(a => a.click());
        await tour.locator('.rooms a[aria-current="location"]').nth(0).waitFor();
        await tour.locator('#view').evaluate(img=>img.decode());
        await fit(width+' room '+(i+1));
        assert.equal(await link.getAttribute('aria-current'),'location');
        if (width===1440 && i===4) {
          await host.evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
          if (file.endsWith('v2.html') && process.argv.includes('--capture')) {
            await host.screenshot({path:local('design/previews/v2/tour-05.jpg'),quality:92});
          }
          const top = await page.evaluate(()=>scrollY);
          await page.mouse.move(1100,550);
          await page.mouse.wheel(0,200);
          await page.waitForFunction(y=>scrollY>y,top,{timeout:4000});
          await fit('wheel');
        }
      }
    }

    // A short full-screen viewport must still reach the last navigation link.
    await toggle.click();
    await host.locator('dialog:modal').waitFor();
    await rooms.nth(4).click();
    await rooms.last().hover();
    assert(await rooms.last().evaluate(a => scrollY>0 && a.getBoundingClientRect().bottom <= innerHeight &&
      !['hidden','clip'].includes(getComputedStyle(document.documentElement).overflowY)));
    await toggle.click();
    await fit('return to 05');
    assert.equal(await rooms.nth(4).getAttribute('aria-current'),'location');
    assert.deepEqual(errors,[]);
    console.log('PASS',file,'8 rooms x 6 widths, zoom, wheel, full-screen and return');
  } finally {await context.close()}
}

(async()=>{
  for (const file of ['Oma-Kodi-v2.html','Oma-Kodi-v2/index.html']) await check(file);
})().catch(error=>{console.error(String(error.stack || error).slice(0,1200));process.exitCode=1});
