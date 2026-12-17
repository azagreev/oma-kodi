(() => {
  const oma = window.Oma;
  const house = document.getElementById('house-tour');
  for (const [key, host, title] of [
    ['tour', house, 'Прогулка по дому'],
    ['map', document.getElementById('island-map'), 'Карта острова и двор']
  ]) {
    const panel = document.createElement('dialog');
    panel.open = true;
    panel.setAttribute('aria-label', title);
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.textContent = 'Увеличить ↗';
    toggle.setAttribute('aria-expanded', 'false');
    const frame = document.createElement('iframe');
    frame.title = title;
    panel.append(toggle, frame);
    host.append(panel);
    let fitTour;

    function expand(open) {
      if (open === panel.matches(':modal')) return;
      if (open) {
        host.style.height = host.offsetHeight + 'px';
        panel.open = false;
        panel.showModal();
      } else {
        panel.close();
        panel.open = true;
        host.style.height = '';
      }
      fitTour?.();
      toggle.textContent = open ? 'Свернуть ×' : 'Увеличить ↗';
      toggle.setAttribute('aria-expanded', String(open));
      toggle.focus({preventScroll:true});
    }
    toggle.onclick = () => expand(!panel.matches(':modal'));
    panel.oncancel = e => { e.preventDefault(); expand(false); };
    frame.addEventListener('oma:visit', () => {
      expand(false);
      house.scrollIntoView();
      house.querySelector('button').focus({preventScroll:true});
    });
    frame.addEventListener('oma:room', () => {
      if (!panel.matches(':modal')) host.scrollIntoView({block:'start'});
    });
    frame.addEventListener('oma:pick', e => {
      if (oma.season !== e.detail) oma.setSeason(e.detail);
    });
    const sync = () => frame.contentWindow?.applySeason?.(oma.season);
    if (key === 'map') document.addEventListener('oma:season', sync);

    const lazy = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      lazy.disconnect();
      frame.onload = () => {
        sync();
        const doc = frame.contentDocument;
        doc.addEventListener('keydown', e => {
          if (e.key === 'Escape' && !doc.querySelector(':modal') && !doc.querySelector('.paired')) {
            expand(false);
          }
        });
        function fit() {
          if (panel.matches(':modal')) return;
          frame.style.height = key === 'map' && frame.clientWidth > 860
            ? '' : Math.ceil(doc.body.getBoundingClientRect().height) + 'px';
        }
        if (key === 'tour') {
          // Measure at the full inline width. A scrollbar changes the photo's
          // aspect-based height and can keep its own gutter alive after resizing.
          fitTour = () => {
            doc.documentElement.style.overflowY = panel.matches(':modal') ? 'auto' : '';
            fit();
          };
          fitTour();
        }
        new ResizeObserver(fit).observe(doc.body);
      };
      if (oma.embeds[key]) frame.srcdoc = oma.embeds[key];
      else {
        const bundle = document.createElement('script');
        bundle.src = key + '.js';
        bundle.onload = () => { frame.srcdoc = oma.embeds[key]; };
        bundle.onerror = () => {
          const error = document.createElement('p');
          error.textContent = 'Не удалось открыть этот раздел. Проверьте файлы сайта и перезагрузите страницу.';
          panel.replaceChildren(error);
        };
        document.body.append(bundle);
      }
    }, {rootMargin:'700px 0px'});
    lazy.observe(host);
  }
})();
