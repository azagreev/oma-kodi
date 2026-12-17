"""Собрать один локальный макет, сохранив согласованную версию V2."""
from hashlib import sha256
from pathlib import Path

BASE = "745edb0d77ebb380a24d667a13b9a7f2a92cd98504de878fd2f81ef32d91e763"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def local(name):
    path = ROOT / name
    if path.resolve() != path or not path.is_relative_to(ROOT) or ".." in path.parts:
        raise ValueError(name)
    return path


def source(name):
    return local(HERE / name).read_text(encoding="utf-8").strip()


def change(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Ожидается одно вхождение " + old[:60])
    return text.replace(old, new, 1)


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def layout(html):
    html = change(html, "<title>Oma Kodi —", "<title>Oma Kodi · Макет V3 —")
    html = change(html, '</style>', '\n' + source('revision.css') + '\n</style>')
    html = change(html, '<a href="#ideas">Отдых</a><a href="#house">Дом и услуги</a>',
                  '<a href="#house">Дом и услуги</a><a href="#ideas">Отдых</a>')
    html = change(html, '<a href="#album">Гости</a>', '<a href="#album">Семейный альбом</a>')
    nav = between(html, '  <nav aria-label="Все разделы">', '</dialog>')
    dates = nav[nav.index('  <a class="btn primary"'):]
    links = nav[:-len(dates)]
    tour = '<a href="#house-tour">Прогулка по дому</a>'
    house = '<a href="#house">Дом и услуги</a>'
    links = change(links, house + tour, '')
    html = change(html, nav, dates + change(links, '<a href="#ideas">', tour + house + '\n    <a href="#ideas">'))

    block = between(html, '<section id="house"', '<section id="story"')
    html = change(html, '</section>\n' + block, '')
    visit = between(block, '    <div class="mini-heading"><h3 class="display">Прогулка по дому', '    <div class="service-area">')
    block = change(block, visit, '')
    next_links = """    <nav class="tour-next" aria-label="После прогулки по дому">
      <a class="btn primary" href="#request">Выбрать даты</a>
      <a class="line-link" href="#ideas">Придумать поездку <span aria-hidden="true">↓</span></a>
    </nav>
"""
    bay = '    <details class="fold landscape" id="bay">'
    block = change(block, bay, visit + next_links + bay)
    nearby = '  <figure class="wrap nearby">'
    html = change(html, nearby, '</section>\n' + block + nearby)
    html = change(html, '02 &nbsp; / &nbsp; Остров ', 'Остров ')
    html = change(html, '03 &nbsp; / &nbsp; Дом и услуги', '02 &nbsp; / &nbsp; Дом и услуги')
    html = change(html, 'eyebrow">Идеи отдыха</p>', 'eyebrow">03 &nbsp; / &nbsp; Идеи отдыха</p>')

    legend = between(html, '<div id="bk-grid">', '\n</div>')
    html = change(html, legend, """<small class="calendar-key">Цена за ночь в рублях. Прочерк — занято. В зачёркнутые дни заезд закрыт. Утром первого занятого дня можно выехать.</small>
<div id="bk-grid"></div>""")
    html = change(html, 'Листать к идеям отдыха', 'Листать к рассказу об острове')
    html = change(html, 'id="bk-draft">Составить запрос', 'id="bk-draft">Составить черновик')
    html = change(html, 'id="bk-pay" hidden>Пример оплаты аванса', 'id="bk-pay" hidden>Как оплатить поездку')
    return change(html, between(html, '<div id="bk-payment">', '<button class="bk-primary" id="bk-edit">'),
                  source("payment.html") + "\n")


def behavior(js):
    js = change(js, "$('#valaam').open=s==='summer';", "$('#valaam').open=location.hash==='#valaam';")
    js = change(js, "Пока все спят, можно поставить чайник и открыть банку варенья из ранеток. А можно поспать ещё.','apples','Ветка ранеток в саду'",
                "За окном шуршит дождь. Можно поставить чайник и дочитать вчерашнюю главу. А можно поспать ещё.',16,'Книги у окна'")
    js = change(js, "photo.src=content.photos[pic[idx]] ?? $('#camera-modal video').poster;",
                "photo.src=idx===3 ? $('#camera-modal video').poster : content.photos[pic[idx]];")
    js = change(js, "photo.alt=pic[idx+1];", "photo.alt=idx===3 ? 'Птица на заснеженной сосне' : pic[idx+1];")
    # The phone cover already uses the veranda image. Show the lilac at breakfast.
    js = change(js, "  function paint(){\n    const s=page.season, pic=pictures[s];", '''  const narrowCover = matchMedia('(max-width:620px)');
  function summerBreakfast(){
    if (page.season !== 'summer') return;
    const image = $('#morning-photo');
    image.src = content.photos[narrowCover.matches ? 32 : 3];
    image.alt = narrowCover.matches ? 'Цветущая сирень в саду' : 'Вид на бухту с веранды';
  }
  narrowCover.addEventListener('change',summerBreakfast);
  function paint(){\n    const s=page.season, pic=pictures[s];''')
    js = change(js, '      const photo=$(selector);',
                "      if(idx===1 && s==='summer'){summerBreakfast();continue;}\n      const photo=$(selector);")
    js = change(js, "b.setAttribute('aria-label',display(date)+', '+detail);",
                '''const first = +date===+arrival;
      b.setAttribute('aria-pressed',String(first || +date===+departure));
      b.setAttribute('aria-label',display(date)+', '+(first?'заезд, ':'')+detail);
      if(first) b.querySelector('span').textContent='заезд';''')
    js = change(js, "payment?'Пример предоплаты'", "payment?'Как оплатить поездку'")
    js = change(js, "if(payment) el('card').click();", "if(payment) previewPayment(q);")
    methods = between(js, "  for(const key of ['card','sbp']) el(key).onclick=", "  el('draft').onclick")
    return change(js, methods, "  " + source("payment.js") + "\n")


def main():
    data = local("design/exports/Oma-Kodi-v2.html").read_bytes()
    if sha256(data).hexdigest() != BASE:
        raise ValueError("Изменилась исходная V2. Перед переносом проверьте разметку и сценарии.")
    marker = "<script>const content="
    html, js = data.decode("utf-8").replace("\r\n", "\n").split(marker)
    output = local("design/exports/Oma-Kodi-v3-preview.html")
    output.write_bytes((layout(html) + marker + behavior(js)).encode("utf-8"))
    print(output.name, output.stat().st_size)


if __name__ == "__main__":
    main()
