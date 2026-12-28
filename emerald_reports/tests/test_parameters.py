# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date, datetime

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from .test_sql import SqlCommon
from odoo.addons.emerald_reports.engine import ParameterSet, normalize_definition
from odoo.addons.emerald_reports.engine.parameters import resolve_date


class ParametersCommon(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.costa_rica, cls.panama = cls.env.ref('base.cr'), cls.env.ref('base.pa')
        cls.partners = cls.env['res.partner'].create([
            {'name': name, 'ref': "param", 'color': color, 'city': city, 'country_id': country.id}
            for name, color, city, country in (
                ("Ana", 1, "Cartago", cls.costa_rica), ("Bea", 2, "Colon", cls.panama), ("Carla", 5, "Heredia", cls.costa_rica),
            )
        ])

    def make(self, parameters, rules=(), text="{name}", formulas=(), **section):
        """ Return a report that prints ``text`` for each partner. """
        report = self.create_report()
        report.definition = {
            **self.definition(detail=(12, [self.element('t', text=text, width=500, **section)])),
            'data': {
                'domain': "[('ref', '=', 'param')]", 'order': [{'field': 'name', 'direction': 'asc'}],
                'rules': [{'field': field, 'operator': operator, 'parameter': name} for field, operator, name in rules],
            },
            'parameters': parameters,
            'formulas': [{'name': name, 'text': formula} for name, formula in formulas],
        }
        return report

    def print(self, report, **parameters):
        return self.texts(report.get_page(parameters=parameters))


@tagged('post_install', '-at_install')
class TestParameters(ParametersCommon):

    def test_relative_dates(self):
        today = date(2026, 5, 31)
        for value, expected in {
            'today': today, 'yesterday': date(2026, 5, 30), 'tomorrow': date(2026, 6, 1), '2026-01-02': date(2026, 1, 2),
            'month_start': date(2026, 5, 1), 'month_end': today, 'previous_month_start': date(2026, 4, 1),
            'previous_month_end': date(2026, 4, 30), 'quarter_start': date(2026, 4, 1), 'quarter_end': date(2026, 6, 30),
            'previous_quarter_start': date(2026, 1, 1), 'previous_quarter_end': date(2026, 3, 31),
            'year_start': date(2026, 1, 1), 'year_end': date(2026, 12, 31), 'previous_year_start': date(2025, 1, 1),
            'previous_year_end': date(2025, 12, 31), 'week_start': date(2026, 5, 25), 'previous_week_end': date(2026, 5, 24),
        }.items():
            with self.subTest(value=value):
                self.assertEqual(resolve_date(value, today), expected)

    def test_rules(self):
        report = self.make([
            {'name': 'minimum', 'type': 'number'}, {'name': 'colors', 'type': 'number', 'multiple': True},
            {'name': 'between', 'type': 'number', 'range': True}, {'name': 'city', 'type': 'text'},
            {'name': 'country', 'type': 'record', 'model': 'res.country'}, {'name': 'person', 'type': 'boolean'},
        ], [
            ('color', '>=', 'minimum'), ('color', '!=', 'colors'), ('color', '=', 'between'), ('city', 'ilike', 'city'),
            ('country_id', '=', 'country'), ('active', '=', 'person'),
        ])
        for values, expected in (
            ({}, ["Ana", "Bea", "Carla"]), ({'minimum': 2}, ["Bea", "Carla"]), ({'colors': [1, 5]}, ["Bea"]),
            ({'between': {'from': 2, 'to': None}}, ["Bea", "Carla"]), ({'between': {'from': 1, 'to': 2}}, ["Ana", "Bea"]),
            ({'city': "CAR"}, ["Ana"]), ({'country': self.costa_rica.id, 'minimum': 2}, ["Carla"]),
            ({'person': False}, []), ({'person': True, 'colors': []}, ["Ana", "Bea", "Carla"]), ({'city': ""}, ["Ana", "Bea", "Carla"]),
        ):
            with self.subTest(values=values):
                self.assertEqual(self.print(report, **values), expected)
        self.assertTrue(report._render_pdf(parameters={'minimum': 2}).startswith(b'%PDF'))

    def test_dates_with_time(self):
        self.env.user.tz = 'America/Costa_Rica'
        for partner, moment in zip(self.partners, (datetime(2026, 1, 2, 5, 59), datetime(2026, 1, 2, 6), datetime(2026, 1, 3, 6)), strict=True):
            partner.write({'barcode': partner.name})
            self.env.cr.execute("UPDATE res_partner SET create_date = %s WHERE id = %s", [moment, partner.id])
        self.partners.invalidate_recordset()
        for operator, expected in {
            '=': ["Bea"], '!=': ["Ana", "Carla"], '<': ["Ana"], '<=': ["Ana", "Bea"], '>': ["Carla"], '>=': ["Bea", "Carla"],
        }.items():
            with self.subTest(operator=operator):
                report = self.make([{'name': 'day', 'type': 'date'}], [('create_date', operator, 'day')])
                self.assertEqual(self.print(report, day='2026-01-02'), expected)
        report = self.make([{'name': 'days', 'type': 'date', 'range': True}], [('create_date', '=', 'days')])
        self.assertEqual(self.print(report, days={'from': '2026-01-01', 'to': '2026-01-02'}), ["Ana", "Bea"])
        report = self.make([{'name': 'days', 'type': 'date', 'multiple': True}], [('create_date', '!=', 'days')])
        self.assertEqual(self.print(report, days=['2026-01-01', '2026-01-03']), ["Bea"])

    def test_last_date(self):
        everyone = ["Ana", "Bea", "Carla"]
        for operator, expected in {'=': [], '!=': everyone, '<': everyone, '<=': everyone, '>': [], '>=': []}.items():
            with self.subTest(operator=operator):
                report = self.make([{'name': 'day', 'type': 'date'}], [('create_date', operator, 'day')])
                self.assertEqual(self.print(report, day='9999-12-31'), expected)
        report = self.make([{'name': 'days', 'type': 'date', 'range': True}], [('create_date', '=', 'days')])
        self.assertEqual(self.print(report, days={'from': '2020-01-01', 'to': '9999-12-31'}), everyone)

    def test_decimals_in_integer_fields(self):
        # 1, 2 and 5
        everyone = ["Ana", "Bea", "Carla"]
        for operator, expected in {
            '=': [], '!=': everyone, '<': ["Ana", "Bea"], '<=': ["Ana", "Bea"], '>': ["Carla"], '>=': ["Carla"],
        }.items():
            with self.subTest(operator=operator):
                report = self.make([{'name': 'color', 'type': 'number'}], [('color', operator, 'color')])
                self.assertEqual(self.print(report, color=2.5), expected)
        report = self.make([{'name': 'colors', 'type': 'number', 'multiple': True}], [('color', '=', 'colors')])
        self.assertEqual(self.print(report, colors=[1, 2.5]), ["Ana"])
        self.assertEqual(self.print(report, colors=[2.5]), [])

    def test_hierarchy_of_the_records(self):
        with self.assertRaisesRegex(ValidationError, "not a relation with a hierarchy"):
            self.make([{'name': 'country', 'type': 'record', 'model': 'res.country'}], [('country_id', 'child_of', 'country')])

    def test_print_values(self):
        report = self.make(
            [
                {'name': 'day', 'type': 'date', 'default': '2026-01-31'}, {'name': 'span', 'type': 'number', 'range': True},
                {'name': 'level', 'type': 'text', 'multiple': True, 'options': [{'value': 'a', 'label': "High"}, {'value': 'b', 'label': "Low"}]},
                {'name': 'country', 'type': 'record', 'model': 'res.country'}, {'name': 'nothing', 'type': 'text'},
            ],
            text="{?day}|{?span}|{?span.to}|{?level}|{?country}|{?nothing}|{@next}|{@inside}",
            formulas=[('next', '{?day} + 1'), ('inside', '{color} In {?span} And {country_id} In {?country} And {name} In {?level} Or false')],
        )
        self.assertEqual(self.print(report)[0], "01/31/2026||||||02/01/2026|Yes")
        report = self.make(report.definition['parameters'], text="{?span}|{?span.to}|{?level}|{?country}|{@inside}|{@same}", formulas=[
            ('inside', '{color} In {?span} And {country_id} In {?country}'), ('same', 'Upper({?country}) & {?level}'),
        ])
        self.assertEqual(
            self.print(report, span={'from': 2, 'to': 5}, level=['b', 'a'], country=self.costa_rica.id),
            [f"2 – 5|5|Low, High|Costa Rica|{inside}|COSTA RICALow, High" for inside in ("No", "No", "Yes")],
        )

    def test_wrong_values(self):
        report = self.make([
            {'name': 'number', 'type': 'number'}, {'name': 'day', 'type': 'date', 'range': True},
            {'name': 'list', 'type': 'text', 'options': [{'value': 'a', 'label': "A"}]}, {'name': 'text', 'type': 'text'},
            {'name': 'yes', 'type': 'boolean'}, {'name': 'country', 'type': 'record', 'model': 'res.country', 'multiple': True, 'domain': "[('code', '!=', 'PA')]"},
        ])
        for values in (
            {'number': "1"}, {'number': True}, {'number': float('nan')}, {'number': float('inf')}, {'number': [1]}, {'day': '2026-01-01'},
            {'day': {'from': 'x'}}, {'day': {'from': '2026-02-01', 'to': '2026-01-01'}}, {'list': 'b'}, {'text': 5}, {'text': "x" * 2000},
            {'text': "\0"}, {'yes': 1}, {'country': self.costa_rica.id}, {'country': [self.panama.id]}, {'country': ["1"]},
            {'country': [2**31 - 1]}, {'day': {'to': '9999-12-31', 'from': {}}},
        ):
            with self.subTest(values=values), self.assertRaises(UserError):
                self.print(report, **values)
        with self.assertRaises(UserError):
            report.get_page(parameters=[1])

    def test_required(self):
        report = self.make([{'name': 'color', 'label': "Color", 'type': 'number', 'required': True}], [('color', '=', 'color')])
        with self.assertRaisesRegex(UserError, "Fill in “Color”"):
            report.get_page()
        [parameter] = report.get_parameters()
        self.assertEqual((parameter['label'], parameter['required'], parameter['value']), ("Color", True, None))
        self.assertEqual(self.print(report, color=5), ["Carla"])

    def test_cascade(self):
        State = self.env['res.country.state']
        state = State.search([('country_id', '=', self.costa_rica.id)], limit=1)
        report = self.make([
            {'name': 'country', 'type': 'record', 'model': 'res.country', 'default': self.costa_rica.id},
            {'name': 'state', 'type': 'record', 'model': 'res.country.state', 'parent': 'country', 'parent_field': 'country_id'},
        ])
        self.assertTrue(self.print(report, state=state.id))
        self.assertTrue(self.print(report, state=state.id, country=None))
        with self.assertRaisesRegex(UserError, "no longer available"):
            self.print(report, state=state.id, country=self.panama.id)
        # To fill in the panel again, a wrong value is only ignored
        values = {item['name']: item['value'] for item in report.get_parameters({'state': state.id, 'country': self.panama.id})}
        self.assertEqual(values, {'country': self.panama.id, 'state': None})

    def test_access(self):
        """ The records are searched for as the user: nobody gets the name of one that they cannot read. """
        report = self.make([{'name': 'country', 'type': 'record', 'model': 'res.country'}], text="{?country}")
        self.env['ir.access'].create({
            'name': "Hide", 'model_id': self.env['ir.model']._get_id('res.country'), 'operation': 'r',
            'domain': f"[('id', '!=', {self.panama.id})]",
        })
        report = report.with_user(self.report_user)
        self.assertEqual(self.print(report, country=self.costa_rica.id)[0], "Costa Rica")
        with self.assertRaises(UserError):
            self.print(report, country=self.panama.id)
        with self.assertRaises(AccessError):
            report.get_parameters(definition=report.sudo().definition)
        with self.assertRaises(AccessError):
            report.with_user(self.internal_user).get_parameters()

    def test_wrong_definitions(self):
        text, number = {'name': 'a', 'type': 'text'}, {'name': 'a', 'type': 'number'}
        record = {'name': 'a', 'type': 'record', 'model': 'res.country'}
        for parameters, rules, message in (
            ([text, text], [], "same name"), ([{**number, 'range': True}, {'name': 'a_from', 'type': 'text'}], [], "same name"),
            ([{'name': 'a b', 'type': 'text'}], [], "not valid"), ([{'name': 'a', 'type': 'x'}], [], "not valid"),
            ([{**number, 'default': "1"}], [], "not valid"), ([{**number, 'range': True, 'multiple': True}], [], "cannot be a range"),
            ([{**record, 'model': 'no.model'}], [], "Choose the records"), ([{**record, 'domain': "[('x', '=', 1)]"}], [], "filter of the parameter"),
            ([{**record, 'parent': 'b', 'parent_field': 'x'}, {**record, 'name': 'b'}], [], "must go after"),
            ([{**record, 'name': 'b'}, {**record, 'parent': 'b', 'parent_field': 'name'}], [], "depends on"),
            ([text], [('color', '=', 'a')], "cannot filter"), ([text], [('name', '=', 'b')], "not valid"),
            ([record], [('state_id', '=', 'a')], "cannot filter"), ([text], [('name', '>', 'a')], "not valid"),
            ([text], [('nothing', '=', 'a')], "does not exist"),
        ):
            with self.subTest(parameters=parameters, rules=rules), self.assertRaisesRegex(ValidationError, message):
                self.make(parameters, rules)
        for wrong in ("{?b}", "{?a.from}"):
            with self.subTest(text=wrong), self.assertRaisesRegex(ValidationError, "no parameter"):
                self.make([text], text=wrong)
        for formula, message in (('{color} In {?a}', "text is expected"), ('{?b}', "no parameter"), ('Sum({?a})', "")):
            with self.subTest(formula=formula), self.assertRaisesRegex(ValidationError, message):
                self.make([text], formulas=[('f', formula)])

    def test_upgrade_from_version_4(self):
        definition = {**self.definition(detail=(12, [self.element('t', text="{?a} {#b} {{x}} {name}")])), 'version': 4}
        for name in ('parameters', 'running_totals'):
            definition.pop(name, None)
        result = normalize_definition(self.env, definition)
        [detail] = [section for section in result['sections'] if section['type'] == 'detail']
        self.assertEqual(detail['elements'][0]['text'], "{{?a}} {{#b}} {{x}} {name}")  # noqa: RUF027
        self.assertEqual((result['parameters'], result['running_totals'], result['data']['rules']), ([], [], []))


@tagged('post_install', '-at_install')
class TestSqlParameters(SqlCommon):

    def test_values(self):
        report = self.create_sql_report("SELECT 1 AS a", {'detail': (0, [])})
        definition = report.definition
        definition['parameters'] = [
            {'name': 'text', 'type': 'text', 'default': "x"}, {'name': 'days', 'type': 'date', 'range': True, 'default': {'from': 'today'}},
            {'name': 'numbers', 'type': 'number', 'multiple': True}, {'name': 'country', 'type': 'record', 'model': 'res.country'},
            {'name': 'yes', 'type': 'boolean'}, {'name': 'texts', 'type': 'text', 'multiple': True},
        ]
        report.definition = definition
        report.sql_query = """
            SELECT :p_text AS t, :p_days_from AS f, :p_days_to IS NULL AS e, 2 = ANY(:p_numbers) AS n, :p_numbers IS NULL AS nn,
                   :p_country AS c, :p_yes AS y, array_length(:p_texts, 1) AS l
        """
        report.action_test_query()
        self.assertEqual(report.sql_column_ids.mapped('type'), ['char', 'date', 'boolean', 'boolean', 'boolean', 'integer', 'boolean', 'integer'])
        definition = report.definition
        definition['sections'][2]['elements'] = [self.element('t', text="{t}|{f}|{e}|{n}|{nn}|{c}|{y}|{l}", width=500)]
        definition['sections'][2]['height'] = 12
        report.definition = definition
        today = ParameterSet(self.env, {'parameters': []}).today
        self.assertEqual(self.texts(report.get_page()), [f"x|{fields.Date.to_string(today) and today.strftime('%m/%d/%Y')}|Yes||Yes|||"])
        malicious = "'; DROP TABLE res_country; -- {name} $1 %s"
        self.assertEqual(
            self.texts(report.get_page(parameters={
                'text': malicious, 'numbers': [1, 2], 'country': self.costa_rica.id, 'yes': False, 'texts': ["{a,b}", "NULL", '"'],
                'days': {'from': '2026-01-01', 'to': '2026-01-02'},
            })),
            [f"{malicious}|01/01/2026|No|Yes|No|{self.costa_rica.id}|No|3"],
        )
        report.sql_query = "SELECT :p_other AS a"
        with self.assertRaisesRegex(UserError, "no parameter with that name"):
            report.action_test_query()

    def test_rules_are_only_for_models(self):
        report = self.create_sql_report()
        definition = report.definition
        definition['parameters'] = [{'name': 'a', 'type': 'text'}]
        definition['data']['rules'] = [{'field': 'code', 'operator': '=', 'parameter': 'a'}]
        with self.assertRaisesRegex(ValidationError, "used in its query"):
            report.definition = definition
