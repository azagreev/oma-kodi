(() => {
  'use strict';

  const seasons = { spring: 'Весна', summer: 'Лето', autumn: 'Осень', winter: 'Зима' };
  const months = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь',
    'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];
  const monthRanges = ['март — май', 'июнь — август', 'сентябрь — ноябрь', 'декабрь — февраль'];
  const seasonOf = window.OmaRates.seasonOf;
  const siteSeason = () => Object.hasOwn(seasons, window.Oma?.season) ? window.Oma.season : seasonOf(new Date());
  const pad = n => String(n).padStart(2, '0');
  const iso = date => date ? `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` : '';
  const rates = window.OmaRates;
  const rubles = amount => amount.toLocaleString('ru-RU') + ' ₽';
  const duration = n => n + (n === 1 ? ' ночь' : n >= 2 && n <= 4 ? ' ночи' : ' ночей');
  const at = (date, day, offset = 0) => new Date(date.getFullYear(), date.getMonth() + offset, day, 12);
  const today = () => {
    const now = new Date();
    return at(now, now.getDate());
  };
  const display = date => date.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' }).replace(/\s*г\.$/, '');
  function seasonStart(season) {
    let date = at(today(), 1);
    while (seasonOf(date) !== season) date = at(date, 1, 1);
    return date;
  }
  const fresh = () => ({ arrival: null, departure: null, adults: 2, children: 0, flexible: false, period: '' });
  let trip = fresh();
  const el = key => document.getElementById('bk-' + key);
  const all = selector => document.querySelectorAll(selector);
  const selected = new Set();
  window.Oma.includeChild=()=>{
    if(!trip.children && trip.adults<content.house.maxGuests){trip.children=1;change()}
  };
  const names = {boat:'Вёсельная лодка',bike:'Велосипед',sled:'Санки',tube:'Ватрушка',bath:'Баня с веником',fire:'Вечер у очага',tea:'Самовар и варенье',garden:'Грядка для ребёнка'};
  const season = () => trip.arrival ? seasonOf(trip.arrival) : trip.period || siteSeason();
  const quote = () => rates.quote({...trip, period:season()}, selected);
  let month = seasonStart(season());
  function change(sync = false) {
    if (sync) window.Oma.setSeason(season());
    window.Oma.stay = {arrival:iso(trip.arrival),departure:iso(trip.departure),adults:trip.adults,children:trip.children,period:trip.period};
    render();
    document.dispatchEvent(new Event('oma:stay'));
  }
  function periodPicker(container) {
    container.innerHTML = '';
    Object.keys(seasons).forEach((key,i) => {
      const button = document.createElement('button');
      button.className = 'bk-link';
      button.textContent = seasons[key];
      button.dataset.period=key;
      button.title = monthRanges[i];
      button.setAttribute('aria-pressed',season()===key);
      button.onclick = () => {
        trip.period = key;
        month = seasonStart(key);
        change(true);
        container.querySelector('[data-period="'+key+'"]')?.focus({preventScroll:true});
      };
      container.append(button);
    });
  }
  function calendar() {
    const {arrival,departure,period} = trip;
    el('calendar').hidden = !!period;
    el('period').hidden = !period;
    el('flex').textContent = period ? 'Выбрать точные даты' : 'Пока без точных дат';
    if (period) return periodPicker(el('period'));
    el('month').textContent = months[month.getMonth()]+' '+month.getFullYear();
    el('prev').disabled = +month <= +at(today(),1);
    const last = arrival && !departure && rates.lastCheckout(arrival);
    el('guide').textContent = last ? 'Выберите выезд до '+display(last)+' включительно' : departure ? 'Чтобы изменить даты, выберите новый заезд' : 'Выберите день заезда';
    const grid = el('grid');
    grid.innerHTML = 'Пн Вт Ср Чт Пт Сб Вс'.split(' ').map(d=>'<span>'+d+'</span>').join('');
    for(let i=1;i<=at(month,0,1).getDate();i++) {
      const date=at(month,i), price=rates.night(date);
      const b=document.createElement('button');
      if(i===1) b.style.gridColumnStart=(date.getDay()+6)%7+1;
      const checkout=last && date>arrival;
      b.disabled = date<today() || (checkout ? date>last : !price || (last && +date===+arrival));
      b.className='bk-day';
      if(+date===+arrival || +date===+departure) b.classList.add('bk-picked');
      else if(arrival && date>arrival && date<departure) b.classList.add('bk-between');
      const leaving=+date===+departure || (checkout && !b.disabled && !price);
      const detail=leaving ? 'выезд' : price ? rubles(price) : 'занято';
      b.innerHTML='<strong>'+i+'</strong><span>'+(leaving ? detail : price || '—')+'</span>';
      b.setAttribute('aria-label',display(date)+', '+detail);
      b.onclick=()=>{
        if(checkout) trip.departure=date;
        else Object.assign(trip,{arrival:date,departure:null,period:''});
        change(!checkout);
        const days=Array.from(grid.querySelectorAll('button'));
        (days.slice(i-1).find(day=>!day.disabled) || el('next')).focus({preventScroll:true});
      };
      grid.append(b);
    }
  }
  el('prev').onclick=()=>{
    month=at(month,1,-1);
    calendar();
    if(el('prev').disabled)el('next').focus({preventScroll:true});
  };
  el('next').onclick=()=>{month=at(month,1,1); calendar()};
  el('reset').onclick=()=>{
    Object.assign(trip,{arrival:null,departure:null,period:''});
    month=seasonStart(season());
    change();
  };
  el('flex').onclick=()=>{
    const key=season();
    Object.assign(trip,{arrival:null,departure:null,period:trip.period?'':key});
    month=seasonStart(key);
    change(true);
  };
  const guests=document.querySelector('.bk-guests');
  for(const [key,name] of [['adults','Взрослые'],['children','Дети']]) {
    const row=document.createElement('div');
    row.className='bk-row';
    row.innerHTML='<span>'+name+'</span><button class="bk-round" aria-label="'+name+', уменьшить">−</button><output></output><button class="bk-round" aria-label="'+name+', увеличить">+</button>';
    row.firstElementChild.nextElementSibling.onclick=()=>{trip[key]--;change()};
    row.lastElementChild.onclick=()=>{trip[key]++;change()};
    guests.append(row);
  }
  const hint='Мы проверим доступность выбранных услуг на ваши даты и ответим отдельно.';
  all('.bk-options').forEach(box=>{
    box.innerHTML='<div class="bk-picker"></div><p>Отметьте, что может понадобиться. Мы проверим доступность на ваши даты и ответим отдельно.</p>'+
      Object.entries(names).map(([k,name])=>'<label class="bk-row"><input type="checkbox" data-bk="'+k+'"><span>'+name+'</span><strong>'+rubles(rates.services[k].price)+'<small>'+rates.services[k].unit+'</small></strong></label>').join('')+
      '<small class="bk-boat"></small><small>По одной единице на поездку. Цены для примера.</small><button class="bk-link">Снять отметки всех сезонов</button>';
    box.lastElementChild.onclick=()=>{selected.clear();render()};
    box.onchange=e=>{
      const key=e.target.dataset.bk;
      if(e.target.checked) selected.add(key);
      else selected.delete(key);
      render();
    };
  });
  function when() {
    const {arrival,departure,adults,children}=trip;
    return (arrival ? display(arrival)+(departure?' — '+display(departure):' · выберите выезд') : seasons[season()]+' · без точных дат')+'\nВзрослых: '+adults+' · Детей: '+children;
  }
  function lines(q) {
    return [
      ...(q.lodging ? [['Дом · '+duration(q.lodging.nights),q.lodging.total]] : []),
      ...q.items.map(k=>[names[k],rates.services[k].price]),
      ['Услуги',q.extras],
      ...(q.lodging ? [['Предварительно',q.total],['Аванс',q.advance],['При заезде',q.rest]] : [])
    ];
  }
  function render() {
    calendar();
    ['adults','children'].forEach((key,i)=>{
      const row=guests.children[i];
      row.children[1].disabled=trip[key]<= (i?0:1);
      row.children[2].value=trip[key];
      row.children[3].disabled=trip.adults+trip.children>=content.house.maxGuests;
    });
    const q=quote();
    el('when').textContent=when();
    el('pay').hidden=!q.lodging;
    all('.bk-options').forEach(box=>{
      const picker=box.firstElementChild;
      if(box.closest('.bk-catalog') && !trip.arrival) periodPicker(picker);
      else picker.textContent=trip.arrival && box.closest('.bk-catalog') ? when() : '';
      box.querySelectorAll('[data-bk]').forEach(input=>{
        input.checked=selected.has(input.dataset.bk);
        input.parentElement.hidden=!q.available.includes(input.dataset.bk);
      });
      box.querySelector('.bk-boat').textContent=q.available.includes('boat') ? 'Лодка на четверых. Уточните размер детского жилета. Выход зависит от погоды. '+q.navigationNote : '';
      box.lastElementChild.hidden=!selected.size;
    });
    const skipped=[...selected].filter(k=>!q.items.includes(k));
    all('.bk-total').forEach(box=>{
      box.innerHTML=lines(q).map(([key,value])=>'<div class="bk-row"><span>'+key+'</span><b>'+rubles(value)+'</b></div>').join('')+
        (!q.lodging?'<small>Для расчёта проживания выберите заезд и выезд.</small>':'')+
        (skipped.length?'<p>Вне сезона, исключены из суммы: '+skipped.map(k=>names[k]).join(', ')+'.</p>':'')+
        '<small>'+hint+' Если состав изменится, согласуем новую сумму.</small>';
    });
  }
  function show(payment) {
    if(trip.arrival && trip.arrival<today()) return el('reset').click();
    if(!trip.period && !trip.departure) {
      el('guide').textContent=trip.arrival?'Укажите день выезда.':'Выберите заезд или нажмите «Пока без точных дат».';
      el('flex').focus();
      return;
    }
    const q=quote();
    el('title').textContent=payment?'Пример предоплаты':'Черновик запроса';
    el('preview').textContent=[
      !payment && 'Здравствуйте! Подскажите, свободен ли дом на это время?',when(),
      ...lines(q).map(([key,value])=>key+' — '+rubles(value)),
      q.items.includes('boat') && q.navigationNote,
      !payment && el('plan').querySelector('input').checked && window.Oma.plan,
      ...(!payment ? ['note','name','contact'].map(k=>el(k).value.trim()) : []),
      !payment && 'Запрос не отправлен. Даты и итог подтвердят хозяева.'
    ].filter(Boolean).join('\n');
    el('payment').hidden=!payment;
    if(payment) el('card').click();
    el('modal').showModal();
    el('modal').scrollTop=0;
  }
  for(const key of ['card','sbp']) el(key).onclick=()=>{
    for(const k of ['card','sbp']) el(k).setAttribute('aria-pressed',key===k);
    el('example').innerHTML=(key==='card'?'Карта •••• 0000':'<div class="bk-qr" aria-hidden="true"></div>Макет QR-кода СБП')+' · '+rubles(quote().advance);
  };
  el('draft').onclick=()=>show(false);
  el('pay').onclick=()=>show(true);
  el('close').onclick=el('edit').onclick=()=>el('modal').close();
  function plan() {
    el('plan').hidden=!window.Oma.plan;
    el('plan').querySelector('small').textContent=window.Oma.plan;
  }
  document.addEventListener('oma:plan',plan);
  document.addEventListener('oma:season',()=>{
    if(trip.arrival)return;
    if(trip.period)trip.period=siteSeason();
    month=seasonStart(season());
    change();
  });
  plan();
  change();
})();
