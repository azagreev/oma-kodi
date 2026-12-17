"""Compare the rebuilt loyalty workbook with the checked-in template."""

from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts.output_paths import ROOT, checked_file


def metadata(path):
    with ZipFile(checked_file(ROOT / path)) as book:
        if bad_entry := book.testzip():
            raise ValueError(f"Invalid XLSX ZIP member: {bad_entry}")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        styles = ET.fromstring(book.read("xl/styles.xml"))
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))

    normal = styles.find("{*}cellStyles/{*}cellStyle[@name='Normal']")
    style = styles.find("{*}cellStyleXfs")[int(normal.get("xfId"))]
    default_cell = styles.find("{*}cellXfs")[0]
    fonts = styles.find("{*}fonts")
    titles = workbook.find("{*}definedNames/{*}definedName[@name='_xlnm.Print_Titles'][@localSheetId='0']")
    cells = sheet.findall("{*}sheetData/{*}row/{*}c")
    errors = [cell.get("r") for cell in cells if cell.get("t") == "e"]
    if errors:
        raise ValueError(f"Cached cell errors in {path}: {errors}")

    def attributes(parent, name):
        item = parent.find(name)
        return None if item is None else item.attrib

    return {
        "sheets": [item.get("name") for item in workbook.findall("{*}sheets/{*}sheet")],
        "page setup": attributes(sheet, "{*}pageSetup"),
        "fit to page": attributes(sheet, "{*}sheetPr/{*}pageSetUpPr"),
        "page margins": attributes(sheet, "{*}pageMargins"),
        "print titles": None if titles is None else titles.text,
        "default font": [[(child.tag, child.attrib) for child in fonts[int(item.get("fontId"))]]
                         for item in (style, default_cell)],
        "default alignment": [(item.get("applyAlignment"), attributes(item, "{*}alignment"))
                              for item in (style, default_cell)],
        "calculation properties": attributes(workbook, "{*}calcPr"),
    }, {cell.get("r"): formula.text for cell in cells if (formula := cell.find("{*}f")) is not None}


def main():
    reference, expected = metadata("docs/finance/Oma-Kodi-loyalty.xlsx")
    copy, actual = metadata("build/loyalty-book/rebuild/rebuilt.xlsx")
    mismatches = [f"{key}: expected {reference[key]!r}, got {copy[key]!r}"
                  for key in reference if reference[key] != copy[key]]
    if len(expected) != 216 or len(actual) != 216:
        mismatches.append(f"Formula count: expected 216, found {len(expected)} in template and {len(actual)} in rebuild")
    if changed := [address for address in sorted(expected.keys() | actual.keys())
                    if expected.get(address) != actual.get(address)]:
        mismatches.append(f"Different formulas at: {', '.join(changed)}")
    if mismatches:
        raise SystemExit("\n".join(mismatches))
    print("Matching print settings, default style, calculation settings and 216 formulas. No cached cell errors.")


if __name__ == "__main__":
    main()
