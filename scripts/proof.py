"""Собрать контактные листы всех трёх наборов изображений в build/proofs."""

from math import ceil
from pathlib import Path

import pymupdf as fitz
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

if __package__:
    from .output_paths import ROOT, checked_file, prepare_outputs
else:
    from output_paths import ROOT, checked_file, prepare_outputs

PHOTOS = ROOT / "assets" / "photos"
REFS = ROOT / "design" / "references"
OUTPUT = ROOT / "build" / "proofs"


def contact_sheet(target: Path, pictures: list[Path], columns: int, w: int, h: int) -> None:
    name = target.stem
    if not pictures:
        raise FileNotFoundError(f"No pictures found in {name}")
    rows = ceil(len(pictures) / columns)
    checked_file(target)
    sheet = canvas.Canvas(str(target), pagesize=(columns * w, rows * h), invariant=1)
    sheet.setTitle(name)
    for index, photo in enumerate(pictures):
        x, y = (index % columns) * w, (rows - index // columns - 1) * h
        sheet.drawImage(
            ImageReader(str(photo)), x + 3, y + 20, w - 6, h - 24, preserveAspectRatio=True
        )
        sheet.drawCentredString(x + w / 2, y + 5, photo.name)
    sheet.save()
    with fitz.open(target) as doc:
        doc[0].get_pixmap().save(checked_file(target.with_suffix(".png")))
    print(f"{name}: {len(pictures)} images")


def main() -> None:
    names = ("originals", "sutochno", "references")
    targets = prepare_outputs(OUTPUT, (name + suffix for name in names for suffix in (".pdf", ".png")))
    originals = sorted((PHOTOS / "originals").glob("owner*.webp"), key=lambda p: int(p.stem[5:]))
    photos = sorted((PHOTOS / "sutochno").glob("*.jpg"), key=lambda p: int(p.stem))
    contact_sheet(targets["originals.pdf"], originals, 3, 440, 272)
    contact_sheet(targets["sutochno.pdf"], photos, 5, 255, 166)
    contact_sheet(targets["references.pdf"], sorted(REFS.glob("*.jpg")), 2, 540, 350)


if __name__ == "__main__":
    main()
