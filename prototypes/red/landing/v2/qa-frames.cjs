// node prototypes/red/landing/v2/qa-frames.cjs design/exports/Oma-Kodi-v2.html 1440
// node prototypes/red/landing/v2/qa-frames.cjs design/exports/Oma-Kodi-v2/index.html 390
const assert = require('node:assert/strict');
const {pathToFileURL, fileURLToPath} = require('node:url');
const {browser,local} = require('../../../../design/island/capture.cjs');

async function run(input, width) {
  const file = local(input.startsWith('file:') ? fileURLToPath(input) : input);
  assert([local('design/exports/Oma-Kodi-v2.html'), local('design/exports/Oma-Kodi-v2/index.html')].includes(file));
  assert(Number.isInteger(width) && width > 0);
  const context = await browser();
  try {
    const page = context.pages()[0];
    const errors = [];
    page.on('pageerror', e => errors.push(e.message.slice(0,250)));
    page.setDefaultTimeout(20000);
    await page.setViewportSize({width,height:width < 700 ? 844 : 960});
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.goto(pathToFileURL(file).href, {timeout:60000});
    const tour = page.frameLocator('#house-tour iframe');
    const map = page.frameLocator('#island-map iframe');
    const scroll = id => page.locator(id).evaluate(el => el.scrollIntoView({behavior:'instant'}));
    async function toggle(id, open) {
      const button = page.locator(id+' > dialog > button');
      await button.click();
      assert.equal(await button.getAttribute('aria-expanded'), String(open));
      assert.equal(await page.locator(id+' > dialog:modal').count(), Number(open));
      assert(await button.evaluate(b => b === document.activeElement));
    }

    await scroll('#house-tour');
    const rooms = tour.locator('.rooms a');
    await rooms.first().waitFor();
    assert.equal(await rooms.count(),8);
    assert(await tour.locator('#view').evaluate(async img=>{await img.decode();return img.src.startsWith('data:image/webp')&&img.naturalWidth===1920}));
    const titles = new Set();
    let photos = 0;
    for (let i=0; i<8; i++) {
      const link = rooms.nth(i);
      await link.click();
      assert.equal(await link.getAttribute('aria-current'),'location');
      titles.add(await tour.locator('h1').innerText());
      assert((await tour.locator('#story').innerText()).trim());
      const thumbs = tour.locator('.angles button');
      const count = await thumbs.count();
      assert(count > 0);
      for (let j=0; j<count; j++) {
        const thumb = thumbs.nth(j);
        await thumb.click();
        assert.equal(await thumb.getAttribute('aria-pressed'),'true');
        assert(await thumb.evaluate(async b => {
          const image = document.querySelector('#view');
          await image.decode();
          return image.naturalWidth > 0 && image.src === b.querySelector('img').src &&
            image.alt === b.getAttribute('aria-label');
        }));
        photos++;
      }
    }
    assert.equal(titles.size,8);
    assert.equal(photos,22);
    await tour.locator('#next').click();
    assert.equal(await rooms.first().getAttribute('aria-current'),'location');
    await tour.locator('#prev').click();
    await toggle('#house-tour',true);
    await tour.locator('#full').click();
    assert(await tour.locator('#zoom:modal img').evaluate(async img => {
      await img.decode();
      return img.src === document.querySelector('#view').src;
    }));
    await tour.locator('#zoom button').click();
    await tour.locator('#zoom').waitFor({state:'hidden'});
    await toggle('#house-tour',false);
    assert.equal(await rooms.last().getAttribute('aria-current'),'location');
    console.log('PASS tour', {width,rooms:titles.size,photos});

    await scroll('#island-map');
    await map.locator('#map canvas.maplibregl-canvas').waitFor();
    assert(await map.locator('.credits').evaluate(el=>getComputedStyle(el).fontFamily.includes('Manrope')&&getComputedStyle(el).fontSize==='12px'));
    assert.deepEqual(await map.locator('.zoom button').evaluateAll(els=>els.map(el=>getComputedStyle(el).borderTopWidth)),['0px','0px']);
    await page.waitForFunction(() => document.querySelector('#island-map iframe')
      .contentWindow.walk?.map?.loaded());
    await page.evaluate(() => {
      window.seasonLog = [];
      document.addEventListener('oma:season', () => seasonLog.push(Oma.season));
    });
    async function verifySeason(value) {
      await map.locator('[data-season="'+value+'"][aria-pressed="true"]').waitFor();
      assert.equal(await page.locator('html').getAttribute('data-season'),value);
      assert.equal(await page.locator('[data-season-key="'+value+'"]').getAttribute('aria-pressed'),'true');
    }
    await page.locator('[data-season-key="spring"]').click();
    await verifySeason('spring');
    await scroll('#island-map');
    await map.locator('[data-season="autumn"]').click();
    await verifySeason('autumn');
    await map.locator('[data-view="yard"]').click();
    await map.locator('.world.at-home #yard canvas').waitFor();
    await map.locator('#special').selectOption('winter');
    await verifySeason('winter');
    await map.locator('#slow').click();
    await toggle('#island-map',true);
    await toggle('#island-map',false);
    assert.equal(await map.locator('#special').inputValue(),'winter');
    assert.equal(await map.locator('#slow').getAttribute('aria-pressed'),'true');
    assert.deepEqual(await page.evaluate(() => seasonLog),['spring','autumn','winter']);
    await toggle('#island-map',true);
    await map.locator('.tour-launch').click();
    await page.waitForFunction(() => {
      const house = document.querySelector('#house-tour');
      const rect = house.getBoundingClientRect();
      return !document.querySelector('#island-map dialog:modal') &&
        house.contains(document.activeElement) && rect.top < innerHeight && rect.bottom > 0;
    });
    assert.equal(await rooms.last().getAttribute('aria-current'),'location');
    assert.deepEqual(errors,[]);
    console.log('PASS map, seasons, yard, special, slow, visit', {file,width});
  } finally {
    await context.close();
  }
}
run(process.argv[2] || 'design/exports/Oma-Kodi-v2.html', Number(process.argv[3] || 1440))
  .catch(error => { console.error(String(error.stack || error).slice(0,1800)); process.exitCode = 1; });
