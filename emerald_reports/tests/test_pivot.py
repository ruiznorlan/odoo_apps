# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io
from datetime import date

from openpyxl import load_workbook

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import crosstab, normalize_definition
from odoo.addons.emerald_reports.engine.barcode import (
    BarcodeError,
    check_value,
    draw_barcode,
)
from odoo.addons.emerald_reports.engine.chart import (
    ChartData,
    _fill_dates,
    draw_chart,
    make_chart_data,
)
from odoo.addons.emerald_reports.engine.datasource import DataSource
from odoo.addons.emerald_reports.engine.pivot import Pivot
from odoo.addons.emerald_reports.engine.vector import iter_path, make_path, move_items


@tagged('post_install', '-at_install')
class TestPivot(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partners = cls.env['res.partner'].create([
            {'name': name, 'city': city, 'function': job, 'color': color, 'ref': "pivot"}
            for name, city, job, color in (
                ("A", "Alajuela", "Cook", 1), ("B", "Alajuela", "Pilot", 2), ("C", "Cartago", "Cook", 4),
                ("D", "Cartago", "Cook", 8), ("E", False, "Pilot", 16),
            )
        ])

    def dimension(self, field, **values):
        return {'field': field, **values}

    def chart(self, **values):
        return self.element('chart', 'chart', width=300, height=150, **{
            'category': {'field': 'city'}, 'value': {'field': 'color', 'operation': 'sum'}, **values,
        })

    def crosstab(self, **values):
        return self.element('table', 'crosstab', **{
            'width': 500, 'height': 30, 'rows': [{'field': 'city', 'label': "City"}], 'column': {'field': 'function'},
            'values': [{'field': 'color', 'operation': 'sum', 'label': "Points"}], **values,
        })

    def make_report(self, *elements, height=200, groups=(), section='report_footer', sections=None):
        definition = self.grouped_definition(groups, {section: (height, list(elements)), **(sections or {})}, domain="[('ref', '=', 'pivot')]")
        return self.env['emerald.report'].create({
            'name': "Pivot", 'model_id': self.env['ir.model']._get_id('res.partner'), 'definition': definition,
        })

    def make_data(self, report):
        run = report._prepare_run()
        [element] = [item for section in run.definition['sections'] for item in section['elements'] if item['type'] == 'chart']
        return make_chart_data(run.source, element, run._get_pivot_values(run.grouping.root))

    def get_rows(self, report, page=1):
        """ Return the texts of each line of a page. """
        lines = {}
        for item in report.get_page(page)['items']:
            if item['type'] == 'text':
                lines.setdefault(item['y'], []).append(item['text'])
        return list(lines.values())

    # Definition

    def test_wrong_definitions(self):
        for element, section in (
            (self.chart(kind='radar'), 'report_footer'), (self.chart(category={'field': 'a b'}), 'report_footer'),
            (self.chart(value={'field': 'color', 'operation': 'median'}), 'report_footer'), (self.chart(), 'detail'),
            (self.chart(chart_color='red'), 'report_footer'), (self.crosstab(rows=[]), 'report_footer'), (self.crosstab(), 'page_header'),
            (self.crosstab(values=[{'field': 'color', 'operation': 'sum'}] * 4), 'report_footer'),
            (self.element('b', 'barcode', text="1", symbology='morse'), 'detail'),
        ):
            with self.subTest(element=element), self.assertRaises(ValidationError):
                normalize_definition(self.env, self.definition(**{section: (200, [element])}))

    def test_wrong_fields(self):
        for element, error in (
            (self.chart(category={'field': 'nothing'}), "does not exist"), (self.chart(value={'field': 'name', 'operation': 'count'}, series={'field': 'x'}), "does not exist"),
            (self.chart(value={'field': 'create_date', 'operation': 'maximum'}), "not a number"),
            (self.crosstab(column={'field': 'city', 'interval': 'month'}), "Only dates"),
            (self.crosstab(values=[{'field': 'name', 'operation': 'sum'}]), "cannot be summarized"),
        ):
            with self.subTest(element=element), self.assertRaisesRegex(ValidationError, error):
                self.make_report(element)

    # Summaries

    def test_same_totals_as_the_groups(self):
        """ The cells add up to the totals, that are the ones of the groups. """
        groups = [{'field': 'city'}]
        summaries = [self.element(f's_{operation}', 'summary', field='color', operation=operation) for operation in ('sum', 'count', 'average', 'maximum')]
        run = self.make_report(self.chart(series={'field': 'function'}), groups=groups, sections={('group_footer', 'g1'): (20, summaries)})._prepare_run()
        specs = [('color', operation) for operation in ('sum', 'count', 'average', 'maximum')]
        options = {'interval': None, 'direction': 'asc', 'sort': None, 'limit': None, 'others': False, 'hierarchical': False}
        paths = ['city', 'function', 'color']
        rows = list(run.source.iter_values(run.ids, paths))
        pivot = Pivot(run.source, [{'field': 'city', **options}], {'field': 'function', **options}, specs, (paths, rows))
        for mine, group in zip(pivot.rows.all_groups, run.grouping.all_groups, strict=True):
            self.assertEqual(mine.name, group.name)
            for spec in specs:
                self.assertEqual(mine.summaries[spec], group.summaries[spec])
            cells = pivot.get_cells(mine)
            self.assertEqual(sum(cells[number, specs[0]][0] for number in (0, 1) if (number, specs[0]) in cells), mine.summaries[specs[0]][0])
        self.assertEqual([column.summaries[specs[0]] for column in pivot.columns], [[13], [18]])

    def test_max_columns(self):
        options = {'interval': None, 'direction': 'asc', 'sort': None, 'limit': None, 'others': False, 'hierarchical': False}
        run = self.make_report(self.chart(category={'field': 'function'}, series={'field': 'name'}))._prepare_run()
        paths, rows = run._get_pivot_values(run.grouping.root)
        pivot = Pivot(run.source, [{'field': 'function', **options}], {'field': 'name', **options}, [('color', 'sum')], (paths, rows), max_columns=3)
        # The largest ones in their order, and the rest together
        self.assertEqual([(column.name, column.summaries['color', 'sum']) for column in pivot.columns], [("D", [8]), ("E", [16]), ("Others", [7])])

    # Charts

    def test_chart_data(self):
        data = self.make_data(self.make_report(self.chart(series={'field': 'function'})))
        self.assertEqual(data.names, ["Alajuela", "Cartago", "None"])
        self.assertEqual([(name, values) for name, values, _color in data.series], [("Cook", [1, 12, 0]), ("Pilot", [2, 0, 16])])
        data = self.make_data(self.make_report(self.chart(
            category={'field': 'city', 'sort': True, 'direction': 'desc', 'limit': 1, 'others': True},
        )))
        self.assertEqual((data.names, data.series[0][1], data.others), (["None", "Others"], [16, 15], 1))

    def test_draw_charts(self):
        for kind in ('bar', 'horizontal_bar', 'line', 'area', 'pie'):
            for options in ({}, {'series': {'field': 'function'}, 'stacked': True, 'show_values': True}, {'legend': False, 'title': "The title"}):
                with self.subTest(kind=kind, options=options):
                    report = self.make_report(self.chart(kind=kind, **options))
                    items = report.get_page(1)['items']
                    self.assertTrue([item for item in items if item['type'] == 'path'])
                    self.assertEqual("The title" in self.texts({'items': items}), 'title' in options)
                    left, top = report.definition['page']['margin_left'], report.definition['page']['margin_top']
                    for item in items:
                        if item['type'] == 'path':
                            for points, _is_closed in iter_path(item['path']):
                                for x, y in points:
                                    self.assertTrue(left - 1 <= x <= left + 301 and top - 1 <= y <= top + 151, (x, y))
                    report._render('pdf')
                    self.assertIn(b'<path', report._render('html'))

    def test_chart_messages(self):
        self.partners[0].color = -5
        report = self.make_report(self.chart(kind='pie'))
        self.assertIn("negative", ' '.join(self.texts(report.get_page(1))))
        self.assertIn("too small", ' '.join(self.texts(self.make_report(self.chart() | {'height': 12}).get_page(1))))
        self.partners.ref = "other"
        self.assertIn("no data", ' '.join(self.texts(report.get_page(1))))

    def test_chart_labels(self):
        """ The names go in two lines, without splitting their words. """
        for number, partner in enumerate(self.partners):
            partner.city = f"Extraordinarily {number} long name"
        texts = self.texts(self.make_report(self.chart()).get_page(1))
        self.assertEqual(sum(text.startswith("Extra") and text.endswith("…") for text in texts), 5)
        self.assertFalse([text for text in texts if text.startswith("narily")])

    def test_pie_by_date(self):
        """ The periods without records have no slice. """
        self.env.flush_all()
        for partner, month in zip(self.partners, (1, 3, 6, 6, 12), strict=True):
            self.env.cr.execute('UPDATE res_partner SET create_date = %s WHERE id = %s', [f'2026-{month:02}-10', partner.id])
        self.env.invalidate_all()
        category = {'field': 'create_date', 'interval': 'month'}
        self.assertEqual(len(self.make_data(self.make_report(self.chart(kind='pie', category=category))).series), 4)
        self.assertEqual(len(self.make_data(self.make_report(self.chart(category=category))).names), 12)

    def test_pie_with_many_categories(self):
        self.env['res.partner'].create([{'name': f"P{number}", 'ref': "pivot", 'color': 1} for number in range(10)])
        data = self.make_data(self.make_report(self.chart(kind='pie', category={'field': 'name'})))
        self.assertEqual((len(data.names), data.names[-1]), (8, "Others"))
        report = self.make_report(self.chart(kind='pie', category={'field': 'name', 'limit': 9}))
        self.assertIn("up to 8 categories", ' '.join(self.texts(report.get_page(1))))

    def test_stacked_averages(self):
        """ The sum of the averages is not printed as if it were one. """
        value = {'field': 'color', 'operation': 'average'}
        texts = self.texts(self.make_report(self.chart(series={'field': 'function'}, value=value, stacked=True, show_values=True)).get_page(1))
        self.assertNotIn("3.00", texts)

    def test_extreme_values(self):
        chart = next(
            element for section in self.make_report(self.chart()).definition['sections'] for element in section['elements'] if element['type'] == 'chart'
        )
        self.assertTrue(draw_chart(self.env, chart, ChartData(["a", "b"], [("", [1e-323, 0], '#000000')], str, False), 300, 150))
        self.patch(DataSource, 'read', lambda source, record, path: 1e200 if path == 'color' else record[path])
        self.assertIn("too large", ' '.join(self.texts(self.make_report(self.chart()).get_page(1))))
        category = {'interval': 'year', 'sort': None, 'limit': None, 'direction': 'asc'}

        class Group:
            def __init__(self, year):
                self.key = date(year, 1, 1)
        groups = [Group(9998), Group(9999)]
        self.assertEqual(_fill_dates(groups, category, None), groups)

    def test_missing_dates(self):
        class Grouping:
            groups = [{'interval': 'month'}]

            def make_name(self, _group, value):
                return value.isoformat()

        class Group:
            def __init__(self, key):
                self.key = key
        first, last, empty = Group(date(2026, 1, 1)), Group(date(2026, 4, 1)), Group(None)
        category = {'interval': 'month', 'sort': None, 'limit': None, 'direction': 'asc'}
        self.assertEqual(_fill_dates([first, last, empty], category, Grouping()), [first, '2026-02-01', '2026-03-01', last, empty])
        category['direction'] = 'desc'
        self.assertEqual(_fill_dates([last, first], category, Grouping()), [last, '2026-03-01', '2026-02-01', first])
        category['sort'] = {'field': 'color'}
        self.assertEqual(_fill_dates([last, first], category, Grouping()), [last, first])

    def test_chart_of_a_group(self):
        report = self.make_report(
            self.chart(category={'field': 'name'}), section=('group_footer', 'g1'), groups=[{'field': 'function'}],
        )
        texts = [text for text in self.texts(report.get_page(1)) if text in "ABCDE"]
        self.assertEqual(texts, ["A", "C", "D", "B", "E"])

    # Cross-tabs

    def test_crosstab(self):
        rows = self.get_rows(self.make_report(self.crosstab()))
        self.assertEqual(rows, [
            ["City", "Cook", "Pilot", "Total"], ["Alajuela", "1", "2", "3"], ["Cartago", "12", "12"], ["None", "16", "16"],
            ["Total", "13", "18", "31"],
        ])
        rows = self.get_rows(self.make_report(self.crosstab(row_totals=False, column_totals=False)))
        self.assertEqual(rows, [["City", "Cook", "Pilot"], ["Alajuela", "1", "2"], ["Cartago", "12"], ["None", "16"]])
        rows = self.get_rows(self.make_report(self.crosstab(column=None)))
        self.assertEqual(rows[0], ["City", "Points"])

    def test_crosstab_with_two_rows_and_values(self):
        rows = self.get_rows(self.make_report(self.crosstab(
            rows=[{'field': 'function', 'label': "Job"}, {'field': 'city', 'label': "City"}], column={'field': 'ref'},
            values=[{'field': 'color', 'operation': 'sum', 'label': "Points"}, {'field': 'name', 'operation': 'count', 'label': "People"}],
            row_totals=False,
        )))
        self.assertEqual(rows, [
            ["pivot"], ["Job", "City", "Points", "People"],
            ["Cook", "Alajuela", "1", "1"], ["Cartago", "12", "2"], ["Total Cook", "13", "3"],
            ["Pilot", "Alajuela", "2", "1"], ["None", "16", "1"], ["Total Pilot", "18", "2"], ["Total", "31", "5"],
        ])

    def test_crosstab_among_other_elements(self):
        """ What is above and below of the table keeps its place, however long the table is. """
        report = self.make_report(
            self.element('a', text="Above"), self.crosstab() | {'y': 20}, self.element('b', text="Below", y=60),
            self.crosstab(column=None) | {'id': 'other', 'y': 80}, self.element('c', text="End", y=120),
        )
        rows = self.get_rows(report)
        self.assertEqual([rows[0], rows[1][0], rows[6], rows[7], rows[-1]], [["Above"], "City", ["Below"], ["City", "Points"], ["End"]])
        tops = [item['y'] for item in report.get_page(1)['items'] if item['type'] == 'text']
        self.assertEqual(tops, sorted(tops))

    def test_crosstab_on_several_pages(self):
        self.env['res.partner'].create([{'name': f"P{number}", 'city': f"City {number:03}", 'function': "Cook", 'color': 1, 'ref': "pivot"} for number in range(120)])
        for section in ('report_header', 'report_footer'):
            with self.subTest(section=section):
                report = self.make_report(self.crosstab(), section=section, sections={'page_header': (12, [self.element('h', text="Header")])})
                count = report.get_page(1)['page_count']
                self.assertGreater(count, 2)
                cities = []
                for page in range(1, count + 1):
                    rows = self.get_rows(report, page)
                    # The page header is below the one of the report only on the first page
                    is_below = section == 'report_header' and page == 1
                    self.assertEqual(rows[-1 if is_below else 0], ["Header"])
                    self.assertEqual(rows[0 if is_below else 1], ["City", "Cook", "Pilot", "Total"])
                    cities += [row[0] for row in rows if row[0].startswith("City ")]
                self.assertEqual(cities, [f"City {number:03}" for number in range(120)])

    def test_total_with_the_last_row(self):
        """ The totals do not go alone to another page, wherever the table begins. """
        split = set()
        for top in range(620, 700, 4):
            report = self.make_report(self.element('a', text="Above", height=top), self.crosstab() | {'y': top}, height=top + 30)
            for page in range(2, report.get_page(1)['page_count'] + 1):
                self.assertNotEqual(self.get_rows(report, page)[1][0], "Total")
                split.add(top)
        self.assertTrue(split)

    def test_header_with_the_only_row(self):
        """ Nor the header at the end of a page. """
        self.partners[1:].ref = "other"
        for top in range(620, 700, 4):
            report = self.make_report(self.element('a', text="Above", height=top), self.crosstab() | {'y': top}, height=top + 30)
            rows = self.get_rows(report)
            self.assertIn(len(rows), (1, 4), top)

    def test_keep_together(self):
        """ Also if the header of the group has nothing above the table. """
        self.env['res.partner'].create([
            {'name': f"{job}{number}", 'city': f"{job} {number:02}", 'function': job, 'color': 1, 'ref': "group"} for job in "GH" for number in range(35)
        ])
        report = self.make_report(self.crosstab(column=None), height=30, section=('group_header', 'g1'), groups=[{'field': 'function', 'keep_together': True}])
        report.definition = {**report.definition, 'data': {'domain': "[('ref', '=', 'group')]", 'order': []}}
        self.assertEqual(report.get_page(1)['page_count'], 2)
        self.assertFalse([text for text in self.texts(report.get_page(1)) if text.startswith("H")])
        report._render('xlsx')

    def test_wide_crosstab(self):
        """ The columns that do not fit go below, with the rows again. """
        report = self.make_report(self.crosstab(rows=[{'field': 'function', 'label': "Job"}], column={'field': 'name'}, column_width=100, label_width=90) | {'width': 300})
        rows = self.get_rows(report)
        self.assertEqual([row for row in rows if row[0] == "Job"], [["Job", "A", "B"], ["Job", "C", "D"], ["Job", "E", "Total"]])
        self.assertEqual([row for row in rows if row[0] == "Total"], [["Total", "1", "2"], ["Total", "4", "8"], ["Total", "16", "31"]])

    def test_crosstab_limits(self):
        self.patch(crosstab, 'MAX_CELLS', 3)
        report = self.make_report(self.crosstab())
        with self.assertRaisesRegex(UserError, "too many cells"):
            report.get_page(1)

    def test_crosstab_without_records(self):
        self.partners.ref = "other"
        report = self.make_report(self.element('a', text="Above"), self.crosstab() | {'y': 20})
        self.assertEqual(self.get_rows(report), [["Above"]])
        report._render('xlsx')

    def test_header_of_a_group_with_a_crosstab(self):
        self.env['res.partner'].create([{'name': f"P{number}", 'city': f"City {number:03}", 'function': "Cook", 'color': 1, 'ref': "pivot"} for number in range(120)])
        report = self.make_report(
            self.element('g', 'special', special='group_name'), self.crosstab(column=None) | {'y': 15}, height=60,
            section=('group_header', 'g1'), groups=[{'field': 'function', 'repeat_header': True}],
        )
        rows = self.get_rows(report, 2)
        self.assertEqual(rows[:2], [["Cook"], ["City", "Points"]])

    # Files

    def test_export(self):
        report = self.make_report(self.crosstab(), self.chart(title="Chart", series={'field': 'function'}) | {'y': 40})
        sheet = load_workbook(io.BytesIO(report._render('xlsx'))).active
        rows = [[cell.value for cell in row if cell.value is not None] for row in sheet.iter_rows()]
        rows = [row for row in rows if row]
        self.assertEqual(rows[:5], [
            ["City", "Cook", "Pilot", "Total"], ["Alajuela", 1, 2, 3], ["Cartago", 12, 12], ["None", 16, 16], ["Total", 13, 18, 31],
        ])
        # The data of the chart
        self.assertEqual(rows[5:], [["Chart", "Cook", "Pilot"], ["Alajuela", 1, 2], ["Cartago", 12], ["None", 16]])
        self.assertIn(b'PK', report._render('docx')[:2])

    def test_export_of_hidden_charts(self):
        report = self.make_report(self.chart(conditions={'hidden': 'true'}), self.element('a', text="Text", y=160))
        self.assertEqual(self.get_rows(report), [["Text"]])
        rows = [row for row in load_workbook(io.BytesIO(report._render('xlsx'))).active.iter_rows(values_only=True) if any(row)]
        self.assertEqual(len(rows), 1)

    def test_export_of_a_chart_with_too_much_data(self):
        self.patch(crosstab, 'MAX_CELLS', 3)
        report = self.make_report(self.chart(series={'field': 'name'}))
        self.assertIn("too many cells", str(list(load_workbook(io.BytesIO(report._render('xlsx'))).active.iter_rows(values_only=True))))
        report._render('docx')

    def test_page_header_in_a_file(self):
        report = self.make_report(
            self.crosstab(), self.chart() | {'y': 40}, section='report_header', sections={'page_header': (12, [self.element('h', text="Header")])},
        )
        rows = [row for row in load_workbook(io.BytesIO(report._render('xlsx'))).active.iter_rows(values_only=True) if any(row)]
        self.assertEqual(rows[-1][0], "Header")

    # Several currencies

    def test_currencies(self):
        usd, crc = self.env['res.currency'].with_context(active_test=False).search([('name', 'in', ('USD', 'CRC'))], order='name desc')
        original_read, original_get_type, original_format = DataSource.read, DataSource.get_type, DataSource.format
        self.patch(DataSource, 'read', lambda source, record, path: (
            (record.color, (crc if record.color == 2 else usd).id) if path == 'color' else original_read(source, record, path)
        ))
        self.patch(DataSource, 'get_type', lambda source, path: 'monetary' if path == 'color' else original_get_type(source, path))
        self.patch(DataSource, 'format', lambda source, path, value, options=None: (
            f'{source.env["res.currency"].browse(value[1]).name} {value[0]}' if path == 'color' else original_format(source, path, value, options)
        ))
        self.assertIn("several currencies", ' '.join(self.texts(self.make_report(self.chart()).get_page(1))))
        texts = self.texts(self.make_report(self.crosstab()).get_page(1))
        # Alajuela, and the totals of its column, have both
        self.assertEqual({text: texts.count(text) for text in ("USD 1", "CRC 2", "USD 12", "USD 13", "USD 16", "USD 29")}, {
            "USD 1": 2, "CRC 2": 4, "USD 12": 2, "USD 13": 1, "USD 16": 3, "USD 29": 1,
        })

    # Bar codes

    def test_barcode_values(self):
        for symbology, value, expected in (
            ('ean13', '750103131130', '7501031311309'), ('ean13', '7501031311309', '7501031311309'), ('ean8', '9638507', '96385074'),
            ('upca', '03600029145', '036000291452'), ('code39', 'ABC-1', 'ABC-1'), ('itf', '1234', '1234'), ('qr', 'ñ₡', 'ñ₡'),
        ):
            with self.subTest(symbology=symbology, value=value):
                self.assertEqual(check_value(symbology, value), expected)
                draw_barcode(symbology, value, 200, 80, '#000000')
        for symbology, value in (
            ('ean13', '7501031311300'), ('ean8', '1'), ('upca', 'a'), ('code39', 'abc'), ('itf', '123'), ('code128', 'ñ'), ('qr', ''), ('qr', 'x' * 1201),
        ):
            with self.subTest(symbology=symbology, value=value), self.assertRaises(BarcodeError):
                check_value(symbology, value)
        with self.assertRaises(BarcodeError):
            draw_barcode('code128', 'A long value', 20, 20, '#000000')

    def test_barcode(self):
        report = self.make_report(
            self.element('b', 'barcode', text='{name}{color}', symbology='code128', height=30),
            self.element('w', 'barcode', x=200, text='{name}', symbology='ean13', height=30), section='detail', height=40,
        )
        page = report.get_page(1)
        self.assertEqual(len([item for item in page['items'] if item['type'] == 'path']), 5)
        texts = self.texts(page)
        self.assertIn("A1", texts)
        self.assertIn("is not valid as EAN-13", ' '.join(texts))
        report._render('pdf')
        # In a file, its value
        sheet = load_workbook(io.BytesIO(report._render('xlsx'))).active
        self.assertEqual(sheet['A1'].value, "A1")

    def test_numbers_in_a_barcode(self):
        self.partners[0].color = 123456
        report = self.make_report(self.element('b', 'barcode', text='{color}', symbology='itf', width=200, height=30), section='detail', height=40)
        texts = self.texts(report.get_page(1))
        self.assertIn("123456", texts)

    def test_paths(self):
        path = make_path([[(0, 0), (1.234, 2)], [(3, 4), (5, 6)]])
        self.assertEqual(path, 'M0.00 0.00L1.23 2.00ZM3.00 4.00L5.00 6.00Z')
        [moved] = move_items([{'type': 'path', 'path': path}], 10, 20)
        self.assertEqual(moved['path'], 'M10.00 20.00L11.23 22.00ZM13.00 24.00L15.00 26.00Z')
