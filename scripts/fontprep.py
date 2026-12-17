"""Создать дополнительные копии начертаний в build/fonts для проверки."""

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

if __package__:
    from .output_paths import ROOT, prepare_outputs
else:
    from output_paths import ROOT, prepare_outputs

VARIABLE = ROOT / "assets" / "fonts" / "variable"
OUTPUT = ROOT / "build" / "fonts"
WEIGHTS = {
    "Manrope": (450, 520, 700, 800),
    "GolosText": (400, 500, 600),
    "Oswald": (600,),
    "CormorantGaramond": (500, 600),
}


def main() -> None:
    targets = prepare_outputs(
        OUTPUT, (f"{name}{weight}.ttf" for name, weights in WEIGHTS.items() for weight in weights)
    )
    for name, weights in WEIGHTS.items():
        with TTFont(VARIABLE / f"{name}.ttf", recalcTimestamp=False) as font:
            for weight in weights:
                face = instantiateVariableFont(font, {"wght": weight}, updateFontNames=False)
                identifier = f"{name}{weight}"
                if any(ord(letter) not in face.getBestCmap() for letter in "ЛадогаСоннаябухта"):
                    raise ValueError(f"Missing Cyrillic glyphs in {identifier}")
                for item in face["name"].names:
                    if item.nameID in (1, 4, 6):
                        item.string = identifier.encode(item.getEncoding())
                face.save(targets[f"{identifier}.ttf"])
                face.close()
                print(identifier)


if __name__ == "__main__":
    main()
