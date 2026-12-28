# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date, datetime
from time import perf_counter
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import DEFINITION_VERSION, normalize_definition
from odoo.addons.emerald_reports.engine.formulas import FormulaError, parse_formula
from odoo.addons.emerald_reports.engine.references import fill_text

TYPES = {
    'integer': 'integer', 'float': 'float', 'empty': 'float', 'amount': 'monetary', 'dollars': 'monetary',
    'name': 'char', 'blank': 'char', 'day': 'date', 'moment': 'datetime', 'state': 'selection', 'active': 'boolean',
}


class Context:
    """ Fixed values, instead of a record. """
    today = date(2026, 12, 28)
    now = datetime(2026, 12, 28, 5)

    def __init__(self, env):
        self.env = env
        self.shared = {}
        self.reads = 0
        self.values = {
            'integer': 7, 'float': 2.5, 'empty': None, 'amount': (100.0, 1), 'dollars': (5.0, 2), 'name': "José",
            'blank': '', 'day': date(2026, 2, 28), 'moment': datetime(2026, 3, 1, 2), 'state': "Draft", 'active': True,
        }

    def get_value(self, name):
        self.reads += 1
        return self.values[name]

    def get_code(self, name):
        return 'draft'

    def get_total(self, spec):
        return {'sum': (400.0, 1), 'count': 4}[spec[0]]

    def get_special(self, name):
        return 3

    def to_local(self, value):
        return value

    def from_day(self, day):
        return datetime(day.year, day.month, day.day, 6)

    def format(self, node_type, value, digits):
        return f'{value}' if digits is None else f'{value:.{digits}f}'


def get_type(name):
    if name not in TYPES:
        msg = "Unknown field"
        raise ValidationError(msg)
    return TYPES[name]


@tagged('post_install', '-at_install')
class TestFormulaLanguage(EmeraldReportsCommon):

    def evaluate(self, text):
        formula = parse_formula(self.env, text, get_type, {'record_number': 'number'})
        return formula.node.run(Context(self.env))

    def check(self, cases):
        for text, expected in cases.items():
            with self.subTest(formula=text):
                self.assertEqual(self.evaluate(text), expected)

    def test_operators(self):
        self.check({
            '1 + 2 * 3': 7, '(1 + 2) * 3': 9, '2 ^ 3 ^ 2': 512, '-2 ^ 2': -4, '10 mod 3': 1, '7 / 2': 3.5, '2 - 3 - 4': -5,
            '{integer} > 5 and not {active} or true': True, 'not not true': True, '0.1 + 0.2 = 0.3': True,
            '"a" + "b" & 1': 'ab1', '"say ""hi"""': 'say "hi"', "'it''s'": "it's",
            '{integer} in [1, 7]': True, '{name} IN ["Ana"]': False, '1 // comment\n + 1': 2, '3 <> 3': False,
        })

    def test_empty_values(self):
        self.check({
            '1 / 0': None, '{empty} + 1': None, '{empty} > 1': None, 'If {empty} > 1 Then 1 Else 2': 2,
            'Not ({empty} In [1])': None, 'Not ({empty} = 1 And True)': None, '{empty} = 1 Or True': True,
            '{empty} = 1 And False': False, '{empty} In [1, {empty}]': None,
            '"a" & {empty}': 'a', 'IsNull({empty})': True, 'IsNull({blank})': True, 'Coalesce({empty}, 9)': 9,
            'If 1 > 2 Then "a"': '', '9 ^ 999999': None, 'Sqr(-1)': None,
        })

    def test_amounts(self):
        self.check({
            '{amount} * 2 + 1': (201.0, 1), '{amount} + {dollars}': None, '{amount} > {dollars}': None,
            '{amount} / Sum({amount}) * 100': 25.0, '{amount} / Count({name})': (25.0, 1), 'Amount({amount}) + Amount({dollars})': 105.0,
            '-{amount}': (-100.0, 1), 'Round({amount} / 3, 2)': (33.33, 1), 'Greatest(1, {amount})': (100.0, 1),
            'If {amount} > 50 Then {amount} Else 0': (100.0, 1),
        })

    def test_dates(self):
        self.check({
            '{day} + 1': date(2026, 3, 1), 'Today - {day}': 303, 'DateAdd("month", 1, {day})': date(2026, 3, 28),
            'DateAdd("quarter", 1, {day})': date(2026, 5, 28), 'DateDiff("month", {day}, Today)': 10,
            'LastDay({day})': date(2026, 2, 28), 'Year({day}) * 100 + Month({day})': 202602, 'MonthName(2)': "February",
            'Coalesce(Today, Now)': datetime(2026, 12, 28, 6), 'Greatest({day}, {moment})': datetime(2026, 3, 1, 2),
            'If true Then {day} Else {moment}': datetime(2026, 2, 28, 6),
            'Date(2026, 1, 5) < {day}': True, 'Date(2026, 13, 5)': None, 'Date({moment})': date(2026, 3, 1),
        })

    def test_choices_and_texts(self):
        self.check({
            'If {integer} > 5 Then "High" Else If {integer} > 3 Then "Medium" Else "Low"': "High",
            'If({integer} > 5, 1, 2)': 1, 'If ({integer} > 5) Then 1': 1,
            'Select {name} Case "José", "Ana": 1 Case "x": 2 Default: 3': 1, 'Select {integer} Case 1: "a"': '',
            'Upper(Left({name}, 2)) & Right({name}, 1)': "JOé", 'Length({name})': 4, 'Code({state}) = "draft"': True,
            'ToText({float}, 0) & "%"': "2%", '{:record_number} * 2': 6,
        })
        self.assertEqual(len(self.evaluate('Replicate("ab", 999999999)')), 20000)
        self.assertEqual(len(self.evaluate('Replace(Replicate("x", 20000), "x", Replicate("y", 500))')), 20000)
        self.check({'Replace("a-b-c", "-", "")': "abc", 'Replace("aaa", "a", "bc")': "bcbcbc", 'Replace("a", "", "b")': "a"})

    def test_mistakes(self):
        for text, position in {
            '': 0, '1 +': 3, '{other}': 0, '1 + foo(1)': 4, '"abc': 0, '1 + "a"': 4, '(1': 2, 'If 1 Then 2': 3,
            '{amount} * {amount}': 9, 'Sum(1)': 0, 'DateAdd("x", 1, {day})': 8, '1 2': 2, '{:page_number}': 0,
            'If true Then 1 Else "a"': 20, '"a" In [1]': 8, '{day': 0, 'Left("a")': 0,
        }.items():
            with self.subTest(formula=text), self.assertRaises(FormulaError) as error:
                self.evaluate(text)
            with self.subTest(formula=text):
                self.assertEqual(error.exception.position, position)

    def test_compared_once(self):
        """ What is compared with several values is calculated once: otherwise it would multiply at each level. """
        select = lists = '{integer}'
        for _level in range(10):
            select = f'(Select {select} Case 1: 2 Case 2, 3: 4 Default: 5)'
            lists = f'If({lists} in [1, 2, 3, 4], 1, 2)'
        for text in (select, lists):
            context = Context(self.env)
            parse_formula(self.env, text, get_type).node.run(context)
            self.assertEqual(context.reads, 1)

    def test_abuse(self):
        for text in (
            '__import__("os")', '{name.__class__}', 'lambda: 1', '(' * 500 + '1' + ')' * 500, '+'.join(['1'] * 2000),
            'not ' * 1000 + '1', '-' * 4000 + '"a"', '"a".upper()', 'env', '[1, 2]', '1' * 400, '1' * 4900, '{name}[0]', 'name = 1',
        ):
            with self.subTest(formula=text[:40]), self.assertRaises(FormulaError):
                self.evaluate(text)


@tagged('post_install', '-at_install')
class TestFormulaReport(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partners = cls.env['res.partner'].create([
            {'name': name, 'ref': "formula", 'color': color, 'city': city}
            for name, color, city in (("Ana", 1, "Cartago"), ("Bea", 2, "Cartago"), ("Carla", 5, "Heredia"))
        ])
        cls.domain = "[('ref', '=', 'formula')]"

    def create(self, formulas, groups=(), **sections):
        definition = self.grouped_definition(
            list(groups), {
                {'group_header': ('group_header', 'g1'), 'group_footer': ('group_footer', 'g1')}.get(name, name): content
                for name, content in sections.items()
            }, domain=self.domain, order=[{'field': 'name', 'direction': 'asc'}],
        )
        definition['formulas'] = [{'name': name, 'text': text} for name, text in formulas.items()]
        report = self.create_report()
        report.definition = definition
        return report

    def field(self, path, element_id='f', **values):
        return self.element(element_id, 'field', field=path, **values)

    def test_formula_as_a_field(self):
        report = self.create(
            {'double': '{color} * 2', 'level': 'If {@double} > 3 Then "High" Else "Low"'},
            [{'field': '@level'}],
            group_header=(12, [self.element('g', 'special', special='group_name')]),
            detail=(12, [self.field('@double'), self.element('t', text="{name}: {@level}", x=200)]),
            group_footer=(12, [self.element('s', 'summary', field='@double', operation='sum')]),
        )
        self.assertEqual(self.texts(report.get_page()), [
            "High", "4", "Bea: High", "10", "Carla: High", "14", "Low", "2", "Ana: Low", "2",
        ])
        self.assertTrue(report._render_pdf().startswith(b'%PDF'))
        self.assertEqual(self.texts(report.copy().get_page()), self.texts(report.get_page()))

    def test_totals(self):
        report = self.create(
            {'share': '{color} / Sum({color}) * 100', 'group_share': '{color} / Sum({color}, {city}) * 100',
             'title': '{:group_name} & " " & Count({name}, {city}) & "/" & {:record_count}'},
            [{'field': 'city'}],
            group_header=(12, [self.element('t', text="{@title}")]),
            detail=(12, [self.field('@share'), self.field('@group_share', 'h', x=200)]),
        )
        self.assertEqual(self.texts(report.get_page()), [
            "Cartago 2/3", "12.50", "33.33", "25.00", "66.67", "Heredia 1/3", "62.50", "100.00",
        ])

    def test_without_records(self):
        report = self.create(
            {'total': 'Coalesce(Sum({color}), 0)', 'text': '"Total: " & {@total}'},
            detail=(12, [self.field('name')]), report_footer=(12, [self.field('@text', 'total')]),
        )
        definition = report.definition
        definition['data']['domain'] = "[('ref', '=', 'nothing')]"
        report.definition = definition
        self.assertEqual(self.texts(report.get_page()), ["Total: 0"])

    def test_wrong_formulas(self):
        for formulas, message in (
            ({'a': '{@a}'}, "depends on itself"), ({'a': '{@b}', 'b': '1 + {@a}'}, "depends on itself"),
            ({'a': '{@other}'}, "no formula called"),
            ({f'f{number}': f'1 + {{@f{number + 1}}}' for number in range(30)} | {'f30': '1'}, "too many others"),
            ({f'f{30 - number}': f'1 + {{@f{31 - number}}}' for number in range(30)} | {'f31': '1'}, "too many others"), ({'a': '1 +\n "b"'}, "line 2, column 2"),
            ({'a': '{nothing}'}, "does not exist"), ({'a': 'Sum({color}, {city})'}, "needs a group"),
            ({'a': 'Sum({color})', 'b': 'Sum({@a})'}, "already uses totals"), ({'a b': '1'}, "not valid"),
            ({'a': '1' * 6000}, "too long"), ({'a': '{image_1920}'}, "cannot print"),
        ):
            with self.subTest(formulas=formulas), self.assertRaisesRegex(ValidationError, message):
                self.create(formulas)
        with self.assertRaisesRegex(ValidationError, "uses totals"):
            self.create({'a': 'Sum({color})'}, [{'field': '@a'}])
        with self.assertRaisesRegex(ValidationError, "uses totals"):
            self.create({'a': 'Sum({color})'}, report_footer=(12, [self.element('s', 'summary', field='@a', operation='sum')]))
        with self.assertRaisesRegex(ValidationError, "two groups"):
            self.create({'a': 'Count({name}, {create_date})'}, [
                {'field': 'create_date', 'interval': 'year'}, {'field': 'create_date', 'interval': 'month'},
            ])
        with self.assertRaisesRegex(ValidationError, "no formula called"):
            self.create({}, detail=(12, [self.field('@gone')]))
        with self.assertRaisesRegex(ValidationError, "cannot be summarized"):
            self.create({'a': '{name}'}, report_footer=(12, [self.element('s', 'summary', field='@a', operation='sum')]))

    def test_restricted_fields(self):
        """ A formula reads as the user: it does not show a field that they cannot see. """
        report = self.create({'secret': '{color} + 1'}, detail=(12, [self.field('@secret')]))
        self.assertTrue(report.with_user(self.report_user).get_page())
        self.patch(self.env['res.partner']._fields['color'], 'groups', 'base.group_system')
        with self.assertRaises(AccessError):
            report.with_user(self.report_user).get_page()

    # -------------------------------------------------------------------------
    # Conditions
    # -------------------------------------------------------------------------

    def test_conditions_of_objects(self):
        report = self.create(
            {'high': '{color} > 1'},
            detail=(12, [self.field('name', conditions={
                'color': 'If {@high} Then "red"', 'bold': '{@high}', 'background': 'If {color} = 5 Then "#ff0000" Else "nothing"',
                'hidden': '{color} = 2', 'underline': '',
            })]),
        )
        items = report.get_page()['items']
        self.assertEqual([(item['text'], item['color'], item['bold']) for item in items if item['type'] == 'text'], [
            ("Ana", '#000000', False), ("Carla", '#C00000', True),
        ])
        self.assertEqual([item['color'] for item in items if item['type'] == 'rect'], ['#FF0000'])

    def test_conditions_of_sections(self):
        report = self.create({}, detail=(12, [self.field('name')], {'conditions': {
            'hidden': '{name} = "Ana"', 'new_page_before': '{color} = 5', 'background': '"yellow"',
        }}), page_header=(12, [self.element('h', text="Header")], {'conditions': {'hidden': '{color} < 5'}}))
        page = report.get_page()
        self.assertEqual(page['page_count'], 2)
        self.assertEqual(self.texts(page), ["Bea"])
        self.assertEqual([item['color'] for item in page['items'] if item['type'] == 'rect'], ['#FFF2A8'])
        self.assertEqual(self.texts(report.get_page(2)), ["Header", "Carla"])

    def test_wrong_conditions(self):
        for conditions, message in (
            ({'hidden': '1'}, "true or false"), ({'color': 'true'}, "must give a color"),
            ({'hidden': '{nothing}'}, "Condition “hidden”"), ({'other': 'true'}, "not valid"),
        ):
            with self.subTest(conditions=conditions), self.assertRaisesRegex(ValidationError, message):
                self.create({}, detail=(12, [self.field('name', conditions=conditions)]))

    def test_upgrade_from_version_3(self):
        definition = {**self.definition(), 'version': 3}
        definition.pop('formulas', None)
        result = normalize_definition(self.env, definition)
        self.assertEqual((result['version'], result['formulas']), (DEFINITION_VERSION, []))
        # It was printed as it is
        report = self.create_report(detail=(12, []))
        report.definition = {
            **self.definition(report_header=(12, [self.element('t', text="{{x}} {@juan} {name}")])), 'version': 3,
            'data': {'domain': self.domain, 'order': [{'field': 'name', 'direction': 'asc'}]},
        }
        self.assertEqual(self.texts(report.get_page()), ["{x} {@juan} Ana"])

    def test_mixed_dates(self):
        self.env.user.tz = 'America/Costa_Rica'
        report = self.create(
            {'moment': 'If {color} > 1 Then Date(2030, 1, 15) Else DateAdd("year", -30, {create_date})'},
            [{'field': '@moment', 'interval': 'month', 'direction': 'desc'}],
            group_header=(12, [self.element('g', 'special', special='group_name')]),
            detail=(12, [self.field('@moment', format={'date': 'iso', 'time': False})]),
        )
        self.assertEqual(self.texts(report.get_page())[:3], ["January 2030", "2030-01-15", "2030-01-15"])

    def test_long_texts(self):
        report = self.create(
            {'long': 'Replicate("x", 9999)', 'none': 'If {color} > 1 Then "a"'},
            report_footer=(12, [
                self.element('a', 'summary', field='@long', operation='count'),
                self.element('b', 'summary', field='@none', operation='count', x=200),
            ]),
        )
        self.assertEqual(self.texts(report.get_page()), ["3", "2"])
        with patch('odoo.addons.emerald_reports.engine.formula_source.MAX_SECONDS', 0), self.assertRaisesRegex(UserError, "too long"):
            report.get_page()

    def test_text_with_many_long_values(self):
        report = self.create_report()
        report.definition = {
            **self.definition(detail=(20, [self.element('t', text="{@f}" * 1000)])),
            'formulas': [{'name': 'f', 'text': 'Replicate("ab", 10000)'}],
        }
        self.assertEqual(len(fill_text("{@f}" * 1000, lambda _is_special, _name: "ab" * 10000)), 20000)
        start = perf_counter()
        report.get_page(record_ids=self.env.user.partner_id.ids)
        self.assertLess(perf_counter() - start, 5)

    def test_check_formula(self):
        report = self.create({'double': '{color} * 2', 'bad': '{color} * 2'}, detail=(12, [self.field('@double')])).with_user(self.designer)
        definition = report.definition
        definition['formulas'][1]['text'] = '{@bad}'
        for text, values, expected in (
            ('{@double} + 1', {'name': 'new'}, {'type': 'float'}), ('{name}', {'name': 'new'}, {'type': 'char'}),
            ('1 + "a"', {'name': 'new'}, {'error': "A number is expected here, not a text.", 'position': 4}),
            ('{color} > 1', {'condition': 'hidden'}, {'type': 'boolean'}),
        ):
            with self.subTest(text=text):
                self.assertEqual(report.check_formula(definition, text, **values), expected)
        for text, values, message in (
            ('{@bad}', {'name': 'new'}, "depends on itself"), ('{@double}', {'name': 'double'}, "depends on itself"),
            ('1', {'condition': 'color'}, "must give a color"), ('Sum({color}, {city})', {'name': 'new'}, "needs a group"),
        ):
            with self.subTest(text=text):
                self.assertIn(message, report.check_formula(definition, text, **values)['error'])
        self.assertEqual(report.get_formula_types(), {'double': 'float', 'bad': 'float'})
        with self.assertRaises(AccessError):
            report.with_user(self.report_user).check_formula(definition, '1', name='new')
