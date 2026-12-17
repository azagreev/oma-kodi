'use strict';

const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const { browser, local } = require('../../../../design/island/capture.cjs');

const standalone = 'design/exports/Oma-Kodi-v2.html';
const staged = 'design/exports/Oma-Kodi-v2/index.html';

async function checkFlow(page, path) {
  const appErrors = [];
  const externalRequests = [];
  const submissions = [];
  page.on('pageerror', error => appErrors.push(error.message));
  page.on('request', request => {
    if (/^https?:/i.test(request.url())) externalRequests.push(request.url());
    if (!['GET', 'HEAD'].includes(request.method())) submissions.push(request.method());
  });
  await page.addInitScript(() => {
    const LocalDate = Date;
    const fixed = new LocalDate(2027, 4, 20, 12).valueOf();
    window.Date = class extends LocalDate {
      constructor(...args) {
        super(...(args.length ? args : [fixed]));
      }

      static now() {
        return fixed;
      }
    };
  });

  const uri = pathToFileURL(local(path)).href;
  await page.goto(uri);
  const item = (area, key) => page.locator(`${area} [data-bk="${key}"]`);
  const calendar = page.locator('#bk-calendar');
  const summary = page.locator('#request .bk-summary');
  const catalog = page.locator('#services');
  const dialog = page.locator('#bk-modal');
  const draft = page.locator('#bk-preview');
  const adultPlus = page.getByRole('button', { name: 'Взрослые, увеличить' });
  const adultMinus = page.getByRole('button', { name: 'Взрослые, уменьшить' });
  const childPlus = page.getByRole('button', { name: 'Дети, увеличить' });
  const childMinus = page.getByRole('button', { name: 'Дети, уменьшить' });
  const total = area => page.locator(`${area} .bk-total`);
  const clean = text => text.replace(/\s+/gu, ' ').trim();

  await page.locator('#bk-prev').press('Enter');
  assert(await page.locator('#bk-prev').isDisabled());
  assert.equal(await page.evaluate(()=>document.activeElement.id),'bk-next');
  await page.locator('#bk-next').press('Enter');

  async function amount(area, label, expected) {
    const row = total(area).locator('.bk-row').filter({
      has: page.getByText(label, { exact: true })
    });
    const digits = (await row.locator('b').textContent()).replace(/\D/gu, '');
    assert.ok(digits, `${label}: сумма отсутствует`);
    assert.equal(Number(digits), expected, `${area}: ${label}`);
  }

  function date(day, month = 'июня') {
    return calendar.getByRole('button', { name: new RegExp(`^${day} ${month} 2027,`) });
  }

  await page.locator('#bk-draft').click();
  assert.equal(await dialog.isVisible(), false, 'Без дат и периода черновик не открывается');
  assert.match(await page.locator('#bk-guide').innerText(), /Выберите заезд/);

  await item('#services', 'boat').check();
  assert.equal(await item('#request', 'boat').isChecked(), true);
  await amount('#request', 'Услуги', 1000);
  await item('#request', 'bath').check();
  assert.equal(await item('#services', 'bath').isChecked(), true);
  await amount('#services', 'Услуги', 5500);
  await amount('#request', 'Услуги', 5500);
  assert.match(await total('#request').innerText(), /выберите заезд и выезд/);
  assert.equal(await page.locator('#bk-pay').isVisible(), false);

  await catalog.getByRole('button', { name: 'Зима', exact: true }).click();
  assert.equal(await calendar.isVisible(), false);
  assert.equal(await item('#request', 'boat').isVisible(), false);
  assert.equal(await item('#services', 'sled').isVisible(), true);
  assert.match(await total('#request').innerText(), /Вне сезона.*Вёсельная лодка/);
  await amount('#request', 'Услуги', 4500);
  await item('#request', 'sled').check();
  await amount('#services', 'Услуги', 4800);
  await page.locator('#bk-draft').click();
  assert.match(await draft.innerText(), /Зима · без точных дат/);
  assert.match(await draft.innerText(), /Запрос не отправлен/);
  assert.doesNotMatch(await draft.innerText(), /Предварительно|Аванс/);
  await page.locator('#bk-edit').click();

  await page.locator('[data-season-key="autumn"]').click();
  assert.equal(await page.locator('#plan-season').textContent(), 'Осень');
  assert.match(await page.locator('#bk-when').innerText(), /Осень · без точных дат/);
  await page.locator('#bk-period').getByRole('button', { name: 'Лето', exact: true }).click();
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.period),'summer');
  assert.equal(await item('#services', 'boat').isChecked(), true);
  assert.equal(await item('#request', 'sled').isVisible(), false);
  await amount('#request', 'Услуги', 5500);
  await page.locator('#bk-flex').click();
  assert.match(await page.locator('#bk-month').innerText(), /Июнь 2027/);
  assert.equal(await date(6).isDisabled(), true, 'Занятая ночь закрыта для заезда');
  await date(4).press('Enter');
  assert(await date(5).evaluate(b=>b===document.activeElement));
  assert.equal(await page.locator('#bk-pay').isVisible(), false);
  await page.locator('#bk-draft').click();
  assert.equal(await dialog.isVisible(), false);
  assert.match(await page.locator('#bk-guide').innerText(), /Укажите день выезда/);
  assert.equal(await date(6).isEnabled(), true, 'Выезд утром первого занятого дня разрешён');
  assert.equal(await date(7).isDisabled(), true, 'Нельзя продлить бронь через занятый день');
  await date(6).click();
  assert.match(await date(6).getAttribute('aria-label'), /выезд/);
  assert.match(await date(6).innerText(), /выезд/);
  assert.equal(await calendar.locator('.bk-picked').count(), 2);
  await amount('#request', 'Дом · 2 ночи', 11000);
  await amount('#request', 'Предварительно', 16500);
  await amount('#request', 'Аванс', 5000);
  await amount('#request', 'При заезде', 11500);
  assert.match(await summary.locator('.bk-boat').innerText(), /На 2027 год даты не подтверждены/);

  await page.locator('[data-season-key="winter"]').click();
  assert.equal(await page.locator('#plan-season').textContent(), 'Лето', 'Даты важнее сезона на первом экране');
  await adultPlus.click();
  await adultPlus.click();
  assert.equal(await childPlus.isDisabled(), true);
  await page.locator('#pick-idea').click();
  assert.match(await page.locator('#plan-note').innerText(), /до 4 гостей/);
  assert.equal(await page.locator('#bk-plan').isVisible(), false);
  await adultMinus.click();
  await page.locator('#age').selectOption('school');
  await page.locator('#arrival').selectOption('train');
  assert.match(await page.locator('#ride-tip').innerText(), /такси/);
  await page.locator('[data-idea="wet"]').click();
  const rainyIdea = await page.locator('#idea-title').innerText();
  assert.ok(rainyIdea.trim());
  await page.locator('#pick-idea').click();
  assert.match(await page.locator('#bk-when').innerText(), /Взрослых: 3 · Детей: 1/);
  assert.equal(await adultPlus.isDisabled(), true);
  assert.equal(await childPlus.isDisabled(), true);
  assert.equal(await page.locator('#bk-plan').isVisible(), true);

  await page.locator('#bk-name').fill('Тестовый гость');
  await page.locator('#bk-contact').fill('guest@example.test');
  await page.locator('#bk-note').fill('Пример пожелания');
  await page.locator('#bk-draft').click();
  const preview = clean(await draft.innerText());
  for (const token of ['С детьми', 'Со школьником', 'На поезде', rainyIdea,
    'Взрослых: 3 · Детей: 1', 'guest@example.test', 'Пример пожелания', 'Запрос не отправлен']) {
    assert.ok(preview.includes(token), `В черновике нет «${token}»`);
  }
  assert.equal(await page.locator('#bk-payment').isVisible(), false);
  await page.keyboard.press('Escape');
  assert.equal(await dialog.isVisible(), false);
  await page.locator('#bk-plan input').uncheck();
  await page.locator('#bk-draft').click();
  assert.doesNotMatch(await draft.innerText(), /С детьми/);
  assert.match(await draft.innerText(), /Пример пожелания/);
  await page.locator('#bk-close').click();
  await page.locator('#pick-idea').click();
  assert.equal(await page.locator('#bk-plan input').isChecked(),true);
  await page.locator('#bk-draft').click();
  assert.match(await draft.innerText(), /С детьми/);
  await page.locator('#bk-close').click();
  await childMinus.click();
  assert.equal(await page.locator('#bk-plan').isVisible(), false);
  assert.match(await page.locator('#bk-when').innerText(), /Детей: 0/);

  await page.locator('#bk-pay').click();
  assert.match(await page.locator('#bk-title').innerText(), /Пример предоплаты/);
  assert.doesNotMatch(await draft.innerText(), /guest@example\.test/);
  assert.match(clean(await page.locator('#bk-example').innerText()), /Карта.*5 000 ₽/);
  await page.locator('#bk-sbp').click();
  assert.match(clean(await page.locator('#bk-example').innerText()), /Макет QR-кода СБП.*5 000 ₽/);
  assert.match(await page.locator('#bk-payment').innerText(), /без списания денег и создания брони/);
  await page.locator('#bk-edit').click();

  await page.locator('#bk-reset').click();
  assert.equal(await calendar.locator('.bk-picked').count(), 0);
  assert.equal(await page.locator('#bk-pay').isVisible(), false);
  assert.match(await page.locator('#bk-when').innerText(), /без точных дат/);
  assert.match(await page.locator('#bk-when').innerText(), /Взрослых: 3 · Детей: 0/);
  assert.equal(await item('#request', 'bath').isChecked(), true);
  await catalog.getByRole('button', { name: 'Снять отметки всех сезонов' }).click();
  await amount('#request', 'Услуги', 0);
  await catalog.getByRole('button', { name: 'Зима', exact: true }).click();
  assert.equal(await item('#request', 'sled').isChecked(), false);
  await amount('#request', 'Услуги', 0);
  assert.equal(page.url().split('#')[0], uri, 'Действия не открывают стороннюю страницу');
  assert.deepEqual(appErrors, [], 'Ошибки JavaScript');
  assert.deepEqual(submissions, [], 'Ничего не отправлено');
  assert.deepEqual(externalRequests, [], 'Внешние запросы отсутствуют');
}

async function main() {
  const args = process.argv.slice(2);
  const paths = args.length ? args : [standalone, staged];
  const context = await browser();
  try {
    for (const path of paths) {
      const page = context.pages()[0] || await context.newPage();
      await checkFlow(page, path);
      console.log(`PASS ${path}`);
      await page.close();
    }
  } finally {
    await context.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
