# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io
import json

from openpyxl import load_workbook

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import report_run


@tagged('post_install', '-at_install')
class TestSubreports(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.companies = cls.env['res.partner'].create([
            {'name': name, 'is_company': True, 'ref': "main", 'color': color} for color, name in enumerate(("One", "Two", "Three"))
        ])
        cls.contacts = cls.env['res.partner'].create([
            {'name': f"{company.name} {number}", 'parent_id': company.id, 'function': "child", 'color': number}
            for company in cls.companies[:2] for number in (1, 2, 3)
        ])
        cls.child = cls.make(cls, "Contacts", {
            'page_header': (12, [cls.element('t', text="Title")]),
            'detail': (12, [cls.element('n', 'field', field='name'), cls.element('c', 'field', field='color', x=150)]),
            'report_footer': (12, [cls.element('s', 'summary', field='color', operation='sum', x=150)]),
        }, domain="[('function', '=', 'child')]")

    def make(self, name, sections, **data):
        return self.env['emerald.report'].create({
            'name': name, 'model_id': self.env['ir.model']._get_id('res.partner'),
            'definition': self.grouped_definition([], sections, **data),
        })

    def subreport(self, links=(('parent_id', 'id'),), report=None, **values):
        return self.element('sub', 'subreport', y=12, x=20, width=400, height=12, report_id=(report or self.child).id, links=[
            {'target': target, 'value': value} for target, value in links
        ], **values)

    def make_main(self, *elements, section='detail', height=24, sections=None, **values):
        report = self.make("Main", {section: (height, [self.element('m', 'field', field='name'), *elements]), **(sections or {})},
                           domain="[('ref', '=', 'main')]", order=[{'field': 'color', 'direction': 'asc'}])
        if values:
            report.definition = {**report.definition, **values}
        return report

    def get_lines(self, report, number=1, **options):
        lines = {}
        for item in report.get_page(number, **options)['items']:
            if item['type'] == 'text':
                lines.setdefault(item['y'], []).append(item['text'])
        return [line for _y, line in sorted(lines.items())]

    def test_linked(self):
        """ Each record has its own ones, with their titles and totals. Without any, nothing is printed. """
        report = self.make_main(self.subreport())
        self.assertEqual(self.get_lines(report), [
            ["One"], ["Title"], ["One 1", "1"], ["One 2", "2"], ["One 3", "3"], ["6"],
            ["Two"], ["Title"], ["Two 1", "1"], ["Two 2", "2"], ["Two 3", "3"], ["6"],
            ["Three"],
        ])
        left = report.definition['page']['margin_left']
        self.assertEqual({item['x'] for item in report.get_page()['items'] if item['type'] == 'text' and item['text'] == "Title"}, {left + 20})

    def test_not_linked(self):
        report = self.make_main(self.subreport(()), section='report_footer')
        lines = self.get_lines(report)
        self.assertEqual((lines[1], len(lines), lines[-1]), (["Title"], 9, ["12"]))

    def test_number_of_queries(self):
        """ The records of all the subreports are searched for and read at once. """
        report = self.make_main(self.subreport())
        report.get_page()

        def count(records):
            self.env.flush_all()
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            self.assertEqual(report.get_page()['record_count'], records)
            return self.env.cr.sql_log_count - before
        few = count(3)
        companies = self.env['res.partner'].create([{'name': f"More {number}", 'ref': "main", 'is_company': True} for number in range(20)])
        self.env['res.partner'].create([{'name': "Child", 'function': "child", 'parent_id': company.id} for company in companies])
        self.assertLessEqual(count(23), few + 3)

    def test_linked_by_parameter(self):
        self.child.definition = {
            **self.child.definition, 'parameters': [{'name': 'color', 'type': 'number'}],
            'data': {**self.child.definition['data'], 'rules': [{'field': 'color', 'operator': '=', 'parameter': 'color'}]},
        }
        # The colors are 0, 1 and 2, and no contact has the first one
        report = self.make_main(self.subreport([('?color', 'color'), ('parent_id', 'id')]))
        self.assertEqual(self.get_lines(report), [["One"], ["Two"], ["Title"], ["Two 1", "1"], ["1"], ["Three"]])
        report = self.make_main(self.subreport([('?color', 'color')]))
        self.assertEqual(self.get_lines(report)[-5:], [["Three"], ["Title"], ["One 2", "2"], ["Two 2", "2"], ["4"]])

    def test_linked_by_a_day(self):
        # At that time it was still the previous day for this user
        self.env.user.tz = 'America/Costa_Rica'
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET create_date = '2026-01-02 03:00:00' WHERE id = %s", [self.companies[0].id])
        self.env.invalidate_all()
        self.child.definition = {
            **self.definition(detail=(12, [self.element('d', text="Day {?day}")])),
            'parameters': [{'name': 'day', 'type': 'date'}], 'data': {'domain': "[('name', '=', 'One 1')]", 'order': []},
        }
        lines = self.get_lines(self.make_main(self.subreport([('?day', 'create_date')])))
        self.assertEqual(lines[1], ["Day 01/01/2026"])

    def test_records_in_memory(self):
        self.child.definition = {**self.child.definition, 'parameters': [{'name': 'name', 'type': 'text'}]}
        report = self.make_main(self.subreport([('?name', 'name')]))
        parameter = self.env['ir.config_parameter'].sudo()
        # Three executions of six records
        parameter.set_int('emerald_reports.max_records', 18)
        report.get_page()
        parameter.set_int('emerald_reports.max_records', 17)
        with self.assertRaisesRegex(UserError, "subreports of this report have more than 17"):
            report.get_page()

    def test_too_many_executions(self):
        self.child.definition = {**self.child.definition, 'parameters': [{'name': 'text', 'type': 'text'}]}
        self.env['res.partner'].create([{'name': f"More {number}", 'ref': "main"} for number in range(210)])
        with self.assertRaisesRegex(UserError, "more than 200 times"):
            self.make_main(self.subreport([('?text', 'name')])).get_page()

    def test_several_pages(self):
        """ The titles of the subreport are printed again, below the page header of the main report. """
        self.env['res.partner'].create([
            {'name': f"One {number}", 'parent_id': self.companies[0].id, 'function': "child", 'color': 1} for number in range(100, 200)
        ])
        report = self.make_main(self.subreport(), sections={'page_header': (12, [self.element('h', text="Header")])})
        self.assertGreater(report.get_page()['page_count'], 1)
        self.assertEqual(self.get_lines(report, 2)[:2], [["Header"], ["Title"]])
        names = [
            line[0] for number in range(1, report.get_page()['page_count'] + 1) for line in self.get_lines(report, number) if line[0].startswith("One 1")
        ]
        self.assertEqual(len(names), 101)

    def test_too_long(self):
        self.patch(report_run, 'MAX_SUBREPORT_BLOCKS', 10)
        with self.assertRaisesRegex(UserError, "too long"):
            self.make_main(self.subreport(())).get_page()

    def test_repeated_titles(self):
        self.env['res.partner'].create([
            {'name': f"Row {number:03}", 'function': "long", 'city': f"City {number:03}", 'color': 1} for number in range(120)
        ])
        table = self.element(
            'table', 'crosstab', width=300, height=30, rows=[{'field': 'city', 'label': "Town"}], column=None,
            values=[{'field': 'color', 'operation': 'sum', 'label': "Points"}],
        )
        domain = "[('function', '=', 'long')]"
        self.child.definition = self.grouped_definition([], {'report_footer': (40, [table])}, domain=domain)
        # The groups that repeat their header do it too
        grouped = self.make("Grouped", {})
        grouped.definition = self.grouped_definition([{'field': 'function', 'repeat_header': True}], {
            ('group_header', 'g1'): (12, [self.element('g', 'special', special='group_name')]),
            'detail': (12, [self.element('n', 'field', field='name')]),
        }, domain=domain)
        for subreport, title in ((self.child, "Town"), (grouped, "long")):
            report = self.make_main(self.subreport((), subreport), section='report_footer')
            count = report.get_page()['page_count']
            self.assertGreater(count, 2)
            for number in range(1, count + 1):
                with self.subTest(title=title, number=number):
                    lines = self.get_lines(report, number)
                    self.assertEqual(sum(title in line for line in lines), 1)
                    self.assertNotIn(title, lines[-1])

    def test_page_numbers(self):
        self.child.definition = self.grouped_definition(
            [], {'detail': (12, [self.element('n', text="{:page_number}/{:page_count} {:record_number}/{:record_count}")])}, domain="[('function', '=', 'child')]",
        )
        self.assertIn(["1/1 2/3"], self.get_lines(self.make_main(self.subreport())))

    def test_without_access(self):
        """ The data and the reports are the ones that the user can open. """
        report = self.make_main(self.subreport())
        user = new_test_user(self.env, 'emerald_reader', groups='base.group_user,emerald_reports.emerald_reports_group_user')
        self.assertIn(["One 1", "1"], self.get_lines(report.with_user(user)))
        self.child.company_id = self.env['res.company'].create({'name': "Other"})
        with self.assertRaisesRegex(UserError, "cannot open one of the subreports"):
            report.with_user(user).get_page()
        self.child.unlink()
        with self.assertRaisesRegex(UserError, "no longer exists"):
            report.get_page()

    def test_records_without_access(self):
        report = self.make_main(self.subreport())
        user = new_test_user(self.env, 'emerald_reader', groups='base.group_user,emerald_reports.emerald_reports_group_user')
        self.env['ir.access'].create({
            'name': "Hide", 'model_id': self.env['ir.model']._get_id('res.partner'), 'operation': 'r', 'domain': "[('name', '!=', 'One 2')]",
        })
        self.assertEqual(self.get_lines(report.with_user(user))[:5], [["One"], ["Title"], ["One 1", "1"], ["One 3", "3"], ["4"]])

    def test_wrong_subreports(self):
        report = self.make_main(self.subreport())
        for links, target in (
            ([('nothing', 'id')], self.child), ([('?nothing', 'id')], self.child), ([(':record_id', 'id')], self.child),
            ([('parent_id', 'nothing')], self.child), ([], report),
        ):
            with self.subTest(links=links), self.assertRaises(ValidationError):
                self.make_main(self.subreport(links, target))
        with self.assertRaisesRegex(ValidationError, "contain itself"):
            self.child.definition = self.grouped_definition([], {'detail': (24, [self.subreport()])})
        with self.assertRaisesRegex(ValidationError, "header nor the footer of the page"):
            self.make_main(self.subreport(()), section='page_header')
        self.child.definition = {**self.child.definition, 'parameters': [
            {'name': 'words', 'type': 'text', 'multiple': True}, {'name': 'day', 'type': 'date'},
        ]}
        for target, value, message in (
            ('parent_id', 'name', "different types"), ('?day', 'name', "different types"), ('?words', 'name', "cannot be linked by"),
            ('parent_id', '?day', "not valid"),
        ):
            with self.subTest(target=target, value=value), self.assertRaisesRegex(ValidationError, message):
                self.make_main(self.subreport([(target, value)]))
        # It gets its own subreports later
        other = self.child.copy()
        self.child.definition = self.grouped_definition([], {'detail': (24, [self.subreport((), other)])})
        with self.assertRaisesRegex(UserError, "already contains subreports"):
            report.get_page()

    def test_on_demand(self):
        report = self.make_main(self.subreport(on_demand=True, text="See {name}"))
        self.assertEqual(self.get_lines(report), [["One"], ["See One"], ["Two"], ["See Two"], ["Three"], ["See Three"]])
        links = [item['link'] for item in report.get_page()['items'] if 'subreport' in item.get('link', {})]
        self.assertEqual(links, [{'subreport': 'sub', 'index': index} for index in range(3)])
        action = report.get_subreport_action('sub', 1)
        self.assertEqual((action['context']['active_id'], action['params']['parameters']), (self.child.id, {}))
        self.assertEqual(action['params']['record_ids'], self.contacts[3:].ids)
        self.assertEqual(report.get_subreport_action('sub', 2)['params']['record_ids'], [])
        lines = self.get_lines(self.child, record_ids=self.contacts[3:].ids)
        self.assertEqual(lines[1:-1], [["Two 1", "1"], ["Two 2", "2"], ["Two 3", "3"]])
        for element_id, index in (('sub', 3), ('sub', -1), ('m', 0)):
            with self.assertRaises(UserError):
                report.get_subreport_action(element_id, index)
        for record_ids in ("1", [True], [{}]):
            with self.assertRaisesRegex(UserError, "not valid"):
                self.child.get_page(record_ids=record_ids)

    def test_links_to_the_records(self):
        items = self.make_main(self.subreport()).get_page()['items']
        self.assertIn({'record': self.contacts[0].id, 'model': 'res.partner'}, [item.get('link') for item in items])

    def test_export(self):
        report = self.make_main(self.subreport())
        sheet = load_workbook(io.BytesIO(report._render('xlsx'))).active
        rows = [[cell.value for cell in row if cell.value is not None] for row in sheet.iter_rows()]
        self.assertEqual([row for row in rows if row][:6], [["One"], ["Title"], ["One 1", 1], ["One 2", 2], ["One 3", 3], [6]])
        for file_format in ('pdf', 'html', 'docx', 'csv', 'xlsx_data'):
            self.assertTrue(report._render(file_format))

    def test_charts_in_a_subreport(self):
        self.child.definition = self.grouped_definition([], {'report_header': (120, [self.element(
            'chart', 'chart', width=200, height=100, category={'field': 'name'}, value={'field': 'color', 'operation': 'sum'},
        )])}, domain="[('function', '=', 'child')]")
        report = self.make_main(self.subreport())
        self.assertEqual([text for text in self.texts(report.get_page()) if text in ("One 1", "Two 1")], ["One 1", "Two 1"])
        rows = load_workbook(io.BytesIO(report._render('xlsx'))).active.iter_rows(values_only=True)
        self.assertIn(("Two 3", 3), [tuple(value for value in row if value is not None) for row in rows])

    # Alerts

    def test_alerts(self):
        report = self.make_main(alerts=[
            {'name': "Never", 'condition': '{color} > 100', 'message': "Never"},
            {'name': "High", 'condition': '{color} >= 1', 'message': "{name} is {color} of {:record_count}"},
        ])
        page = report.get_page(with_groups=True)
        self.assertEqual(page['alerts'], [{'name': "High", 'message': "Two is 1 of 3", 'count': 2, 'ids': self.companies[1:].ids}])
        self.assertNotIn('alerts', report.get_page())
        for alert in (
            {'name': "A", 'condition': '{color}', 'message': "B"}, {'name': "A", 'condition': '{nothing} > 1', 'message': "B"},
            {'name': "A", 'condition': '{color} > 1', 'message': "{nothing}"}, {'name': "", 'condition': 'true', 'message': "B"},
        ):
            with self.subTest(alert=alert), self.assertRaises(ValidationError):
                self.make_main(alerts=[alert])

    # Columns of the detail

    def test_columns(self):
        report = self.make_main()
        report.definition = {**report.definition, 'page': {**report.definition['page'], 'columns': 2, 'column_gap': 10}}
        lines = [(item['text'], item['x'], item['y']) for item in report.get_page()['items'] if item['type'] == 'text']
        (one, left, first), (two, middle, second), (three, right, third) = lines
        self.assertEqual((one, two, three), ("One", "Two", "Three"))
        self.assertEqual((first, second, right), (second, first, left))
        self.assertAlmostEqual(third - first, 24, places=1)
        page = report.definition['page']
        self.assertAlmostEqual(middle - left, (612 - page['margin_left'] - page['margin_right'] - 10) / 2 + 10, places=1)

    def test_columns_and_pages(self):
        self.env['res.partner'].create([{'name': f"More {number:03}", 'ref': "main", 'color': 9} for number in range(197)])
        definition = self.grouped_definition([{'field': 'color'}], {
            'detail': (24, [self.element('n', 'field', field='name', width=60)]),
            ('group_header', 'g1'): (12, [self.element('g', 'special', special='group_name')]),
        }, domain="[('ref', '=', 'main')]")
        definition['page'] = {**definition['page'], 'columns': 3}
        report = self.make_main()
        report.definition = definition
        pages = [self.get_lines(report, number) for number in range(1, report.get_page()['page_count'] + 1)]
        # Each group begins in the first column
        self.assertEqual(pages[0][:6], [["0"], ["One"], ["1"], ["Two"], ["2"], ["Three"]])
        self.assertEqual(len(pages), 3)
        self.assertEqual(sum(len(line) for page in pages for line in page), 204)
        report._render('xlsx')

    def test_columns_and_conditional_breaks(self):
        report = self.make_main()
        definition = report.definition
        definition['page']['columns'] = 2
        definition['sections'][2]['conditions'] = {'new_page_after': '{name} = "Two"'}
        report.definition = definition
        self.assertEqual([self.get_lines(report, number) for number in (1, 2)], [[["One", "Two"]], [["Three"]]])

    def test_wrong_columns(self):
        report = self.make_main()
        for columns in (0, 11, 2.5, True, "2"):
            with self.subTest(columns=columns), self.assertRaises(ValidationError):
                report.definition = {**report.definition, 'page': {**report.definition['page'], 'columns': columns}}
        with self.assertRaisesRegex(ValidationError, "too narrow"):
            report.definition = {**report.definition, 'page': {**report.definition['page'], 'columns': 5, 'column_gap': 120}}
        report = self.make_main(self.subreport())
        with self.assertRaisesRegex(ValidationError, "several columns"):
            report.definition = {**report.definition, 'page': {**report.definition['page'], 'columns': 2}}

    def test_available_subreports(self):
        main = self.make_main(self.subreport(()))
        child = self.child.with_user(self.designer)
        available = {report['id'] for report in main.with_user(self.designer).get_available_subreports()}
        self.assertIn(self.child.id, available)
        self.assertNotIn(main.id, available)
        # It already has one
        self.assertNotIn(main.id, {report['id'] for report in child.get_available_subreports()})
        with self.assertRaises(AccessError):
            main.with_user(self.report_user).get_available_subreports()

    def test_alert_without_page_numbers(self):
        with self.assertRaisesRegex(ValidationError, "number of the page"):
            self.make_main(alerts=[{'name': "All", 'condition': 'true', 'message': "{name} {:page_number}"}])

    def test_check_the_condition_of_an_alert(self):
        report = self.create_report()
        self.assertEqual(report.check_formula(report.definition, '{color} > 5', condition='alert'), {'type': 'boolean'})
        self.assertIn('error', report.check_formula(report.definition, '{color} +', condition='alert'))

    def test_report_of_a_previous_version(self):
        """ What was saved without the last options is still valid, also in the other places that read it. """
        report = self.create_report(detail=(12, [self.element('n', 'field', field='name')]))
        definition = {key: value for key, value in report.definition.items() if key != 'alerts'}
        definition['page'] = {key: value for key, value in definition['page'].items() if key not in ('columns', 'column_gap')}
        self.env.cr.execute("UPDATE emerald_report SET definition = %s WHERE id = %s", [json.dumps(definition), report.id])
        report.invalidate_recordset()
        report._check_definition_fields()
        report._check_subreports()
        self.assertTrue(report.get_page(with_groups=True)['page_count'])
        self.assertTrue(self.make_main(self.subreport((), report)).get_page()['page_count'])
        self.assertTrue(report._export_reports())
