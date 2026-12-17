'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const file = join(__dirname, 'rates.js');
const window = {};
runInNewContext(readFileSync(file, 'utf8'), { window }, { filename: file });
const rates = window.OmaRates;
const date = (year, month, day) => new Date(year, month - 1, day, 12);
const quote = (arrival, departure, items) => rates.quote({ arrival, departure }, new Set(items));

test('границы четырёх сезонов', () => {
  for (const [month, day, expected] of [
    [2, 28, 'winter'], [3, 1, 'spring'],
    [5, 31, 'spring'], [6, 1, 'summer'],
    [8, 31, 'summer'], [9, 1, 'autumn'],
    [11, 30, 'autumn'], [12, 1, 'winter'],
  ]) {
    assert.equal(rates.seasonOf(date(2026, month, day)), expected, `2026-${month}-${day}`);
  }
});

test('аванс ограничен стоимостью проживания и 5 000 ₽', () => {
  assert.deepEqual({ ...rates.split(4500, 4500) }, { advance: 4500, rest: 4500 });
  assert.deepEqual({ ...rates.split(5500, 0) }, { advance: 5000, rest: 500 });
  const result = quote(date(2027, 6, 4), date(2027, 6, 6), ['bath', 'boat']);
  assert.deepEqual({ ...result.lodging }, { nights: 2, total: 11000 });
  assert.equal(result.extras, 5500);
  assert.equal(result.total, 16500);
  assert.equal(result.advance, 5000);
  assert.equal(result.rest, 11500);
});

test('первая занятая ночь допустима как дата выезда', () => {
  const arrival = date(2027, 6, 5);
  const busy = date(2027, 6, 6);
  assert.equal(rates.night(busy), null);
  assert.equal(rates.lastCheckout(busy), null);
  assert.equal(+rates.lastCheckout(arrival), +busy);
  assert.deepEqual({ ...rates.stay(arrival, busy) }, { nights: 1, total: 5500 });
  assert.equal(rates.stay(arrival, date(2027, 6, 7)), null);
  assert.equal(rates.stay(busy, date(2027, 6, 9)), null);
  assert.equal(rates.stay(arrival, arrival), null);
});

test('переход месяца сохраняет границу выезда и цены ночей', () => {
  const arrival = date(2027, 5, 31);
  assert.equal(+rates.lastCheckout(arrival), +date(2027, 6, 6));
  assert.deepEqual({ ...rates.stay(arrival, date(2027, 6, 2)) }, { nights: 2, total: 9000 });
});

test('лодка доступна с 1 мая по 13 ноября по ночам проживания', () => {
  for (const [month, day, expected] of [[4, 30, false], [5, 1, true], [11, 13, true], [11, 14, false]]) {
    const result = quote(date(2026, month, day), date(2026, month, day + 1), ['boat']);
    assert.ok(result.lodging);
    assert.equal(result.available.includes('boat'), expected);
    assert.equal(result.items.includes('boat'), expected);
    assert.equal(result.extras, expected ? 1000 : 0);
  }
  const acrossOpening = quote(date(2026, 4, 30), date(2026, 5, 2), ['boat']);
  assert.equal(acrossOpening.extras, 1000);
  assert.match(acrossOpening.navigationNote, /2026 г\./);
  const future = quote(date(2027, 5, 1), date(2027, 5, 2), ['boat']);
  assert.equal(future.items.includes('boat'), true);
  assert.match(future.navigationNote, /На 2027 год даты не подтверждены/);
});

test('без точных дат сезон меняет услуги без расчёта проживания', () => {
  const items = new Set(['boat', 'bike', 'sled', 'garden']);
  const winter = rates.quote({ period: 'winter' }, items);
  const summer = rates.quote({ period: 'summer' }, items);
  assert.deepEqual([...winter.items], ['sled']);
  assert.deepEqual([...summer.items], ['boat', 'bike', 'garden']);
  assert.equal(winter.extras, 300);
  assert.equal(summer.extras, 1850);
  assert.equal(summer.total, null);
  assert.equal(summer.advance, undefined);
  assert.match(summer.navigationNote, /даты следующего сезона пока не подтверждены/i);
});
