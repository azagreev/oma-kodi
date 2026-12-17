"""Split the approved island export into two standalone srcdoc documents."""
import json
from pathlib import Path


def embedded_sources():
    root = Path(__file__).resolve().parents[4]
    source = (root / "design/exports/Oma-Kodi-Island.html").resolve(strict=True)
    source.relative_to(root)
    prefix, data = source.read_text(encoding="utf-8").split("const PHOTO_TOUR=")
    tour, end = json.JSONDecoder().raw_decode(data)
    island = prefix + data[end:]

    def cut(page, start, stop, replacement=""):
        left = page.index(start)
        right = page.index(stop, left) + len(stop)
        return page[:left] + replacement + page[right:]

    tour = cut(tour, "<header>", "</header>")
    tour = cut(tour, "<footer>", "</footer>")
    tour = tour.replace("</style>", """
:root{--pine:#203d34;--paper:#faf8f1;overflow-y:hidden}
body{width:min(96%,1480px);display:flow-root;padding-bottom:16px}
.rooms a,.angles button,.angles img,#full{border-radius:6px;min-height:44px}
#full span{width:44px;height:44px;line-height:44px}
#next,#prev,#zoom button{font:700 15px/1.3 Text,sans-serif;min-height:52px;padding:0 24px;
  border:1px solid var(--pine);border-radius:6px;box-sizing:border-box}
#prev{white-space:nowrap}#next,#zoom button{background:var(--pine);color:var(--paper)}
#next:hover,#zoom button:hover,#prev:hover{color:var(--paper);background:#315748}
@media(max-width:1050px){#prev,#next{padding:0 10px;gap:6px}}
@media(max-width:620px){main{grid-template-columns:minmax(0,1fr)}}
</style>""").replace("window.scrollTo(0,0);", """
  window.scrollTo(0,0);
  frameElement.dispatchEvent(new Event('oma:room'));""")

    island = cut(island, "<header>", "</header>")
    island = cut(island, '<dialog id="tour"', '</dialog>')
    island = cut(island, "  $('.about').onclick", "  function weather(){", """
  $('.tour-launch').onclick=()=>frameElement.dispatchEvent(new Event('oma:visit'));
  function weather(){""")
    island = island.replace("||tour.open", "").replace(
        "</aside>", """<button class="tour-launch"><i data-icon="house"></i>Войти в дом ↗</button></aside>""")
    island = island.replace("</head>", """
<style>
:root{--pine:#203d34;--ink:#203d34;--paper:#faf8f1;background:var(--paper)}
.views,.views button,.seasons button,.special{border-radius:6px;min-height:44px;font-weight:700}
.special{background:#fffdf8;border:1px solid #8b9488}
.zoom{background:none;box-shadow:none;display:grid;gap:4px}
.zoom button,.zoom button:first-child,.round{width:44px;height:44px;border-radius:50%;background:var(--paper)}
.zoom button+button{border-top:0}
.credits{font:500 12px/1.3 Manrope,sans-serif;max-width:100%}
@media(max-width:610px){
  .world:not(.paired){min-height:396px}
  .tools,.zoom{display:flex;gap:6px}
  .tools{bottom:48px;right:50%;transform:translateX(50%)}
  .hint{bottom:5px;left:50%;transform:translateX(-50%)}
}
aside .tour-launch,#slow{margin:0;flex:none;min-height:52px;font:700 15px/1.3 Manrope,sans-serif;
  border-radius:6px;padding:0 24px;border:1px solid var(--ink)}
aside .tour-launch{background:transparent;color:var(--ink)}
#slow{background:var(--ink);color:var(--paper)}
#slow:hover,aside .tour-launch:hover{background:#315748;color:var(--paper)}
@media(max-width:610px){aside .tour-launch{order:4}.views button{padding:0 8px}}
@media(min-width:861px){aside{gap:12px;padding-block:14px}.place{display:none}}
@media(max-width:860px){
  main{min-height:0}.world,.world.paired{height:clamp(320px,90vw,450px)}
  .place{display:none}aside{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
  .choice{grid-row:span 3}
}
@media(pointer:coarse){
  #map canvas,#yard canvas{touch-action:pan-y!important}
}
</style></head>""")
    island = island.replace('  function resize(){', '''  let frameWidth=0;
  function resize(){''').replace('else if(walk){walk.map.resize();walk.refresh();}', '''else if(walk){
      if(world.clientWidth!==frameWidth && !spot && !paired){
        frameWidth=world.clientWidth;
        walk.frame(view);
      }else walk.map.resize();
      walk.refresh();
    }''')
    island = island.replace("walk.map.on('move',requestDraw);",
                            "walk.map.scrollZoom.disable();walk.map.on('move',requestDraw);")
    island = island.replace("    season=s;scene=false;", """
    season=s;scene=false;
    frameElement.dispatchEvent(new CustomEvent('oma:pick',{detail:season}));""")
    island = island.replace("season=special.value;", """season=special.value;
      frameElement.dispatchEvent(new CustomEvent('oma:pick',{detail:season}));""")
    island = island.replace("  special.onchange=", """
  window.applySeason=value=>{
    if(value!==season&&!staticOnly) Array.from(all('[data-season]')).find(b=>b.dataset.season===value)?.click();
  };
  special.onchange=""")
    if "PHOTO_TOUR" in island or island.count("oma:pick") != 2 or "window.applySeason" not in island:
        raise ValueError("Unexpected island controls")
    return {"map": island, "tour": tour}
