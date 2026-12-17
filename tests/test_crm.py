"""Read both public XLSX files without Excel, network or third-party modules."""
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / 'crm'
SOURCE = ROOT / 'templates/Oma-Kodi-CRM.xlsx'
DEMO = ROOT / 'examples/Oma-Kodi-CRM-demo.xlsx'
SHEETS = ['Сводка', 'Гости', 'Обращения', 'Бронирования', 'Действия', 'Разрешения', 'Справочники']


def sheet(book, i):
    return ET.fromstring(book.read(f'xl/worksheets/sheet{i}.xml'))


def values(book, i):
    strings = [''.join(el.itertext()) for el in ET.fromstring(book.read('xl/sharedStrings.xml'))]
    result = {}
    for cell in sheet(book, i).iterfind('.//{*}c'):
        v = cell.findtext('{*}v')
        if v is not None:
            result[cell.get('r')] = strings[int(v)] if cell.get('t') == 's' else v
    return result


class TestCRM(unittest.TestCase):
    def test_standalone_and_navigation(self):
        for path in (SOURCE, DEMO):
            with self.subTest(path=path), ZipFile(path) as book:
                self.assertIsNone(book.testzip())
                self.assertFalse(any('vbaProject' in n or 'externalLinks/' in n for n in book.namelist()))
                for name in book.namelist():
                    if name.endswith('.rels'):
                        self.assertNotIn(b'TargetMode="External"', book.read(name))
                root = ET.fromstring(book.read('xl/workbook.xml'))
                self.assertEqual([tab.get('name') for tab in root.find('{*}sheets')], SHEETS)
                names = {n.get('name'): n.text for n in root.find('{*}definedNames')}
                self.assertEqual(names['GuestIDs'], "'Гости'!$B$6:$B$205")
                self.assertEqual(names['BookingIDs'], "'Бронирования'!$B$6:$B$205")
                for i, end in enumerate(['F205', 'M205', 'S205', 'S505', 'M205'], 2):
                    tab = sheet(book, i)
                    self.assertEqual(tab.find('.//{*}pane').get('topLeftCell'), 'D6')
                    table = ET.fromstring(book.read(f'xl/tables/table{i-1}.xml'))
                    self.assertEqual(table.find('{*}autoFilter').get('ref'), 'B5:' + end)
                    self.assertIsNotNone(tab.find('{*}conditionalFormatting'))
                    for rule in tab.find('{*}dataValidations'):
                        self.assertEqual(rule.get('showErrorMessage'), '1')
                        if rule.get('type') == 'list':
                            self.assertIn(rule.findtext('{*}formula1'), names)

    def test_empty_template_and_identical_live_formulas(self):
        with ZipFile(SOURCE) as blank, ZipFile(DEMO) as demo:
            self.assertNotIn(b'DEMO-', blank.read('xl/sharedStrings.xml'))
            for i in range(1, 7):
                def formulas(z):
                    result = {}
                    for c in sheet(z, i).iterfind('.//{*}c'):
                        self.assertNotEqual(c.get('t'), 'e', c.get('r'))
                        formula = c.findtext('{*}f')
                        if formula:
                            self.assertNotIn('#REF!', formula)
                            result[c.get('r')] = formula
                        elif z is blank and i > 1 and int(c.get('r')[1:]) >= 6:
                            self.assertIsNone(c.find('{*}v'), c.get('r'))
                            self.assertIsNone(c.find('{*}is'), c.get('r'))
                    return result
                stored = formulas(blank)
                self.assertEqual(stored, formulas(demo))
                if i > 1:
                    for row in [6, 100, 505 if i == 5 else 205]:
                        self.assertRegex(stored['C'+str(row)], rf'COUNTA\(B{row},D{row}:')
                        self.assertFalse(re.search(r'\$[A-Z]:\$[A-Z]', stored['C'+str(row)]))
            self.assertEqual([values(blank, 1)['C'+str(n)] for n in range(6, 11)], ['0'] * 5)

    def test_fictional_records_and_caches(self):
        with ZipFile(DEMO) as book:
            summary, guests, leads, stays, actions, permissions = [values(book, i) for i in range(1, 7)]
            self.assertEqual(leads['D6'], guests['B6'])
            self.assertNotEqual(leads['G6'], leads['H6'])
            self.assertEqual(stays['D6'], leads['B6'])
            self.assertEqual(stays['R6'], guests['B6'])
            self.assertEqual(actions['D7'], stays['B6'])
            self.assertEqual(stays['Q6'], 'Сверить версию')
            self.assertEqual(stays['Q7'], 'Ждать основания')
            self.assertEqual(stays['C8'], 'Внесено')
            self.assertEqual(actions['C6'], 'Внесено')
            self.assertEqual(summary['C9'], '0')
            self.assertEqual(stays['G6'], stays['F8'])
            self.assertEqual(int(stays['O6']), int(stays['G6'])-int(stays['F6']))
            self.assertEqual(summary['C7'], '0')
            self.assertEqual((actions['Q7'], actions['Q8']), ('Red', 'White'))
            self.assertGreater(float(actions['R7']), float(actions['M8']))
            self.assertEqual(actions['S8'], 'Конфликт')
            self.assertEqual(summary['C8'], '1')
            self.assertEqual(permissions['M7'], 'Не отправлять')
            self.assertEqual(summary['C10'], '1')
            self.assertEqual(summary['C6'], '4')


if __name__ == '__main__':
    unittest.main()
