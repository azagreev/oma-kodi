"""Собрать макеты без доступа к сети и сверить результат с design/exports."""

import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as fitz
from pypdf import PdfReader

if __package__:
    from . import sheets
    from .output_paths import ROOT, checked_file, prepare_outputs
else:
    import sheets
    from output_paths import ROOT, checked_file, prepare_outputs

BUILD = ROOT / "build"
EXPORTS = ROOT / "design" / "exports"
PDF = "Sonnaya-Bukhta.pdf"
PNG = "Sonnaya-Bukhta-Mobile.png"


def pdf_links(path: Path) -> list[list[str | int]]:
    """Сохраняем адреса, номера страниц и порядок переходов."""
    reader = PdfReader(path)
    if len(reader.pages) != 4:
        raise ValueError(f"{path.name}: expected four pages")
    page_numbers = {p.indirect_reference.idnum: i for i, p in enumerate(reader.pages)}
    result = []
    for i, page in enumerate(reader.pages):
        entries = []
        for ref in page.get("/Annots", []):
            item = ref.get_object()
            if item.get("/Subtype") != "/Link":
                continue
            if "/Dest" in item:
                entries.append(page_numbers[item["/Dest"][0].idnum])
            else:
                entries.append(item["/A"]["/URI"])
        internal = [n for n in entries if isinstance(n, int)]
        if len(entries) != 3 or internal != ([1, 2, 3] if i == 0 else [0]):
            raise ValueError(f"{path.name}: navigation error on page {i + 1}")
        result.append(entries)
    return result


def verify_pdf(pdf: Path, reference: Path) -> None:
    if pdf_links(pdf) != pdf_links(reference):
        raise ValueError("Link destinations differ from the reference PDF")
    with fitz.open(pdf) as doc, fitz.open(reference) as baseline:
        for number, (page, expected) in enumerate(zip(doc, baseline, strict=True), start=1):
            if page.rect != expected.rect or page.get_text() != expected.get_text():
                raise ValueError(f"Text or size differs on page {number}")
            if page.get_pixmap().digest != expected.get_pixmap().digest:
                raise ValueError(f"Visual mismatch on page {number}")
    print("PDF OK: 4 pages, 12 links, text and rendered pixels match design/exports.")


def preview(pdf: Path, png: Path, reference: Path | None) -> None:
    poppler = shutil.which("pdftoppm")
    if poppler:
        subprocess.run(
            [
                poppler,
                "-singlefile",
                "-f",
                "1",
                "-l",
                "1",
                "-scale-to",
                "2000",
                "-png",
                str(pdf),
                str(png.with_suffix("")),
            ],
            check=True,
        )
    else:
        with fitz.open(pdf) as doc:
            page = doc[0]
            scale = 2000 / page.rect.width
            page.get_pixmap(matrix=fitz.Matrix(scale, scale)).save(png)
    actual = fitz.Pixmap(str(png))
    if (actual.width, actual.height) != (2000, 1250):
        raise ValueError("Preview must be 2000 x 1250 pixels")
    engine = "pdftoppm" if poppler else "PyMuPDF"
    if reference is None:
        print(f"Draft preview: {engine}, 2000 x 1250.")
        return
    expected = fitz.Pixmap(str(reference))
    if actual.digest == expected.digest:
        print(f"PNG OK: {engine}, 2000 x 1250 pixels, exact visual match.")
    else:
        # Different rasterizers and antialiasing settings may change the PNG.
        print(f"PNG: {engine}, 2000 x 1250. Pixels differ from the original Poppler render.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", action="store_true", help="Сохранить изменённый дизайн без сравнения с эталоном")
    args = parser.parse_args()
    destination = BUILD / "draft" if args.draft else BUILD
    # Исключаем и обратный случай, когда сам эталон указывает в build/.
    for name in (PDF, PNG):
        checked_file(EXPORTS / name)
    targets = prepare_outputs(destination, (PDF, PNG))
    with TemporaryDirectory(dir=destination) as temporary:
        staged = prepare_outputs(Path(temporary), (PDF, PNG))
        sheets.draw(staged[PDF])
        if args.draft:
            pdf_links(staged[PDF])
        else:
            verify_pdf(staged[PDF], EXPORTS / PDF)
        preview(staged[PDF], staged[PNG], None if args.draft else EXPORTS / PNG)
        for name, target in targets.items():
            staged[name].replace(checked_file(target))
            print(target)


if __name__ == "__main__":
    main()
