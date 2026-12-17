"""Offline exports for in-project review. Standard Python, no downloads."""
import base64
import html
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def safe(file):
    p = ROOT / file
    if '..' in p.parts or not p.is_relative_to(ROOT) or p.resolve() != p or p.is_symlink():
        raise ValueError(f'Unexpected location: {file}')
    return p


def source(name):
    return safe('prototypes/red/landing/legacy-v3/' + name)


def read(name):
    return source(name).read_text(encoding='utf-8')


def data_url(name):
    types = {'.jpg': 'image/jpeg', '.svg': 'image/svg+xml',
             '.ttf': 'font/ttf', '.webp': 'image/webp'}
    path = source(name)
    return 'data:' + types[path.suffix] + ';base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def build():
    base = source('index.html').parent
    output = safe('design/exports')
    doc = read('index.html')
    pictures = {}
    scripts = re.findall(r'<script defer src="([\w.-]+)"></script>', doc)
    styles = re.findall(r'<link rel="stylesheet" href="([\w.-]+)">', doc)
    if scripts != ['rates.js', 'app.js', 'booking.js', 'trip.js'] or len(styles) != 3:
        raise ValueError('Unexpected entry point')
    doc = re.sub(r'  <script defer src="[\w.-]+"></script>\n', '', doc)
    # A local standalone file has no public preview URL.
    doc = re.sub(r'  <meta property="og:image" [^>]+>\n', '', doc)
    doc = doc.replace('href="mark.svg"', 'href="' + data_url('mark.svg') + '"')
    for name in styles:
        css = re.sub(r'url\((fonts/[\w.-]+)\)', lambda m: 'url(' + data_url(m[1]) + ')', read(name))
        doc = doc.replace(f'<link rel="stylesheet" href="{name}">', f'<style>\n{css}\n</style>')

    # Embed each image once. Gallery frames reuse the same data URLs.
    files = ['index.html', 'mark.svg', *styles, *scripts]
    for folder in ('images', 'images/nature', 'fonts'):
        for child in sorted(source(folder).iterdir()):
            p = safe(child)
            if not p.is_file() or p.suffix not in {'.jpg', '.webp', '.ttf', '.txt', '.svg'}:
                continue
            name = p.relative_to(base).as_posix()
            files.append(name)
            if folder == 'fonts':
                continue
            if 'src="' + name + '"' in doc:
                doc = doc.replace('src="' + name + '"', f'data-file="{name}" src="{data_url(name)}"')
            else:
                pictures[name] = data_url(name)
    licenses = '\n\n'.join(read(n) for n in files if n.endswith('.txt'))
    code = '\n'.join(read(n) for n in scripts)
    embedded = (
        '<template id="font-licenses">' + html.escape(licenses) + '</template>\n'
        '<script>\nwindow.OmaPictures = ' + json.dumps(pictures) + ';\n'
        'document.querySelectorAll("img[data-file]").forEach(node => {window.OmaPictures[node.dataset.file] = node.src;});\n'
        + code + '\n</script>\n'
    )
    doc = doc.replace('</body>', embedded + '</body>')
    single = safe(output / 'Oma-Kodi.html')
    single.write_text(doc, encoding='utf-8', newline='\n')
    bundle = safe(output / 'Oma-Kodi-prototype.zip')
    with ZipFile(bundle, 'w', compression=ZIP_DEFLATED, compresslevel=8) as archive:
        for name in files:
            archive.write(source(name), 'Oma-Kodi/' + name)
    with ZipFile(bundle) as archive:
        if archive.testzip() or any(archive.read('Oma-Kodi/' + n) != source(n).read_bytes() for n in files):
            raise ValueError('Archive mismatch')
    print('HTML', single.stat().st_size, 'bytes, ZIP', len(files), 'verified files')


if __name__ == '__main__':
    build()
