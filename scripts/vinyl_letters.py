"""Замкнутые SVG-контуры из локального Manrope 800 для плоттерной резки."""

from functools import cache
from pathlib import Path
from struct import unpack_from


ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "assets/fonts/static/Manrope800.ttf"
SAMPLES = (
    "ЗДЕСЬ ЧИРИКАЮТ ПТИЧКИ", "Здесь чирикают птички",
    "OMA KODI", "Oma Kodi", "Здесь чирикают", "птички",
)


def _u16(data, pos):
    return unpack_from(">H", data, pos)[0]


@cache
def _tables():
    data = FONT.read_bytes()
    tables = {}
    for i in range(_u16(data, 4)):
        tag, _, start, size = unpack_from(">4sIII", data, 12 + 16*i)
        tables[tag.decode("ascii")] = data[start:start + size]
    if _u16(tables["head"], 50) != 0:
        raise ValueError("Ожидается Manrope 800 с короткой таблицей loca")
    return tables


@cache
def _glyph_id(char):
    cmap = _tables()["cmap"]
    for i in range(_u16(cmap, 2)):
        platform, encoding, base = unpack_from(">HHI", cmap, 4 + i*8)
        if (platform, encoding) != (3, 1) or _u16(cmap, base) != 4:
            continue
        stride = _u16(cmap, base + 6)
        for end_pos in range(base + 14, base + 14 + stride, 2):
            start = _u16(cmap, end_pos + stride + 2)
            if start <= ord(char) <= _u16(cmap, end_pos):
                delta = _u16(cmap, end_pos + 2*stride + 2)
                offset_pos = end_pos + 3*stride + 2
                offset = _u16(cmap, offset_pos)
                code = ord(char) if not offset else _u16(
                    cmap, offset_pos + offset + 2*(ord(char)-start))
                if code and (code + delta) % 65536:
                    return (code + delta) % 65536
    raise ValueError(f"Нет глифа для {char!r}")


@cache
def _contours(gid):
    tables = _tables()
    start, end = unpack_from(">HH", tables["loca"], 2*gid)
    if start == end:
        return ()
    data = tables["glyf"][2*start:2*end]
    count = unpack_from(">h", data)[0]
    if count < 0:
        # Кириллические дубликаты латиницы в этом файле ссылаются
        # на единственный компонент без масштабирования и смещения.
        flags, base, dx, dy = unpack_from(">HHbb", data, 10)
        if flags != 0x406 or dx or dy:
            raise ValueError(f"Глиф {gid} содержит неподдерживаемую трансформацию")
        return _contours(base)
    ends = unpack_from(f">{count}H", data, 10)
    pos = 10 + 2*count
    pos += 2 + _u16(data, pos)
    flags = []
    while len(flags) <= ends[-1]:
        flag = data[pos]
        pos += 1
        flags.append(flag)
        if flag & 8:
            flags.extend([flag]*data[pos])
            pos += 1
    coords = []
    for short, same in ((2, 16), (4, 32)):
        axis = []
        value = 0
        for flag in flags:
            if flag & short:
                value += data[pos] if flag & same else -data[pos]
                pos += 1
            elif not flag & same:
                value += unpack_from(">h", data, pos)[0]
                pos += 2
            axis.append(value)
        coords.append(axis)
    points = list(zip(*coords, (bool(f & 1) for f in flags)))
    contours = []
    first = 0
    for last in ends:
        contours.append(points[first:last+1])
        first = last + 1
    return contours


def _segments(contour):
    points = []
    for i, (x, y, on) in enumerate(contour):
        px, py, prev_on = contour[i-1]
        if not on and not prev_on:
            points.append((complex((px+x)/2, (py+y)/2), True))
        points.append((complex(x, y), on))
    first = next(i for i, (_, on) in enumerate(points) if on)
    points = points[first:] + points[:first]
    start = points[0][0]
    edge = [start]
    result = []
    for pt, on in points[1:] + points[:1]:
        edge.append(pt)
        if on:
            if edge[0] != pt:
                result.append(tuple(edge))
            edge = [pt]
    return result


def _split(edge, t):
    points = [a + (b-a)*t for a, b in zip(edge, edge[1:])]
    if len(edge) == 2:
        return (edge[0], points[0]), (points[0], edge[-1])
    mid = points[0] + (points[1]-points[0])*t
    return (edge[0], points[0], mid), (mid, points[1], edge[-1])


def _cross(a, b):
    return (a.conjugate()*b).imag


def _join(a, b):
    """Отрезать хвост a и начало b в точке пересечения по методу Ньютона."""
    t = u = 0.5
    for _ in range(20):
        left, _ = _split(a, t)
        _, right = _split(b, u)
        delta = right[0] - left[-1]
        if abs(delta) < 1e-8 and 0 < t < 1 and 0 < u < 1:
            return left, right
        da = (len(a)-1)*(left[-1]-left[-2])/t
        db = (len(b)-1)*(right[1]-right[0])/(1-u)
        t += _cross(delta, db)/_cross(da, db)
        u += _cross(delta, da)/_cross(da, db)
    raise ValueError("Не найдено пересечение штрихов Manrope 800")


@cache
def _outline(char):
    """Свести пересекающиеся штрихи именно этой версии Manrope в единый контур."""
    paths = [_segments(c) for c in _contours(_glyph_id(char))]
    if char in "AА":
        a, bar = paths
        left, right = _join(a[4], a[6])
        bottom_r, bottom_l = _join(a[4], bar[3])[0], _join(bar[3], a[6])[1]
        top_r, top_l = _join(bar[1], left)[1], _join(right, bar[1])[0]
        paths = [a[:4] + [bottom_r, (bottom_r[-1], bottom_l[0]), bottom_l, a[7]],
                 [top_r, top_l, (top_l[-1], top_r[0])]]
    elif char in "aа":
        a, hole = paths
        paths = [a[:8] + list(_join(a[8], a[10])) + a[11:23]
                 + list(_join(a[23], a[25])) + a[26:],
                 hole[:4] + list(_join(hole[4], hole[6])) + hole[7:]]
    elif char == "Ч":
        a, = paths
        paths = [list(_join(a[0], a[2])) + a[3:15]
                 + list(_join(a[15], a[17])) + a[18:]]
    elif char == "Ю":
        stem, ring, hole = paths
        paths = [stem[:3] + list(_join(stem[3], ring[4])) + ring[5:] + ring[:3]
                 + list(_join(ring[3], stem[5])) + stem[6:], hole]
    elif char == "р":
        ring, stem, hole = paths
        paths = [stem[:2] + list(_join(stem[2], ring[4])) + ring[5:]
                 + list(_join(ring[0], stem[4])) + stem[5:], hole]
    elif char == "d":
        ring, hole, stem = paths
        paths = [list(_join(stem[0], ring[10])) + ring[11:] + ring[:6]
                 + list(_join(ring[6], stem[2])) + stem[3:], hole]
    elif char == "е":
        ring, bar = paths
        outer = _join(bar[3], ring[15])[1]
        start = _join(bar[1], ring[11])[1]
        end = _join(ring[14], bar[1])[0]
        paths = [ring[:9] + [(ring[9][0], outer[0]), outer] + ring[16:],
                 [start] + ring[12:14] + [end, (end[-1], start[0])]]
    elif char == "m":
        right, stem, left = paths
        paths = [stem[:2] + list(_join(stem[2], left[7])) + left[8:10]
                 + list(_join(left[10], right[8])) + right[9:] + right[:6]
                 + [(right[5][-1], left[12][-1]), left[13]] + left[:5]
                 + [(left[4][-1], stem[4][-1]), stem[5]]]
    for path in paths:
        for prev, edge in zip(path[-1:] + path[:-1], path):
            if abs(prev[-1]-edge[0]) > 1e-6:
                raise ValueError(f"Разрыв контура {char!r}")
    return paths


def _limits(edge):
    yield edge[0].real
    if len(edge) == 3:
        a, b, c = (p.real for p in edge)
        if (a-b)*(c-b) > 0:
            yield _split(edge, (a-b)/(a-2*b+c))[0][-1].real


def letters(text, x, baseline, width, spacing=0.06) -> str:
    """SVG path d. Ширина по краям краски, трекинг в em, ось Y направлена вниз."""
    tables = _tables()
    tracking = spacing*_u16(tables["head"], 18)
    paths, bounds = [], []
    offset = 0
    for char in text:
        for path in _outline(char):
            paths.append((offset, path))
            bounds.extend(offset+v for edge in path for v in _limits(edge))
        offset += _u16(tables["hmtx"], 4*_glyph_id(char)) + tracking
    if not bounds or width <= 0:
        raise ValueError("Нужны видимые символы и положительная ширина")
    left = min(bounds)
    scale = width/(max(bounds)-left)

    def xy(p):
        return f"{x+(offset+p.real-left)*scale:.6f} {baseline-p.imag*scale:.6f}"

    result = []
    for offset, path in paths:
        result.extend(("M", xy(path[0][0])))
        for i, edge in enumerate(path):
            if len(edge) == 3:
                result.extend(("Q", xy(edge[1]), xy(edge[2])))
            elif i != len(path)-1:
                result.extend(("L", xy(edge[1])))
        result.append("Z")
    return " ".join(result)


if __name__ == "__main__":
    out = ROOT / "build/landing/letters.svg"
    if out.resolve() != out:
        raise ValueError("Неожиданный путь к SVG")
    out.parent.mkdir(exist_ok=True, parents=True)
    rows = [f'<path d="{letters(s, 30, 115+145*i, 940 if len(s)>12 else 380)}"/>'
            for i, s in enumerate(SAMPLES)]
    out.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 910">\n'
                   + "\n".join(rows) + "\n</svg>\n", encoding="utf-8")

