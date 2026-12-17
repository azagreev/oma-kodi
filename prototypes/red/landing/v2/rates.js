// Вымышленные ночи и цены за весь дом для локальной демонстрации.
(() => {
  'use strict';

  const busy = new Set([6, 7, 8, 15, 16, 17, 24, 25]);
  const day = (date, offset = 0) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + offset, 12);
  function night(date) {
    if (!date || !Number.isFinite(+date) || busy.has(date.getDate())) return null;
    return [5, 6].includes(date.getDay()) ? 5500 : 4500;
  }

  // Утром первой занятой ночи ещё можно выехать.
  function lastCheckout(arrival) {
    if (night(arrival) === null) return null;
    let date = day(arrival, 1);
    while (night(date) !== null) date = day(date, 1);
    return date;
  }

  function stay(arrival, departure) {
    if (!arrival || !departure) return null;
    const first = day(arrival), end = day(departure);
    if (!(end > first)) return null;
    let total = 0, nights = 0;
    for (let date = first; date < end; date = day(date, 1)) {
      const price = night(date);
      if (price === null) return null;
      total += price;
      nights++;
    }
    return { nights, total };
  }

  const seasonOf = date => ['winter', 'spring', 'summer', 'autumn'][Math.floor((date.getMonth() + 1) % 12 / 3)];
  // Демо. Каждая отметка добавляет ровно одну единицу за поездку.
  const services = {
    boat:   { price: 1000, unit: 'прогулка' },
    bike:   { price: 600,  unit: 'день', seasons: ['spring', 'summer', 'autumn'] },
    sled:   { price: 300,  unit: 'день', seasons: ['winter'] },
    tube:   { price: 400,  unit: 'день', seasons: ['winter'] },
    bath:   { price: 4500, unit: '2 часа · демо' },
    fire:   { price: 500,  unit: 'вязанка дров' },
    tea:    { price: 450,  unit: 'чаепитие' },
    garden: { price: 250,  unit: 'набор семян', seasons: ['summer'] }
  };
  // Карелия, Сортавальский округ. Закрытие с 14 ноября, этот день исключён.
  // Подтверждён только 2026 год. Для демо будущих лет показываем явную оговорку.
  const navigation = { 2026: { start: 501, closed: 1114 } };
  function inNavigation(date) {
    const period = navigation[date.getFullYear()] || navigation[2026];
    const md = (date.getMonth() + 1) * 100 + date.getDate();
    return md >= period.start && md < period.closed;
  }
  function split(lodging, extras = 0) {
    const advance = Math.min(lodging, 5000);
    return { advance, rest: lodging + extras - advance };
  }
  function quote({ arrival, departure, period }, selected) {
    const lodging = stay(arrival, departure);
    const nights = arrival ? Array.from({ length: lodging?.nights || 1 }, (_, i) => day(arrival, i)) : [];
    const seasons = new Set(nights.length ? nights.map(seasonOf) : [period]);
    const boatDate = nights.find(inNavigation);
    const available = Object.keys(services).filter(key => {
      if (key === 'boat') return nights.length ? !!boatDate : period !== 'winter';
      return !services[key].seasons || services[key].seasons.some(s => seasons.has(s));
    });
    const items = available.filter(key => selected.has(key));
    const extras = items.reduce((sum, key) => sum + services[key].price, 0);
    const total = lodging ? lodging.total + extras : null;
    const year = boatDate?.getFullYear();
    const navigationNote = navigation[year] ? 'Навигация с 1 мая по 13 ноября 2026 г.' :
      'Ориентир по 2026 году — с 1 мая по 13 ноября. ' +
      (year ? 'На ' + year + ' год даты не подтверждены.' : 'Даты следующего сезона пока не подтверждены.');
    return { available, items, extras, lodging, total, navigationNote,
      ...lodging && split(lodging.total, extras) };
  }
  window.OmaRates = { night, stay, lastCheckout, split, services, seasonOf, quote };
})();
