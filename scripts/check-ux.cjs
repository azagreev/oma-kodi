'use strict';

// node scripts/check-ux.cjs build/landing/v3/base/Oma-Kodi.html before
// node scripts/check-ux.cjs design/exports/Oma-Kodi.html after
// Нужны локальные Chrome и Playwright. Отчёты отдельных запусков не перезаписываются.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { createHash } = require('node:crypto');
const root = fs.realpathSync(path.resolve(__dirname, '..'));

function inside(file) {
  const relative = path.relative(root, file);
  assert(relative && !path.isAbsolute(relative) && relative !== '..' && !relative.startsWith('..' + path.sep),
    'Путь вне проекта');
  return file;
}

function folder(parent, name) {
  const file = inside(path.join(parent, name));
  if (!fs.lstatSync(file, { throwIfNoEntry: false })) fs.mkdirSync(file);
  const info = fs.lstatSync(file);
  assert(info.isDirectory() && !info.isSymbolicLink(), 'Ожидался локальный каталог без ссылок');
  return inside(fs.realpathSync(file));
}

function luminance(rgb) {
  const [r, g, b] = rgb.slice(0, 3).map(n => n / 255)
    .map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4);
  return .2126 * r + .7152 * g + .0722 * b;
}

function contrast(a, b) {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
}

async function transport(page, check) {
  await page.setViewportSize({ width: 375, height: 812 });
  for (const season of ['summer', 'winter', 'spring', 'autumn']) {
    await page.locator('[data-view="' + season + '"]').click();
    for (const route of ['train', 'car']) {
      await page.locator('[aria-controls="by-' + route + '"]').click();
      await page.mouse.move(1, 1);
      const buttons = await page.locator('.transit button').evaluateAll(items => items.map(button => {
        const controls = button.getAttribute('aria-controls');
        const rgb = el => getComputedStyle(el).backgroundColor.match(/[\d.]+/g).map(Number);
        let bg = rgb(button);
        for (let el = button.parentElement; el && bg[3] === 0; el = el.parentElement) bg = rgb(el);
        return { controls, bg, active: button.getAttribute('aria-pressed') === 'true',
          shown: !!document.getElementById(controls).getClientRects().length };
      }));
      assert.equal(buttons.length, 2);
      const ratio = contrast(buttons[0].bg, buttons[1].bg);
      const correct = buttons.every(b => b.active === (b.controls === 'by-' + route) && b.shown === b.active);
      check('transport', correct && ratio >= 3, { season, route, buttons, ratio });
    }
  }
}

// Декодируем PNG в памяти браузера без дополнительных пакетов и без записи на диск.
async function pixels(page, first, second, areas, mode) {
  return page.evaluate(async ({ first, second, areas, mode }) => {
    async function decode(data) {
      const img = new Image();
      img.src = 'data:image/png;base64,' + data;
      await img.decode();
      const canvas = document.createElement('canvas');
      canvas.width = img.width;
      canvas.height = img.height;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(img, 0, 0);
      return ctx.getImageData(0, 0, img.width, img.height);
    }
    const [a, b] = await Promise.all([decode(first), decode(second)]);
    if (a.width !== b.width || a.height !== b.height) throw Error('Размер скриншота изменился');
    const linear = n => n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4;
    const lum = ([r, g, b]) => .2126 * linear(r / 255) + .7152 * linear(g / 255) + .0722 * linear(b / 255);
    return areas.map(({ left, right, top, bottom, color, name }) => {
      const values = [];
      for (let y = Math.max(0, Math.floor(top)); y < Math.min(a.height, Math.ceil(bottom)); y++) {
        for (let x = Math.max(0, Math.floor(left)); x < Math.min(a.width, Math.ceil(right)); x++) {
          const i = 4 * (y * a.width + x);
          const p = [a.data[i], a.data[i + 1], a.data[i + 2]];
          const q = [b.data[i], b.data[i + 1], b.data[i + 2]];
          if (mode === 'text' && !(q[0] > 195 && q[1] < 65 && q[2] > 195)) continue;
          const u = lum(p), v = lum(color || q);
          values.push((Math.max(u, v) + .05) / (Math.min(u, v) + .05));
        }
      }
      values.sort((a, b) => a - b);
      if (mode === 'focus') return { changed: values.filter(n => n >= 3).length };
      return { text: name, samples: values.length, below: values.filter(n => n < 4.5).length,
        minimum: values[0], median: values[Math.floor(values.length / 2)] };
    });
  }, { first: first.toString('base64'), second: second.toString('base64'), areas, mode });
}

async function temporaryStyle(page, content) {
  const style = await page.addStyleTag({ content });
  try { return await page.screenshot(); }
  finally { await style.evaluate(node => node.remove()); }
}

async function drawerFocus(page, check) {
  await page.locator('#toggle').press('Enter');
  await page.mouse.move(0, 0);
  const target = page.locator('.drawer [data-book]');
  const focused = () => target.evaluate(el => el === document.activeElement && el.matches(':focus-visible'));
  for (let i = 0; i < 24 && !(await focused()); i++) await page.keyboard.press('Tab');
  const keyboard = await focused();
  const { x, y, width, height } = await target.boundingBox();
  const before = await page.screenshot();
  const suppressed = await temporaryStyle(page,
    '.drawer [data-book]:focus-visible{outline:none!important;box-shadow:none!important}');
  const [result] = await pixels(page, before, suppressed, [
    { left: x - 12, right: x + width + 12, top: y - 12, bottom: y + height + 12 },
  ], 'focus');
  // Не принимаем одиночный случайный пиксель за видимый индикатор.
  check('drawer-focus', keyboard && result.changed >= width,
    { keyboard, changedPixelsAtLeast3to1: result.changed, buttonWidth: width });
  await page.keyboard.press('Escape');
}

async function closeAfterScroll(page, check, selector) {
  await page.locator(selector === '.drawer' ? '#toggle' : 'footer [data-credits]').click();
  const dialog = page.locator(selector);
  const scroll = await dialog.evaluate(el => {
    const boxes = [el, ...el.querySelectorAll('*')].filter(node =>
      /auto|scroll/.test(getComputedStyle(node).overflowY) && node.scrollHeight > node.clientHeight);
    return boxes.map(node => {
      node.scrollTop = node.scrollHeight;
      return { box: node.className, top: node.scrollTop };
    });
  });
  const button = await dialog.locator('[data-close]').evaluate(el => {
    const b = el.getBoundingClientRect(), d = el.closest('dialog').getBoundingClientRect();
    const x = b.x + b.width / 2, y = b.y + b.height / 2;
    return { x, y, visible: b.width > 0 && b.height > 0 && b.top >= Math.max(0, d.top) - 1 &&
      b.bottom <= Math.min(innerHeight, d.bottom) + 1 && b.left >= 0 && b.right <= innerWidth &&
      el.contains(document.elementFromPoint(x, y)) };
  });
  // locator.click() сам прокрутил бы содержимое к скрытой кнопке.
  if (button.visible) await page.mouse.click(button.x, button.y);
  const closed = !(await dialog.isVisible());
  check('close-after-scroll', button.visible && closed, { selector, scroll, button, closed });
  if (!closed) await page.keyboard.press('Escape');
}

async function reviews(page, check) {
  await page.locator('.reviews').evaluate(el => el.scrollIntoView({ block: 'center' }));
  const next = page.locator('[data-quote="1"]');
  const b = await next.boundingBox();
  const x = b.x + b.width / 2, y = b.y + b.height / 2;
  const text = () => page.locator('#review').innerText();
  const titles = [await text()], tops = [b.y];
  for (let i = 0; i < 3; i++) {
    await page.mouse.click(x, y);
    titles.push(await text());
    tops.push((await next.boundingBox()).y);
  }
  check('reviews', new Set(titles.slice(0, 3)).size === 3 && titles[0] === titles[3],
    { x, y, titles, tops });
}

async function photoContrast(page, check) {
  for (const [width, height] of [[320, 568], [375, 812], [768, 1024], [1101, 768], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    for (const season of ['summer', 'spring', 'autumn', 'winter']) {
      await page.locator('[data-view="' + season + '"]').click();
      await page.mouse.move(0, 0);
      await page.evaluate(async () => {
        window.scrollTo(0, 0);
        await document.querySelector('.landscape img.shown').decode();
      });
      const selectors = width <= 1050 ? ['.cam-mobile', '.hero .eyebrow'] :
        ['.mast .outline', '.mast nav a', '.hero-birds span'];
      const areas = await page.evaluate(selectors => selectors.flatMap(sel => {
        const nodes = [...document.querySelectorAll(sel)].filter(el => el.getClientRects().length);
        if (!nodes.length) throw Error('Не найден текст ' + sel);
        return nodes.map(el => {
          const { left, right, top, bottom } = el.getBoundingClientRect();
          return { name: el.innerText.trim(), left, right, top, bottom,
            color: getComputedStyle(el).color.match(/[\d.]+/g).map(Number) };
        });
      }), selectors);
      // Убираем лишь заливку текста, сохраняя тень и подложку. Вторая маска выделяет
      // внутренние пиксели букв, исключая соседние участки фото и края сглаживания.
      const rule = selectors.map(sel => sel + ',' + sel + ' *').join(',');
      const capture = color => temporaryStyle(page, rule + '{-webkit-text-fill-color:' + color + '!important}');
      const results = await pixels(page, await capture('transparent'), await capture('magenta'), areas, 'text');
      for (const result of results) check('photo-contrast', result.samples > 0 && !result.below,
        { season, ...result });
    }
  }
}

async function main() {
  const [source, label] = process.argv.slice(2);
  assert(process.argv.length === 4 && /^[a-zA-Z0-9_-]{1,40}$/.test(label) && /\.html$/i.test(source),
    'node scripts/check-ux.cjs <автономная копия.html> <before|after|метка>');
  const input = inside(fs.realpathSync(inside(path.resolve(root, source))));
  const work = ['build', 'landing', 'v3', 'uxa'].reduce(folder, root);
  const run = inside(fs.realpathSync(fs.mkdtempSync(path.join(work, label + '-'))));
  const profile = folder(run, 'profile');
  process.env.TEMP = process.env.TMP = process.env.TMPDIR = run;
  const { chromium } = require('playwright');
  const report = { label, source: path.relative(root, input),
    sha256: createHash('sha256').update(fs.readFileSync(input)).digest('hex'), checks: [] };
  const context = await chromium.launchPersistentContext(profile, {
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: true, offline: true, reducedMotion: 'reduce', acceptDownloads: false, deviceScaleFactor: 1,
    args: ['--disable-background-networking', '--disable-component-update', '--disable-sync',
      '--disable-breakpad', '--disable-crash-reporter', '--host-resolver-rules=MAP * ~NOTFOUND'],
  });
  try {
    const page = context.pages()[0] || await context.newPage();
    await context.route(/^https?:/, route => route.abort());
    const check = (name, ok, details) => report.checks.push({ ...details, name, ok, ...page.viewportSize() });
    const load = async (width, height) => {
      await page.setViewportSize({ width, height });
      await page.goto(pathToFileURL(input).href);
      await page.evaluate(() => document.fonts.ready);
    };
    await load(375, 812);
    report.browser = await page.evaluate(() => navigator.userAgent);
    await transport(page, check);
    for (const [width, height] of [[320, 568], [375, 812], [844, 390]]) {
      await load(width, height);
      await drawerFocus(page, check);
      for (const selector of ['.drawer', '.sources']) await closeAfterScroll(page, check, selector);
    }
    for (const [width, height] of [[320, 568], [375, 812], [1440, 900]]) {
      await load(width, height);
      await reviews(page, check);
    }
    await photoContrast(page, check);
    report.completed = true;
  } catch (err) {
    report.completed = false;
    report.error = err.message;
    throw err;
  } finally {
    await context.close();
    const file = inside(path.join(run, 'report.json'));
    fs.writeFileSync(file, JSON.stringify(report, null, 2) + '\n', { flag: 'wx' });
    console.log(path.relative(root, file));
    for (const name of new Set(report.checks.map(item => item.name))) {
      const rows = report.checks.filter(item => item.name === name);
      console.log(name, rows.filter(item => item.ok).length + '/' + rows.length);
    }
    if (report.checks.some(item => !item.ok)) process.exitCode = 1;
  }
}

main().catch(error => { console.error(error.message); process.exitCode = 2; });
