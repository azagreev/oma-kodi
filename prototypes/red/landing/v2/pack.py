"""Assemble the offline preview and the static directory. Run with python -B."""
from base64 import b64encode
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import json
import mimetypes
import re
import sys
from tempfile import mkdtemp
from urllib.parse import unquote, urlsplit
import zipfile
from embeds import embedded_sources

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LEGACY = HERE.parent / 'legacy-v3'
OUT = ROOT / 'design/exports'
WORK = ROOT / 'build/landing-v2'
SITE = Path('Oma-Kodi-v2')
HTML = SITE.with_suffix('.html')
ZIP = SITE.with_suffix('.zip')
REQUIRED = {'index.html', 'site.css', 'site.js', 'house.json', 'ideas.json', 'map.js', 'tour.js'}

sys.path.insert(0, str(ROOT / 'scripts'))
from output_paths import checked_file
sys.path.pop(0)


def local(path):
    path = ROOT / path
    real = path.resolve()
    if not real.is_relative_to(ROOT) or real != path.absolute():
        raise ValueError(f'Outside workspace or symlink: {path}')
    return real


def source(path):
    return local(path).read_text(encoding='utf-8')


def js(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')


def meta(h):
    return {'@context':'https://schema.org','@type':'House','name':h['name'],
            'numberOfBedrooms':h['bedrooms'],'petsAllowed':h['petsAllowed'],
            'occupancy':{'@type':'QuantitativeValue','maxValue':h['maxGuests'],'unitCode':'C62'},
            'address':{'@type':'PostalAddress','addressCountry':'RU','addressRegion':h['region'],
                       'addressLocality':h['locality'],'streetAddress':h['street']}}


def web_photo(path):
    key = sha256(path.read_bytes()).hexdigest()
    photo = local('build/landing-v2/web/' + key + '.webp')
    if not photo.is_file():
        raise FileNotFoundError('Run node prototypes/red/landing/v2/encode.cjs for ' + path.name)
    return photo.read_bytes()


def build(inline,h,ideas,embeds,write):
    assets={}
    def asset(name):
        if name in assets:
            return assets[name]
        path=local(name)
        if path.name.startswith('author-') or (path.parent==ROOT/'assets/photos' and path.suffix=='.png'):
            data=web_photo(path)
            path=path.with_suffix('.webp')
        else:
            data=path.read_bytes()
        if inline:
            mime=mimetypes.guess_type(path.name)[0] or {'.webp':'image/webp','.ttf':'font/ttf'}[path.suffix]
            url='data:'+mime+';base64,'+b64encode(data).decode('ascii')
        else:
            url='files/'+sha256(data).hexdigest()[:10]+'-'+path.name
            write(SITE/url,data)
        assets[name]=url
        return url

    old=source(LEGACY/'index.html')
    symbols=old[old.index('<svg xmlns='):old.index('</defs></svg>')+len('</defs></svg>')]
    symbols=symbols.replace('</defs>','<symbol id="wifi" viewBox="0 0 24 24"><path d="M1 8Q12-2 23 8M5 12q7-7 14 0M8 16q4-4 8 0M11 20q1-1 2 0"/></symbol></defs>')
    credits=old.split('<dialog class="sources"')[1].split('<ul>')[1].split('</ul>')[0]
    credits=''.join(row for row in credits.splitlines() if '<li>Весна' in row)
    page=source(HERE/'index.html')
    for slot in ('META', 'STYLE', 'SYMBOLS', 'THEMES', 'COMPARE', 'EXTRAS',
                 'BOOKING', 'CREDITS', 'LICENSES', 'SCRIPTS'):
        if page.count('<!--' + slot + '-->') != 1:
            raise ValueError(f'Missing or duplicate V2 template slot: {slot}')
    themes=''.join('<button data-theme="'+key+'" aria-pressed="'+str(key=='family').lower()+'">'+escape(v['label'])+'</button>' for key,v in ideas['themes'].items())
    compare=source('design/island/compare.html')
    for s in ['summer','winter']:
        compare=compare.replace('@@'+s.upper()+'@@',asset('design/island/images/'+s+'.jpg'))
    for tag,body in [('SYMBOLS',symbols),('CREDITS','<ul>'+credits+'</ul>'),('THEMES',themes),
                     ('COMPARE',compare),('BOOKING',source(HERE/'booking.html')),('EXTRAS',source(HERE/'extras.html')),
                     ('LICENSES',escape('\n'.join(source(f) for f in sorted(local(LEGACY/'fonts').glob('OFL*.txt')))))]:
        page=page.replace('<!--'+tag+'-->',body)
    page=re.sub(r'{{i:(\w+)}}',lambda m:'<svg class="icon" aria-hidden="true"><use href="#'+m[1]+'"/></svg>',page)
    page=re.sub(r'{{img:([^}]+)}}',lambda m:asset(m[1]),page)
    ex=ideas['themes']['family']
    values=dict(h,exampleTitle=ex['summer'][0],exampleBody=ex['summer'][1],exampleMeal=ex['meal'],
                exampleLink=ex['link'][0],exampleUrl=ex['link'][1],carText=ideas['arrival']['car'][1],
                routeUrl='#')
    page=re.sub(r'{{(\w+)}}',lambda m:escape(str(values[m[1]])),page)
    page=page.replace('<!--META-->','<script type="application/ld+json">'+js(meta(h))+'</script>\n'
        '<script id="oma-facts" type="application/json">'+js(h)+'</script>')
    css=''.join('@font-face{font-family:'+name+';font-weight:'+weight+';font-display:swap;src:url("'+asset(LEGACY/'fonts'/(file+'.ttf'))+'") format("truetype")}\n'
        for name,file,weight in [('Manrope','Manrope','200 800'),('Cormorant','CormorantGaramond','300 700')])
    css+='\n'.join(source(p) for p in ['design/island/compare.css',HERE/'embeds.css',HERE/'booking.css',HERE/'styles.css'])
    content={'house':h,'ideas':ideas,'photos':{i:asset(f'assets/photos/sutochno/{i}.jpg') for i in [0,1,3,13,16,32]},
             'embeds':embeds if inline else {}}
    content['photos']['apples']=asset('assets/photos/ranetki.png')
    code='const content='+js(content)+';\n'
    code+='\n'.join(source(p) for p in ['design/island/compare.js',HERE/'rates.js',HERE/'app.js',HERE/'booking.js',HERE/'embeds.js'])
    if inline:
        page=page.replace('<!--STYLE-->','<style>'+css+'</style>').replace('<!--SCRIPTS-->','<script>'+code+'</script>')
        target=HTML
    else:
        write(SITE/'site.css',css)
        write(SITE/'site.js',code)
        for key,value in embeds.items():
            write(SITE/(key+'.js'),'window.Oma.embeds.'+key+'='+js(value)+';')
        write(SITE/'house.json',json.dumps(h,ensure_ascii=False,indent=2))
        write(SITE/'ideas.json',json.dumps(ideas,ensure_ascii=False,indent=2))
        page=page.replace('<!--STYLE-->','<link rel="stylesheet" href="site.css"><link rel="alternate" type="application/json" href="house.json">')
        page=page.replace('<!--SCRIPTS-->','<script src="site.js"></script>')
        target=SITE/'index.html'
    write(target,page)
    print(target.name,len(page.encode('utf-8')))


def render(write):
    house=json.loads(source(HERE/'house.json'))
    ideas=json.loads(source(HERE/'ideas.json'))
    frames=embedded_sources()
    tour=frames['tour']
    start=tour.index('const images = ')+len('const images = ')
    images,size=json.JSONDecoder().raw_decode(tour[start:])
    if 'owner0' not in images:
        raise ValueError('Missing exterior in the original tour')
    house_photo=web_photo(local('assets/photos/author-house.jpg'))
    images['owner0']='data:image/webp;base64,'+b64encode(house_photo).decode('ascii')
    frames['tour']=tour[:start]+js(images)+tour[start+size:]
    build(True,house,ideas,frames,write)
    build(False,house,ideas,frames,write)


def site_files(base):
    """Check both directory levels before descent, including Windows junctions."""
    site = base / SITE
    checked_file(site / 'files' / '.probe')
    files = {}
    if not site.exists():
        return files
    for path in site.iterdir():
        if path.name == 'files':
            for asset in path.iterdir():
                data = checked_file(asset).read_bytes()
                digest = sha256(data).hexdigest()
                if not asset.name.startswith(digest[:10] + '-'):
                    raise ValueError(f'Unexpected or changed asset: {asset}')
                files[asset.relative_to(site).as_posix()] = digest
        elif path.name in REQUIRED:
            files[path.name] = sha256(checked_file(path).read_bytes()).hexdigest()
        else:
            raise ValueError(f'Unexpected file in export directory: {path}')
    return files


class Dependencies(HTMLParser):
    """Check static references against this output, never against a previous export."""

    def __init__(self, name, files):
        super().__init__()
        self.name = name
        self.files = files
        self.in_style = False

    def check(self, ref):
        ref = ref.strip()
        url = urlsplit(ref)
        if ref.startswith(('#', '//')) or url.scheme in ('data', 'https', 'http', 'mailto', 'tel'):
            return
        path = unquote(url.path).removeprefix('./')
        if url.scheme or path not in self.files:
            raise ValueError(f'Missing local resource in {self.name}: {ref[:160]}')

    def css(self, text):
        text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
        for match in re.finditer(r'''url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*?))\s*\)|@import\s+["']([^"']+)["']''',
                                 text, re.I):
            self.check(next(group for group in match.groups() if group is not None))

    def handle_starttag(self, tag, attrs):
        if tag == 'style':
            self.in_style = True
        for key, value in attrs:
            value = value or ''
            if key in ('src', 'poster', 'href', 'xlink:href') or (tag == 'object' and key == 'data'):
                self.check(value)
            elif key in ('srcset', 'imagesrcset'):
                # A data URL can itself contain a comma before the descriptor.
                for match in re.finditer(r'(?:^|,)\s*(data:[^,\s]*,[^,\s]+|[^,\s]+)', value, re.I):
                    self.check(match[1])
            elif key == 'style':
                self.css(value)

    def handle_endtag(self, tag):
        if tag == 'style':
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.css(data)


def validate_dependencies(candidate, staged):
    for name, files in ((HTML, ()), (SITE / 'index.html', staged), (SITE / 'site.css', staged)):
        data = checked_file(candidate / name).read_bytes()
        # Avoid feeding tens of megabytes of encoded videos to the HTML tokenizer.
        text = re.sub(rb'data:[\w.+/-]+;base64,[A-Za-z0-9+/=]+', b'data:,x', data).decode('utf-8')
        if '{{' in text or re.search(r'@@[\w-]+@@|<!--\s*[A-Z][A-Z0-9_-]*\s*-->', text):
            raise ValueError(f'Unresolved template slot in {name}')
        parser = Dependencies(name, files)
        if name.suffix == '.css':
            parser.css(text)
        else:
            parser.feed(text)
            parser.close()


def assemble(candidate):
    expected = {}

    def write(name, data):
        if name != HTML and not name.is_relative_to(SITE):
            raise ValueError(f'Invalid export name: {name}')
        path = checked_file(candidate / name)
        data = data if isinstance(data, bytes) else data.encode('utf-8')
        digest = sha256(data).hexdigest()
        if expected.get(name) == digest:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(data)
        expected[name] = digest

    render(write)
    staged = {name.relative_to(SITE).as_posix(): digest
              for name, digest in expected.items() if name != HTML}
    if not REQUIRED.issubset(staged) or HTML not in expected:
        raise ValueError('Incomplete V2 render')
    validate_dependencies(candidate, staged)
    archive = checked_file(candidate / ZIP)
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as z:
        for name in sorted(staged):
            z.write(checked_file(candidate / SITE / name), name)
    if (site_files(candidate) != staged or
            sha256(checked_file(candidate / HTML).read_bytes()).hexdigest() != expected[HTML]):
        raise ValueError('V2 files differ from render')
    with zipfile.ZipFile(archive) as z:
        if sorted(z.namelist()) != sorted(staged):
            raise ValueError('Unexpected ZIP contents')
        for name, digest in staged.items():
            if sha256(z.read(name)).hexdigest() != digest:
                raise ValueError(f'ZIP content mismatch: {name}')
    return staged


def move(source, target):
    for path in (source, target):
        checked_file(path / 'index.html' if path.name == SITE.name else path)
    if target.exists():
        raise FileExistsError(target)
    source.rename(target)


def publish(candidate, previous, staged):
    checked_file(previous / HTML)
    checked_file(OUT / HTML)
    old_zip = checked_file(OUT / ZIP)
    old = site_files(OUT)
    # Only retire a hashed asset when the previous archive proves its origin.
    retired = old.keys() - staged.keys()
    if retired:
        with zipfile.ZipFile(old_zip) as z:
            for name in retired:
                if name not in z.namelist() or sha256(z.read(name)).hexdigest() != old[name]:
                    raise ValueError(f'Unexpected file in previous export: {name}')
    OUT.mkdir(parents=True, exist_ok=True)
    previous.mkdir()
    moved = []
    try:
        for name in (SITE, ZIP, HTML):
            if (OUT / name).exists():
                move(OUT / name, previous / name)
                moved.append((previous / name, OUT / name))
            move(candidate / name, OUT / name)
            moved.append((OUT / name, candidate / name))
    except BaseException as error:
        failures = []
        for source, target in reversed(moved):
            try:
                move(source, target)
            except Exception as failure:
                failures.append(str(failure))
        if failures:
            raise RuntimeError(f'Incomplete rollback, inspect {previous.parent}: {failures}') from error
        raise


def main():
    checked_file(WORK / '.probe')
    WORK.mkdir(parents=True, exist_ok=True)
    run = Path(mkdtemp(prefix='pack-', dir=WORK))
    print('V2 work directory:', run.relative_to(ROOT))
    candidate = run / 'candidate'
    previous = run / 'previous'
    staged = assemble(candidate)
    lock = WORK / '.pack-lock'
    checked_file(lock / '.probe')
    lock.mkdir()
    try:
        publish(candidate, previous, staged)
    finally:
        checked_file(lock / '.probe')
        lock.rmdir()


if __name__=='__main__':
    main()
