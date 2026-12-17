function previewPayment(q) {
    const box = el('example');
    // Use the same quote as the draft. No contact details in the payment preview.
    const summary = el('preview');
    const detail = document.createElement('details');
    const summaryLabel = document.createElement('summary');
    summaryLabel.textContent = 'Подробный расчёт';
    const receipt = document.createElement('div');
    receipt.textContent = summary.textContent;
    detail.append(summaryLabel, receipt);
    const stay = document.createElement('span');
    stay.textContent = when().split('\n')[0];
    const total = document.createElement('strong');
    total.textContent = 'Всего за поездку · ' + rubles(q.total);
    const breakdown = document.createElement('span');
    breakdown.textContent = 'Аванс ' + rubles(q.advance) + ' · При заезде ' + rubles(q.rest);
    summary.replaceChildren(stay, total, breakdown, detail);
    const amount = q.lodging.total - q.advance;
    const advance = rubles(q.advance);
    const balance = q.rest ? 'При заезде останется ' + rubles(q.rest) + '.' : 'При заезде доплачивать не нужно.';
    const fallback = 'При заезде можно оплатить ' + rubles(q.rest) + ' через СБП или картой.';
    const services = q.extras ? 'Ещё ' + rubles(q.extras) + ' за услуги отдельно через СБП или картой.' : '';
    el('loan').disabled = amount <= 0;
    el('covered').hidden = amount > 0;

    // Local simulation only. Opening another quote starts from the default method.
    function scene(title, copy, choices = [], moveFocus = false) {
      const heading = document.createElement('h4');
      heading.textContent = title;
      heading.tabIndex = -1;
      box.replaceChildren(heading);
      for (const text of copy.filter(Boolean)) {
        const p = document.createElement('p');
        p.textContent = text;
        box.append(p);
      }
      for (const [name, action] of choices) {
        const button = document.createElement('button');
        button.textContent = name;
        button.onclick = action;
        box.append(button);
      }
      if (moveFocus) heading.focus();
    }
    function atDoor() {
      scene('При заезде · ' + rubles(amount), [
        'Гость приехал. Сверяем сумму и срок лимита. Гость проверяет договор, график и полную сумму выплат. Платёж требует его согласия.',
        services
      ], [
        ['Пример подтверждения гостем', () => scene('После согласия гостя', [
          'Ждём подтверждения оплаты от банка. До ответа повторять платёж нельзя.',
        ], [['Пример ответа банка', () => scene('Пример расчёта с хозяевами', [
          'Банк подтвердил оплату за дом в размере ' + rubles(amount) + '. Аванс ' + advance + ' уже учтён.',
          services || 'Остаток к оплате хозяевам — 0 ₽.', 'График платежей банку гость проверяет отдельно.'
        ], [], true)]], true)],
        ['Лимит истёк', () => scene('Срок решения истёк', ['Рассрочка не оформлена.', fallback], [], true)]
      ], true);
    }
    function limit() {
      scene('До поездки · запрос лимита', [
        'В этом примере аванс ' + advance + ' вносится отдельно через СБП или картой. Запрашиваем лимит на остаток за дом — ' + rubles(amount) + '.',
        'Варианты для проверки — Т‑Банк, ВТБ и Альфа‑Банк. Условия ещё обсуждаются.',
        'Оплату в рассрочку гость подтвердит при заезде.', services
      ], [
        ['Пример одобрения', () => scene('Лимит одобрен · ' + rubles(amount), [
          'Оплаты в рассрочку ещё не было. Одобрение само по себе не закрепляет даты. В примере гость вносит отдельный аванс. Хозяева подтверждают бронь после получения аванса. Перед дорогой проверьте срок решения.'
        ], [['Показать заезд', atDoor]], true)],
        ['Пример отказа', () => scene('Лимит не одобрен', ['Рассрочка не оформлена. Уточните у хозяев статус брони.', fallback], [], true)]
      ]);
    }
    const methods = {
      sbp: () => scene('Аванс через СБП · ' + advance, [
        'На телефоне выберите приложение банка. На компьютере появится QR-код для этой брони и суммы. Проверьте получателя и сумму в приложении банка.',
        balance
      ], [['Пример на телефоне', () => scene('СБП на телефоне', [
        'Выберите свой банк и проверьте сумму ' + advance + ' и получателя. После подтверждения вернитесь к брони. Дождитесь ответа банка.',
        'В этом примере приложение банка не открывается.'
      ], [], true)], ['Показать пример QR-кода', () => {
        scene('Образец без оплаты', ['Здесь будет QR-код на ' + advance + '. Этот образец не сканируется.', balance], [], true);
        const tile = document.createElement('div');
        tile.className = 'bk-qr';
        tile.setAttribute('aria-hidden','true');
        box.append(tile);
      }]]),
      card: () => scene('Аванс картой · ' + advance, [
        'После согласования дат реквизиты карты вводятся на странице банка. Подтверждение платежа придёт от банка.', balance
      ]),
      loan: limit
    };
    for (const key of Object.keys(methods)) {
      el(key).onclick = () => {
        for (const k of Object.keys(methods)) el(k).setAttribute('aria-pressed', String(k === key));
        methods[key]();
      };
    }
    el('sbp').click();
  }
