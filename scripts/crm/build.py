"""Generate the two public workbooks from fixed fictional records only."""
import argparse
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from output_paths import ROOT, checked_file, prepare_outputs
sys.path.pop(0)

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
ET.register_namespace('x', NS[1:-1])
ET.register_namespace('r', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships')
TARGETS = {'demo': 'examples/Oma-Kodi-CRM-demo.xlsx', 'template': 'templates/Oma-Kodi-CRM.xlsx'}


def validate_range(parent, address, source):
    rule = ET.SubElement(parent, NS+'dataValidation', sqref=address, allowBlank='0' if source.endswith('IDs') else '1',
                         showErrorMessage='1', errorStyle='stop', errorTitle='Проверьте значение')
    first = ET.SubElement(rule, NS+'formula1')
    if source in ('date', 'time', 'minutes', 'positive'):
        rule.set('type', 'decimal' if source == 'time' else 'whole')
        rule.set('operator', 'greaterThanOrEqual')
        first.text = '0' if source == 'minutes' else '1'
        rule.set('error', 'Укажите дату и время.' if source in ('time', 'date') else 'Проверьте число.')
    else:
        rule.set('type', 'list')
        first.text = source
        rule.set('error', 'Выберите значение из списка.')


def native_controls(result, stage):
    """Add named validation ranges and error prompts absent in the JS export."""
    with ZipFile(io.BytesIO(base64.b64decode(result['xlsx']))) as z:
        data = {p: z.read(p) for p in z.namelist()}
    book = ET.fromstring(data['xl/workbook.xml'])
    names = ET.SubElement(book, NS+'definedNames')
    for key, value in result['names'].items():
        ET.SubElement(names, NS+'definedName', name=key).text = value
    data['xl/workbook.xml'] = ET.tostring(book, encoding='utf-8')
    for i, tab in enumerate(book.find(NS+'sheets'), 1):
        name = tab.get('name')
        if name not in result['rules']:
            continue
        part = f'xl/worksheets/sheet{i}.xml'
        sheet = ET.fromstring(data[part])
        validation = sheet.find(NS+'dataValidations')
        validation.clear()
        rules = result['rules'][name]
        validation.set('count', str(len(rules)))
        for address, source in rules.items():
            validate_range(validation, address, source)
        data[part] = ET.tostring(sheet, encoding='utf-8')
    with ZipFile(checked_file(stage), 'w', ZIP_DEFLATED) as z:
        for key, value in data.items():
            z.writestr(key, value)


def main():
    args = argparse.ArgumentParser()
    args.add_argument('--node', type=Path, required=True)
    args.add_argument('--skill', type=Path, required=True)
    args.add_argument('--publish', action='store_true', help='Replace public examples after checks')
    config = args.parse_args()
    tools = config.skill / 'container_tools'
    targets = {key: checked_file(ROOT/'crm'/path) for key, path in TARGETS.items()}
    outputs = prepare_outputs(ROOT/'build/crm',
                              [f'{key}.xlsx' for key in targets] +
                              [f'{key}-{n}.png' for key in targets for n in range(7)])
    env = dict(os.environ, TEMP=str(ROOT/'build/crm'), TMP=str(ROOT/'build/crm'),
               TMPDIR=str(ROOT/'build/crm'), PYTHONUTF8='1')
    for key in targets:
        result = json.loads(subprocess.check_output([config.node, HERE/'book.mjs', key], env=env))
        for index, image in enumerate(result['previews']):
            checked_file(outputs[f'{key}-{index}.png']).write_bytes(base64.b64decode(image))
        stage = outputs[f'{key}.xlsx']
        native_controls(result, stage)
        common, style = ['--middle'], []
        for name, end in result['bounds'].items():
            role = 'output' if name == 'Сводка' else 'input' if name in result['rules'] else 'support'
            common += ['--print-'+role, name]
            style += ['--title', f'{name}!B2:{end}2', '--gutter', f'{name}!A']
        reasons = {
            'Обращения!C6:C205': 'Для открытого обращения нужен срок ответа.',
            'Бронирования!C6:C205': 'Для резерва нужен срок действия.',
            'Бронирования!O6:O205': 'Длительность определена только для пары дат.',
            'Действия!C6:C505': 'Для задачи нужен срок.',
            'Действия!R6:R505': 'Интервал сеанса требует начала и окончания.',
            'Разрешения!C6:C205': 'Для выбора и отзыва нужны даты.',
        }
        formulas = [item for cell, reason in reasons.items() for item in ('--business-rule', cell, reason)]
        for script, flags in [('set_default_font', common), ('check_style', common + style),
                              ('check_worksheet_order', []), ('check_formulas', formulas)]:
            command = [sys.executable, '-B']
            if script == 'set_default_font' and os.name == 'nt' and not hasattr(os, 'fchmod'):
                # The formatter copies Unix mode bits to its temporary file.
                # New Windows files inherit the staging folder's ACL instead.
                command.extend(['-c', 'import os,sys,runpy;sys.argv.pop(0);'
                                'sys.path.insert(0,os.path.dirname(sys.argv[0]));'
                                'os.fchmod=lambda fd,mode:None;runpy.run_path(sys.argv[0],run_name="__main__")'])
            subprocess.run([*command, tools/(script+'.py'), stage, *flags], check=True, env=env)
        if key == 'demo':
            subprocess.run([config.node, HERE/'book.mjs', 'check', stage], check=True, env=env)
    if config.publish:
        for key, target in targets.items():
            checked_file(target).parent.mkdir(exist_ok=True, parents=True)
            checked_file(target).write_bytes(outputs[f'{key}.xlsx'].read_bytes())


if __name__ == '__main__':
    main()
