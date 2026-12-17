'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {pathToFileURL} = require('node:url');
const {browser,local} = require('../../../../design/island/capture.cjs');

async function run() {
  const context = await browser();
  try {
    const page = context.pages()[0], errors = [];
    page.setDefaultTimeout(9000);
    page.on('pageerror', e => errors.push(e.message.slice(0,150)));
    page.on('request', r => {
      if (/^https?:/i.test(r.url()) || r.method() !== 'GET') errors.push(r.method() + ' ' + r.url().slice(0,20));
    });
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.addInitScript(() => {
      const LocalDate = Date, fixed = new LocalDate(2027,4,20,12).valueOf();
      window.Date = class extends LocalDate {
        constructor(...args) { super(...(args.length ? args : [fixed])); }
        static now() { return fixed; }
      };
    });
    const $ = selector => page.locator(selector);
    const shotDir = local('design/previews/v3');
    fs.mkdirSync(shotDir,{recursive:true});
    async function snap(name, selector) {
      if (!process.argv.includes('--capture')) return;
      const target = selector ? $(selector) : page;
      if (selector && selector!=='#bk-modal') {
        await target.evaluate(el=>window.scrollBy(0,el.getBoundingClientRect().top-90));
      }
      await target.screenshot({path:local(shotDir,name+'.jpg'),quality:90,animations:'disabled'});
    }
    const size = async (width,height=844) => {
      await page.setViewportSize({width,height});
      await page.evaluate(async () => {
        await document.fonts.ready;
        for(let i=0;i<3;i++) await new Promise(resolve=>requestAnimationFrame(resolve));
      });
    };
    const distance = () => $('#house-tour').evaluate(el=>Math.round(el.getBoundingClientRect().top+scrollY));
    const measures = {};
    for (const version of ['v2','v3-preview']) {
      await size(1440,940);
      await page.goto(pathToFileURL(local('design/exports/Oma-Kodi-'+version+'.html')).href,{timeout:60000});
      await page.evaluate(async () => {
        for (const im of document.images) im.loading='eager';
        await Promise.all(Array.from(document.images).filter(im=>im.src).map(im=>im.decode()));
      });
      for (const w of [1440,390]) {
        await size(w,w===1440?940:844);
        measures[w] ??= [];
        measures[w].push(await distance());
      }
    }
    console.log('Tour top V2 / V3',measures);
    for(const [a,b] of Object.values(measures)) assert(b<a);
    const order = await page.evaluate(()=>['.intro','#house','#house-tour','#ideas','#story','#request'].map(s=>document.querySelector(s).getBoundingClientRect().top));
    assert.deepEqual(order,[...order].sort((a,b)=>a-b));
    for (const width of [320,360,390,768,1121,1280,1440]) {
      await size(width);
      const overflow = await page.evaluate(()=> {
        const list = ['html','.mast-row','.bk-panel','#bk-grid','#bk-grid button','.tour-next','.major a'];
        return Array.from(document.querySelectorAll(list.join(','))).filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>el.className||el.id||el.tagName);
      });
      assert.deepEqual(overflow,[],String(width)+': '+overflow.join(', '));
      if (width>1120) assert(await $('.major a').evaluateAll(links=>links.every(el=>el.offsetHeight<=47)),'menu '+width);
    }
    await page.evaluate(()=>scrollTo(0,0));
    await snap('desktop');
    await snap('feeder','#birds');
    await snap('house','#house .orchard');
    await snap('visit-desktop','#house-tour');
    for (const width of [320,390]) {
      await size(width);
      await page.evaluate(()=>scrollTo(0,0));
      await snap('mobile-'+width);
      assert(await $('#morning-photo').evaluate(async el=>{
        await el.decode();
        return el.currentSrc!==document.querySelector('[data-scene=summer] img').currentSrc;
      }));
    }
    // Keep long sections below the fixed header in element captures.
    await size(390,1060);
    await snap('feeder-mobile','#birds');
    await snap('house-mobile','#house .orchard');
    await snap('morning-mobile','.intro');
    await size(390);
    await page.evaluate(()=>scrollTo(0,0));
    await $('.hamburger').click();
    await snap('menu');
    assert((await $('#site-menu [href="#request"]').boundingBox()).y<300);
    await $('#site-menu [href="#house-tour"]').click();
    assert.equal(await $('#site-menu').isVisible(),false);
    assert.equal(new URL(page.url()).hash,'#house-tour');
    const rooms = page.frameLocator('#house-tour iframe').locator('.rooms a');
    await rooms.nth(4).click();
    assert.equal(await rooms.count(),8);
    await snap('visit','#house-tour');
    await $('.tour-next [href="#request"]').click();
    assert.equal(new URL(page.url()).hash,'#request');
    for (const season of ['autumn','winter','spring','summer']) {
      await $('[data-season-key="'+season+'"]').click();
      assert.equal(await $('html').getAttribute('data-season'),season);
      assert(await $('#cam-photo').evaluate(el=>el.src===document.querySelector('#camera-modal video').poster));
    }
    assert.equal(await $('#valaam').evaluate(el=>el.open),false);
    await $('#valaam summary').click();
    assert(await $('#valaam').evaluate(el=>el.open));
    await $('#valaam summary').click();
    assert.equal(await $('#bk-pay').isVisible(),false);
    const day = n=>$('#bk-calendar').getByRole('button',{name:new RegExp('^'+n+' июня 2027,')});
    await day(1).click();
    await day(2).click();
    await $('#bk-pay').click();
    assert(await $('#bk-loan').isDisabled());
    assert.match(await $('#bk-example').innerText(),/доплачивать не нужно/);
    await $('#bk-edit').click();
    await $('#bk-reset').click();
    for(const key of ['boat','bath']) await $('#request [data-bk="'+key+'"]').check();
    await day(4).click();
    assert(await day(7).isDisabled());
    await day(6).click();
    await day(13).hover();
    assert.equal(await $('#bk-grid [aria-pressed=true]').count(),2);
    assert.match(await day(4).innerText(),/заезд/);
    assert.match(await day(6).innerText(),/выезд/);
    const fill = el=>el.evaluate(b=>getComputedStyle(b).backgroundColor);
    assert.notEqual(await fill(day(4)),await fill(day(13)));
    await snap('calendar','#request .bk-panel:has(#bk-calendar)');
    await size(320,960);
    await snap('calendar-320','#request .bk-panel:has(#bk-calendar)');
    assert(await $('#bk-grid button').evaluateAll(buttons=>buttons.every(el=>el.scrollWidth<=el.clientWidth+1)));
    await size(390);
    await $('#bk-draft').click();
    assert.equal(await $('#bk-payment').isVisible(),false);
    assert.match(await $('#bk-preview').innerText(),/Запрос не отправлен/);
    await $('#bk-edit').click();
    const modal = $('#bk-modal');
    const demo = $('#bk-example');
    const text = async el => (await el.innerText()).replace(/\s+/gu,' ');
    const action = name=>demo.getByRole('button',{name,exact:true}).click();
    for (const width of [320,390,1440]) {
      await size(width);
      await $('#bk-pay').click();
      assert.equal(await $('#bk-sbp').getAttribute('aria-pressed'),'true');
      assert.match(await text($('#bk-preview')),/16 500 ₽.*5 000 ₽.*11 500 ₽/);
      assert.match(await text(demo),/5 000 ₽.*11 500 ₽/);
      if (width===390) await snap('sbp');
      if (width===320) await snap('sbp-320');
      await $('#bk-preview summary').click();
      assert.match(await text($('#bk-preview details')),/11 000 ₽.*5 500 ₽/);
      await $('#bk-preview summary').click();
      await action('Пример на телефоне');
      assert.match(await text(demo),/5 000 ₽.*получателя/);
      await $('#bk-sbp').click();
      await action('Показать пример QR-кода');
      assert(await $('.bk-qr').isVisible());
      await $('#bk-card').click();
      assert.match(await text(demo),/картой.*5 000 ₽/);
      await $('#bk-loan').click();
      assert.match(await text(demo),/6 000 ₽.*ВТБ.*5 500 ₽/);
      assert(await modal.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
      if (width===1440) await snap('limit','#bk-modal');
      await action('Пример отказа');
      assert.match(await text(demo),/не одобрен.*11 500 ₽/);
      for(const expires of [true,false]) {
        await $('#bk-loan').click();
        await action('Пример одобрения');
        assert.match(await text(demo),/Оплаты в рассрочку ещё не было/);
        await action('Показать заезд');
        if (expires) {
          await action('Лимит истёк');
          assert.match(await text(demo),/истёк.*11 500 ₽/);
          continue;
        }
        if (width===390) await snap('arrival');
        await action('Пример подтверждения гостем');
        assert.match(await text(demo),/Ждём подтверждения/);
        await action('Пример ответа банка');
        assert.match(await text(demo),/6 000 ₽.*5 000 ₽.*5 500 ₽/);
      }
      await $('#bk-edit').click();
    }
    await $('#bk-draft').click();
    assert.equal(await $('#bk-preview details').count(),0);
    assert.match(await text($('#bk-preview')),/Запрос не отправлен/);
    await $('#bk-close').click();
    await page.goto(pathToFileURL(local('design/exports/Oma-Kodi-v3-preview.html')).href+'#valaam');
    await page.waitForFunction(()=>document.querySelector('#valaam').open);
    await $('.hero-jay').click();
    await $('[data-open="camera-modal"]').click();
    await page.waitForFunction(()=>document.querySelector('#camera-modal video').readyState>=2);
    await page.keyboard.press('Escape');
    assert.equal(await $('#camera-modal').isVisible(),false);
    assert.deepEqual(errors,[]);
    console.log('PASS layout, menu, tour, seasons, quote, payment alternatives, zero balance, approval, rejection, expiry, confirmation, offline');
  } finally {await context.close();}
}
run().catch(err=>{console.error(err.message.slice(0,600),err.stack.split('\n').filter(l=>l.includes('qa.cjs:')).slice(-3));process.exitCode=1;});
