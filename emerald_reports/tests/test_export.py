# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import csv
import io
import zipfile
from datetime import datetime

from lxml import etree, html
from openpyxl import load_workbook

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine.spreadsheet import ValueWriter

WORD = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


@tagged('post_install', '-at_install')
class TestExport(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = 'America/Costa_Rica'
        cls.partners = cls.env['res.partner'].create([
            {'name': name, 'city': city, 'color': color, 'ref': "export"}
            for name, city, color in (("=1+1", "Alajuela", 1), ("Bea & <b>", "Alajuela", 7), ("Carla\x02", "Cartago", 0))
        ])
        cls.env.flush_all()
        cls.env.cr.execute("UPDATE res_partner SET create_date = '2026-03-01 05:30' WHERE id IN %s", [tuple(cls.partners.ids)])
        cls.env.invalidate_all()
        cls.report = cls.env['emerald.report'].create({
            'name': "Exports: [1/2]", 'model_id': cls.env['ir.model']._get_id('res.partner'),
            'definition': cls.grouped_definition([{'field': 'city'}], {
                'report_header': (20, [cls.element('t', text="Title", style={'bold': True, 'font_size': 14})]),
                'page_header': (14, [
                    cls.element('h1', text="Person"), cls.element('h2', text="Points", x=300, width=60, style={'align': 'right'}),
                    cls.element('p', 'special', x=400, special='page_number'), cls.element('l', 'line', y=13, width=360, height=1),
                ]),
                ('group_header', 'g1'): (12, [cls.element('g', 'special', special='group_name')]),
                'detail': (12, [
                    cls.element('n', 'field', field='name'), cls.element('d', 'field', x=150, field='create_date'),
                    cls.element('c', 'field', x=300, width=60, field='color', style={'align': 'right'}),
                ]),
                ('group_footer', 'g1'): (12, [
                    # Wider than its column
                    cls.element('s', 'summary', x=200, width=160, field='color', operation='sum', style={'align': 'right'}),
                    cls.element('%', 'summary', x=400, width=60, field='color', operation='sum', percent_of='report') | {'id': 'pct'},
                ]),
                'page_footer': (12, [cls.element('f', text="Footer")]),
            }, domain="[('ref', '=', 'export')]", order=[{'field': 'id', 'direction': 'asc'}]),
        })

    def read_xlsx(self, file_format, report=None):
        workbook = load_workbook(io.BytesIO((report or self.report)._render(file_format)))
        self.assertEqual(workbook.sheetnames, ["Exports   1 2"] if not report else workbook.sheetnames)
        return workbook.active

    def test_xlsx(self):
        sheet = self.read_xlsx('xlsx')
        moment = datetime(2026, 2, 28, 23, 30)
        self.assertEqual([[cell.value for cell in row] for row in sheet.iter_rows()], [
            ["Title", None, None, None, None], ["Person", None, None, "Points", None],
            ["Alajuela", None, None, None, None],
            ["=1+1", moment, None, 1, None], ["Bea & <b>", moment, None, 7, None], [None, None, None, 8, 1],
            ["Cartago", None, None, None, None],
            ["Carla_x0002_", moment, None, 0, None], [None, None, None, 0, 0],
        ])
        self.assertEqual(sheet['A4'].data_type, 's')
        self.assertEqual(sheet['D6'].number_format, '#,##0')
        self.assertEqual(sheet['E6'].number_format, '#,##0.00%')
        self.assertIn('yyyy', sheet['B4'].number_format)
        self.assertTrue(sheet['A1'].font.bold)
        self.assertEqual(sheet['A2'].border.bottom.style, 'thin')
        self.assertEqual(sheet.row_dimensions[4].outlineLevel, 1)
        self.assertEqual(sheet.print_title_rows, '$2:$2')

    def test_xlsx_data(self):
        rows = [[cell.value for cell in row] for row in self.read_xlsx('xlsx_data').iter_rows()]
        # The titles are the ones that the designer has written, or the names of the fields
        self.assertEqual(rows[0], ["City", "Person", "Created on", "Points"])
        self.assertEqual(rows[1], ["Alajuela", "=1+1", datetime(2026, 2, 28, 23, 30), 1])
        self.assertEqual(len(rows), 4)

    def test_sheet_name(self):
        """ Excel does not allow the name of a sheet to end with an apostrophe, also once cut. """
        self.report.name = "Yearly summary of sales of all'"
        self.assertEqual(self.read_xlsx('xlsx', self.report).parent.sheetnames, ["Yearly summary of sales of all"])
        self.report.name = "Yearly summary of the sales off'ice"
        self.read_xlsx('xlsx_data', self.report)

    def test_hidden_section_with_condition(self):
        """ The columns of a section that only a formula shows are also columns of the file. """
        definition = self.definition(
            page_header=(24, [self.element('h', text="Person"), self.element('h2', text="Second", y=12)]),
            detail=(12, [self.element('n', 'field', field='name'), self.element('c', 'field', x=300, field='color')]),
        )
        definition['data']['domain'] = "[('ref', '=', 'export')]"
        next(section for section in definition['sections'] if section['type'] == 'detail').update(hidden=True, conditions={'hidden': "false"})
        self.report.definition = definition
        sheet = self.read_xlsx('xlsx', self.report)
        self.assertEqual((sheet['A3'].value, sheet['B3'].value), ("=1+1", 1))
        # All of the rows of the header are repeated
        self.assertEqual(sheet.print_title_rows, '$1:$2')

    def test_csv(self):
        rows = list(csv.reader(io.StringIO(self.report._render('csv').decode('utf-8-sig'))))
        self.assertEqual(rows[1:3], [
            # Not a formula for the program that opens it
            ["Alajuela", "'=1+1", "2026-02-28 23:30:00", "1"], ["Alajuela", "Bea & <b>", "2026-02-28 23:30:00", "7"],
        ])

    def test_docx(self):
        with zipfile.ZipFile(io.BytesIO(self.report._render('docx'))) as archive:
            for name in archive.namelist():
                etree.fromstring(archive.read(name))
            document = etree.fromstring(archive.read('word/document.xml'))
            footer = archive.read('word/footer1.xml').decode()
        tables = document.findall('.//w:tbl', WORD)
        # The page header is the first row of its table: Word repeats it
        self.assertEqual(len(tables), 2)
        self.assertEqual(len(tables[1].findall('.//w:tblHeader', WORD)), 1)
        texts = [[
            ''.join(cell.itertext()) for cell in row.findall('w:tc', WORD) if ''.join(cell.itertext())
        ] for row in tables[1].findall('w:tr', WORD)]
        self.assertEqual(texts[0], ["Person", "Points"])
        self.assertEqual(texts[3][0], "Bea & <b>")
        self.assertEqual(texts[-1], ["0", "0.00\N{NO-BREAK SPACE}%"])
        columns = len(tables[1].findall('w:tblGrid/w:gridCol', WORD))
        for row in tables[1].findall('w:tr', WORD):
            spans = [cell.find('w:tcPr/w:gridSpan', WORD) for cell in row.findall('w:tc', WORD)]
            self.assertEqual(sum(1 if span is None else int(span.get(f"{{{WORD['w']}}}val")) for span in spans), columns)
        self.assertIn('NUMPAGES', footer)

    def test_html(self):
        content = self.report._render('html').decode()
        self.assertNotIn("<b>", content)
        self.assertNotIn("<script", content)
        document = html.document_fromstring(content)
        page = self.report.get_page()
        self.assertEqual(
            [text.text for text in document.iter('text')], [text.replace("\x02", "") for text in self.texts(page)],
        )

    def test_number_formats(self):
        euro = self.env.ref('base.EUR')
        source = self.report._prepare_run().source
        writer = ValueWriter(self.env)
        self.assertEqual(
            writer.convert((-1234.5, euro.id), 'monetary', source.format_value('monetary', (-1234.5, euro.id))),
            (-1234.5, '#,##0.00 "€"'),
        )
        options = {'negative': 'parentheses', 'zero_blank': True, 'symbol': False, 'thousands': False, 'decimals': 0}
        self.assertEqual(writer.convert(3.0, 'float', "3", options), (3.0, '0;(0);'))
        self.assertEqual(writer.convert(None, 'date', ""), ("", ''))

    def test_nothing_to_export(self):
        report = self.create_report(detail=(12, [self.element('t', text="Always the same")]))
        with self.assertRaisesRegex(UserError, "no fields to export"):
            report._render('csv')
        self.assertTrue(report._render('xlsx'))
        empty = self.create_report(detail=(12, [self.element('n', 'field', field='name')]))
        empty.definition = empty.definition | {'data': empty.definition['data'] | {'domain': "[('id', '=', 0)]"}}
        for file_format in ('xlsx', 'xlsx_data', 'csv', 'docx', 'html'):
            with self.subTest(file_format=file_format):
                self.assertTrue(empty._render(file_format))

    def test_access(self):
        with self.assertRaises(AccessError):
            self.report.with_user(self.internal_user)._render('csv')

    # -------------------------------------------------------------------------
    # Viewer
    # -------------------------------------------------------------------------

    def test_outline(self):
        self.report.definition = self.report.definition | {'groups': [self.report.definition['groups'][0]]}
        groups = self.report.get_page(with_groups=True)['groups']
        self.assertEqual(groups, [{'name': "Alajuela", 'depth': 0, 'page': 1}, {'name': "Cartago", 'depth': 0, 'page': 1}])
        self.assertNotIn('groups', self.report.get_page())

    def test_find_text(self):
        self.partners[0].name = "Ñandú Núñez"
        page = self.report.get_page()
        [match] = self.report.find_text("nunez")
        self.assertEqual(match['page'], 1)
        self.assertEqual(page['items'][match['item']]['text'], "Ñandú Núñez")
        self.assertEqual(self.report.find_text("  "), [])
        self.assertEqual(self.report.find_text("nobody"), [])

    def test_links(self):
        links = {item['text']: item['link'] for item in self.report.get_page()['items'] if item.get('link')}
        self.assertEqual(links["Bea & <b>"], {'record': self.partners[1].id})
        action = self.report.get_group_action(links["8"]['group'])
        self.assertEqual((action['name'], action['res_model']), ("Alajuela", 'res.partner'))
        self.assertEqual(self.env['res.partner'].search(action['domain']), self.partners[:2].sorted())
        self.assertEqual(self.report.get_group_action(0)['domain'], [('id', 'in', self.partners.ids)])
        self.assertEqual(self.report.get_group_action(99)['domain'], [('id', 'in', [])])
