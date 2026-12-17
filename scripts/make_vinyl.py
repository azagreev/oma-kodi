"""One-colour cutter paths in mm. Regenerate with python -B scripts/make_vinyl.py."""
from pathlib import Path
import re
from vinyl_letters import letters

ROOT = Path(__file__).resolve().parents[1]
TOKEN = re.compile(r'[A-Za-z]|-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')


def safe(name):
    p = ROOT / name
    if not p.is_relative_to(ROOT) or p.resolve() != p or p.is_symlink():
        raise ValueError(name)
    return p


def transform(d, sx=1, sy=1, x=0, y=0):
    """Bake the transform so even a simple plotter reader sees only paths."""
    values = []
    axis = 0
    for t in TOKEN.findall(d):
        if t.isalpha():
            assert t in 'MLQCZ' and axis == 0, t
            values.append(t)
        else:
            v = float(t) * (sx, sy)[axis] + (x, y)[axis]
            values.append(f'{v:.4f}'.rstrip('0').rstrip('.') or '0')
            axis ^= 1
    result = ' '.join(values)
    assert values[-1] == 'Z' and values.count('M') == values.count('Z')
    return result


def circle(x, y, r):
    h = r * .55228475
    return (f'M {x+r} {y} C {x+r} {y+h} {x+h} {y+r} {x} {y+r} '
            f'C {x-h} {y+r} {x-r} {y+h} {x-r} {y} '
            f'C {x-r} {y-h} {x-h} {y-r} {x} {y-r} '
            f'C {x+h} {y-r} {x+r} {y-h} {x+r} {y} Z')


# Jay in profile. The small cuts are the crown, moustache and barred wing coverts.
BIRD = """
 M 712 91 Q 715 95 710 97 L 644 108
 C 625 109 642 147 627 182
 Q 606 239 536 259
 L 562 318 L 591 319 Q 602 320 602 334
 C 735 335 873 331 990 337 Q 1000 337 1000 343 Q 1000 350 990 351
 C 826 344 674 360 493 352 C 287 344 178 355 10 350
 Q 0 349 0 343 Q 0 337 10 337 C 164 335 306 331 417 332
 Q 416 327 424 318 L 448 261
 Q 404 252 361 229 L 195 290 Q 186 293 181 286 L 174 276
 L 289 225 Q 294 218 285 218 L 174 261 Q 165 264 162 256 L 158 244
 Q 156 239 162 237 L 315 177
 C 361 154 387 104 480 108
 C 511 107 524 82 495 55
 Q 491 48 499 47 Q 516 47 529 53
 L 499 19 Q 496 10 506 12 Q 532 18 549 31
 L 536 8 Q 534 0 543 1
 C 593 8 625 36 640 72 Q 677 74 712 91 Z
 M 623 95 C 602 99 574 86 552 99
 C 538 115 555 155 587 160
 Q 600 162 596 155
 C 589 147 576 123 597 116
 L 627 104 Q 634 98 623 95 Z
 M 563 32 Q 559 22 568 25 Q 582 31 588 42 Q 590 50 581 47 Z
 M 543 48 Q 539 39 548 41 L 566 53 Q 571 62 562 62 Z
 M 324 202 C 356 184 398 130 464 124 Q 476 123 470 132
 C 429 148 413 187 328 212 Q 318 213 324 202 Z
 M 370 215 Q 411 200 445 174 Q 451 170 453 177
 L 461 204 Q 462 213 453 214 Q 412 225 374 224 Q 363 224 370 215 Z
 M 461 163 L 476 151 L 490 198 L 474 203 Z
 M 487 145 L 504 137 L 518 189 L 501 194 Z
 M 515 134 Q 524 132 532 134 L 544 178 L 529 185 Z
 M 461 332 Q 469 318 449 318 L 442 318 L 465 264 Q 496 268 519 263 L 544 322 L 536 334 Z
 M 486 217 Q 525 209 559 187 Q 568 184 565 193
 C 554 214 520 229 489 227 Q 480 226 486 217 Z
""" + circle(606, 69, 15) + circle(609, 69, 6)
LEAVES = """
 M 73 227 Q 60 229 34 213 Q 14 201 13 175
 Q 12 168 19 169 Q 66 173 77 220 Q 78 226 73 227 Z
 M 89 226 Q 85 212 107 203 Q 125 195 146 198
 Q 151 199 148 205 Q 134 229 95 230 Q 89 230 89 226 Z
 M 13 158 Q 9 141 15 118 Q 17 110 23 115
 Q 50 133 43 163 Q 42 168 36 166 L 18 163 Q 14 162 13 158 Z
""" + circle(69, 154, 13)
SONG = """
 M 487 34 L 480 11 Q 478 1 487 0 Q 496 0 496 11
 L 497 33 Q 495 43 487 34 Z
 M 513 38 L 528 15 Q 535 5 542 12 Q 548 19 539 27
 L 520 45 Q 511 48 513 38 Z
 M 534 60 L 553 53 Q 565 50 565 60 Q 565 69 555 69 L 535 69 Q 527 66 534 60 Z
"""
# The silhouette occupies the full 400 mm. The canvas has no perimeter cut.
art = [
    BIRD,
    transform(LEAVES, .9, .9, 0, 111),
    transform(LEAVES, -1.13, 1.13, 1000, 66),
    transform(SONG, .98, .98, 263, 22),
    letters('Здесь чирикают птички', 7, 449, 986, .018),
    letters('OMA KODI', 366, 536, 268, .19),
    circle(321, 519, 8), circle(679, 519, 8)
]


def render(mirror=False, with_text=True):
    height = 217 if with_text else 144
    shapes = art if with_text else art[:4]
    paths = [transform(d, -.4 if mirror else .4, .4, 400 if mirror else 0) for d in shapes]
    body = '\n'.join('  <path d="' + d + '"/>' for d in paths)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="400mm" height="{height}mm" '
            f'viewBox="0 0 400 {height}" fill="#000000" fill-rule="evenodd" stroke="none">\n'
            + body + '\n</svg>\n')


if __name__ == '__main__':
    for mirror, label in [(False, 'direct'), (True, 'mirror')]:
        safe(f'design/vinyl/Oma-Kodi-400mm-{label}.svg').write_text(render(mirror), encoding='utf-8')
        safe(f'design/vinyl/Jay-400mm-{label}.svg').write_text(render(mirror, with_text=False), encoding='utf-8')
    safe('prototypes/red/landing/legacy-v3/images/birds.svg').write_text(render(), encoding='utf-8')
