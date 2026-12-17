"""Complete the XLSX settings omitted by the Artifact Tool export."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts.output_paths import ROOT, checked_file


NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
ET.register_namespace("x", NS)
ET.register_namespace("r", "http://schemas.openxmlformats.org/officeDocument/2006/relationships")


def tag(name):
    return f"{{{NS}}}{name}"


def element(parent, name, index=None):
    existing = parent.find(tag(name))
    if existing is not None:
        return existing
    child = ET.Element(tag(name))
    if index is None:
        parent.append(child)
    else:
        parent.insert(index, child)
    return child


def format_workbook(workbook):
    sheets = workbook.find(tag("sheets"))
    if len(sheets) != 1 or sheets[0].get("name") != "Журнал":
        raise ValueError("Expected the single Журнал worksheet")
    anchor = workbook.find(tag("externalReferences"))
    if anchor is None:
        anchor = workbook.find(tag("functionGroups"))
    if anchor is None:
        anchor = sheets
    names = element(workbook, "definedNames", list(workbook).index(anchor) + 1)
    titles = names.find(f"{tag('definedName')}[@name='_xlnm.Print_Titles'][@localSheetId='0']")
    if titles is None:
        titles = ET.SubElement(names, tag("definedName"), name="_xlnm.Print_Titles", localSheetId="0")
    titles.text = "'Журнал'!$1:$7"
    calc = element(workbook, "calcPr", list(workbook).index(names) + 1)
    calc.attrib.update(calcMode="autoNoTable", iterate="1", iterateCount="100", iterateDelta="0.001")


def format_sheet(sheet):
    properties = element(sheet, "sheetPr", 0)
    element(properties, "pageSetUpPr").set("fitToPage", "1")
    margins = sheet.find(tag("pageMargins"))
    margins.attrib.update(left="0.25", right="0.25", top="0.25", bottom="0.25", header="0.3", footer="0.3")
    page = element(sheet, "pageSetup", list(sheet).index(margins) + 1)
    page.attrib.update(orientation="landscape", fitToWidth="1", fitToHeight="0")


def format_styles(styles):
    normal = styles.find(f"{tag('cellStyles')}/{tag('cellStyle')}[@name='Normal']")
    normal_style = styles.find(tag("cellStyleXfs"))[int(normal.get("xfId"))]
    default_cell = styles.find(tag("cellXfs"))[0]
    font = styles.find(tag("fonts"))[int(normal_style.get("fontId"))]
    element(font, "name").set("val", "Helvetica Neue")
    for style in (normal_style, default_cell):
        style.set("applyAlignment", "1")
        element(style, "alignment", 0).set("vertical", "center")


def format_xlsx(path):
    path = checked_file(ROOT / path)
    if not path.is_relative_to(ROOT / "build"):
        raise ValueError("Expected a staged workbook inside build/")
    transforms = {
        "xl/workbook.xml": format_workbook,
        "xl/styles.xml": format_styles,
        "xl/worksheets/sheet1.xml": format_sheet,
    }
    with TemporaryDirectory(dir=path.parent, prefix="xlsx-format-") as folder:
        formatted = checked_file(Path(folder) / path.name)
        with ZipFile(path) as source, ZipFile(formatted, "x") as target:
            if missing := transforms.keys() - set(source.namelist()):
                raise ValueError(f"Missing XLSX parts: {sorted(missing)}")
            for entry in source.infolist():
                data = source.read(entry)
                if transform := transforms.get(entry.filename):
                    root = ET.fromstring(data)
                    transform(root)
                    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
                target.writestr(entry, data)
        formatted.replace(checked_file(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    format_xlsx(parser.parse_args().stage)
