# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine.datasource import DataSource


@tagged('post_install', '-at_install')
class TestAnalysis(EmeraldReportsCommon):
    """ Groups sorted by their totals, percentages, running totals and hierarchies. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partners = cls.env['res.partner'].create([
            {'name': name, 'city': city, 'color': color, 'ref': "analysis", 'zip': postal_code}
            for name, city, color, postal_code in (
                ("Ana", "Alajuela", 1, "a"), ("Bea", "Bagaces", 7, "b"), ("Carla", "Bagaces", 2, "a"),
                ("Dora", "Cartago", 4, "a"), ("Eva", "Dota", 4, "b"), ("Fer", False, 3, "b"),
            )
        ])
        cls.domain = "[('ref', '=', 'analysis')]"

    def render(self, groups, sections, running_totals=(), **data):
        definition = self.grouped_definition(groups, sections, **{
            'domain': self.domain, 'order': [{'field': 'name', 'direction': 'asc'}], **data,
        })
        definition['running_totals'] = [{'operation': 'sum', **total} for total in running_totals]
        report = self.env['emerald.report'].create({
            'name': "Test", 'model_id': self.env['ir.model']._get_id('res.partner'), 'definition': definition,
        })
        self.assertTrue(report._render_pdf().startswith(b'%PDF'))
        return report.get_page()

    def summary(self, field='color', operation='sum', **values):
        return self.element('s', 'summary', field=field, operation=operation, x=300, **values)

    @property
    def group_name(self):
        return self.element('n', 'special', special='group_name', width=200)

    def patch_amounts(self, amounts):
        """ Make of the color an amount: ``{name: (amount, currency)}``. """
        source_class = 'odoo.addons.emerald_reports.engine.datasource.DataSource'
        original_read, original_type, original_format = (
            getattr(DataSource, name) for name in ('read', 'get_type', 'format')
        )

        def read(source, record, path):
            return amounts[record.name] if path == 'color' else original_read(source, record, path)

        def get_type(source, path):
            return 'monetary' if path == 'color' else original_type(source, path)

        def format_value(source, path, value, options=None):
            if path == 'color':
                return source.format_value('monetary', value, options)
            return original_format(source, path, value, options)
        for name, function in (('read', read), ('get_type', get_type), ('format', format_value)):
            patcher = patch(f'{source_class}.{name}', function)
            patcher.start()
            self.addCleanup(patcher.stop)

    # -------------------------------------------------------------------------
    # Order and limit of the groups
    # -------------------------------------------------------------------------

    def print_top(self, **group):
        page = self.render([{'field': 'city', 'sort': {'field': 'color', 'operation': 'sum'}, 'direction': 'desc', **group}], {
            ('group_footer', 'g1'): (12, [self.group_name, self.summary()]), 'report_footer': (12, [self.summary() | {'id': 't'}]),
        })
        texts = self.texts(page)
        return list(zip(texts[:-1:2], texts[1:-1:2], strict=True)), texts[-1]

    def test_sort_by_summary(self):
        groups, total = self.print_top()
        # The ones with the same amount, by name
        self.assertEqual(groups, [("Bagaces", "9"), ("Cartago", "4"), ("Dota", "4"), ("None", "3"), ("Alajuela", "1")])
        self.assertEqual(total, "21")
        groups, _total = self.print_top(direction='asc')
        self.assertEqual([name for name, _amount in groups], ["Alajuela", "None", "Cartago", "Dota", "Bagaces"])

    def test_limit(self):
        self.assertEqual(self.print_top(limit=2), ([("Bagaces", "9"), ("Cartago", "4")], "13"))
        self.assertEqual(self.print_top(limit=2, others=True), ([("Bagaces", "9"), ("Cartago", "4"), ("Others", "8")], "21"))
        self.assertEqual(self.print_top(limit=5, others=True)[0][-1], ("Alajuela", "1"))
        self.assertEqual(self.print_top(limit=1, direction='asc'), ([("Alajuela", "1")], "1"))

    def test_groups_inside_of_others(self):
        page = self.render(
            [{'field': 'city', 'sort': {'field': 'color', 'operation': 'sum'}, 'direction': 'desc', 'limit': 1, 'others': True}, {'field': 'zip'}],
            {
                ('group_header', 'g1'): (12, [self.group_name]), ('group_header', 'g2'): (12, [self.group_name | {'id': 'n2'}]),
                'detail': (12, [self.element('f', 'field', field='name')]),
            },
        )
        self.assertEqual(self.texts(page), ["Bagaces", "a", "Carla", "b", "Bea", "Others", "a", "Ana", "Dora", "b", "Eva", "Fer"])

    def test_sort_by_amounts(self):
        colones, dollars = self.env.ref('base.CRC').id, self.env.ref('base.USD').id
        amounts = {"Ana": (5.0, colones), "Bea": (0.0, dollars), "Carla": (9.0, colones), "Dora": (0.0, False), "Eva": (-1.0, colones), "Fer": (7.0, colones)}
        self.patch_amounts(amounts)
        page = self.render([{'field': 'city', 'sort': {'field': 'color', 'operation': 'sum'}}], {('group_header', 'g1'): (12, [self.group_name])})
        self.assertEqual(self.texts(page), ["Dota", "Cartago", "Alajuela", "None", "Bagaces"])
        amounts["Bea"] = (1.0, dollars)
        with self.assertRaisesRegex(UserError, "several currencies"):
            self.render([{'field': 'city', 'sort': {'field': 'color', 'operation': 'sum'}}], {})

    # -------------------------------------------------------------------------
    # Percentages
    # -------------------------------------------------------------------------

    def test_percentages(self):
        page = self.render([{'field': 'zip'}, {'field': 'city'}], {
            ('group_footer', 'g2'): (12, [
                self.summary(percent_of='g1', format={'decimals': 0}), self.summary(percent_of='report') | {'id': 'r', 'x': 400},
            ]),
            ('group_footer', 'g1'): (12, [self.summary(operation='count', percent_of='report') | {'id': 'c'}]),
        })
        texts = [text.replace("\N{NO-BREAK SPACE}", "") for text in self.texts(page)]
        # Alajuela 1, Bagaces 2 and Cartago 4 of 7; Bagaces 7, Dota 4 and None 3 of 14
        self.assertEqual(texts, [
            "14%", "4.76%", "29%", "9.52%", "57%", "19.05%", "50.00%", "50%", "33.33%", "29%", "19.05%", "21%", "14.29%", "50.00%",
        ])

    def test_percentages_by_currency(self):
        colones, dollars = self.env.ref('base.CRC').id, self.env.ref('base.USD').id
        self.patch_amounts({
            "Ana": (25.0, colones), "Bea": (75.0, colones), "Carla": (2.0, dollars), "Dora": (6.0, dollars), "Eva": (0.0, False), "Fer": (0.0, False),
        })
        page = self.render([{'field': 'city'}], {('group_footer', 'g1'): (12, [self.summary(percent_of='report', format={'symbol': False})])})
        self.assertEqual(sorted(self.texts(page)), ["25.00", "25.00", "75.00", "75.00"])

    def test_percentage_without_total(self):
        self.partners.color = 0
        page = self.render([{'field': 'city'}], {('group_footer', 'g1'): (12, [self.summary(percent_of='report')])})
        self.assertEqual(self.texts(page), [])

    # -------------------------------------------------------------------------
    # Running totals
    # -------------------------------------------------------------------------

    def test_running_totals(self):
        fields = [self.element(name, 'field', field=f'#{name}', x=100 * number) for number, name in enumerate(('all', 'group', 'big', 'mean', 'many'))]
        definition = self.grouped_definition([{'field': 'city'}], {
            'detail': (12, fields), 'report_footer': (12, [self.element('t', text="Total: {#all}, {@double}", width=300)]),
        }, domain=self.domain, order=[{'field': 'name', 'direction': 'asc'}])
        definition['running_totals'] = [
            {'name': 'all', 'field': 'color', 'operation': 'sum'}, {'name': 'group', 'field': '@same', 'operation': 'sum', 'reset': 'g1'},
            {'name': 'big', 'field': 'color', 'operation': 'sum', 'condition': '{color} > 3'},
            {'name': 'mean', 'field': 'color', 'operation': 'average'}, {'name': 'many', 'field': 'city', 'operation': 'count'},
        ]
        definition['formulas'] = [{'name': 'double', 'text': '{#all} * 2'}, {'name': 'same', 'text': '{color}'}]
        report = self.create_report()
        report.definition = definition
        page = report.get_page()
        texts = self.texts(page)
        self.assertEqual([texts[start:start + 5] for start in range(0, 30, 5)], [
            ["1", "1", "0", "1.00", "1"], ["8", "7", "7", "4.00", "2"], ["10", "9", "7", "3.33", "3"],
            ["14", "4", "11", "3.50", "4"], ["18", "4", "15", "3.60", "5"], ["21", "3", "15", "3.50", "5"],
        ])
        self.assertEqual(texts[-1], "Total: 21, 42")

    def test_running_totals_by_currency(self):
        colones, dollars = self.env.ref('base.CRC').id, self.env.ref('base.USD').id
        self.patch_amounts({
            "Ana": (0.0, False), "Bea": (1.0, colones), "Carla": (2.0, dollars), "Dora": (3.0, colones), "Eva": (0.0, False), "Fer": (4.0, dollars),
        })
        page = self.render([], {'detail': (12, [self.element('r', 'field', field='#all', format={'symbol': False})])}, [{'name': 'all', 'field': 'color'}])
        first, second = sorted((colones, dollars))
        final = {colones: "4.00", dollars: "6.00"}
        self.assertEqual(self.texts(page)[:2], ["0.00", "1.00"])
        self.assertEqual(self.texts(page)[-2:], [final[first], final[second]])

    def test_wrong_running_totals(self):
        total = {'name': 'a', 'field': 'color'}
        for totals, message in (
            ([total, total], "same name"), ([{**total, 'reset': 'g9'}], "not valid"), ([{**total, 'field': 'name'}], "cannot be summarized"),
            ([{**total, 'condition': '1'}], "true or false"), ([{**total, 'condition': 'Sum({color}) > 1'}], "cannot use other totals"),
            ([{**total, 'condition': '{#a} > 1'}], "cannot use other totals"), ([{**total, 'condition': '{x}'}], "Running total “a”"),
        ):
            with self.subTest(totals=totals), self.assertRaisesRegex(ValidationError, message):
                self.render([], {}, totals)
        with self.assertRaisesRegex(ValidationError, "no running total"):
            self.render([], {'detail': (12, [self.element('r', 'field', field='#b')])})

    # -------------------------------------------------------------------------
    # Hierarchies
    # -------------------------------------------------------------------------

    def _create_hierarchy(self):
        Partner = self.env['res.partner']
        self.root = Partner.create({'name': "Root", 'is_company': True})
        north, south = Partner.create([
            {'name': name, 'parent_id': self.root.id, 'is_company': True} for name in ("North", "South")
        ])
        city = Partner.create({'name': "City", 'parent_id': north.id, 'is_company': True})
        for partner, parent in zip(self.partners, (city, north, south, city, self.env['res.partner'], south), strict=True):
            partner.parent_id = parent

    def print_hierarchy(self, **group):
        return self.render([{'field': 'parent_id', 'hierarchical': True, **group}], {
            ('group_header', 'g1'): (12, [self.group_name, self.summary()]),
            'detail': (12, [self.element('f', 'field', field='name', width=200)]),
            ('group_footer', 'g1'): (12, [self.element('e', text="end {:group_name}", width=200)]),
            'report_footer': (12, [self.summary() | {'id': 't'}]),
        })

    def test_hierarchy(self):
        self._create_hierarchy()
        page = self.print_hierarchy()
        names = {partner.id: partner.display_name for partner in self.env['res.partner'].search([])}
        root, north, city, south = (
            names[self.env['res.partner'].search([('name', '=', name)]).id] for name in ("Root", "North", "City", "South")
        )
        self.assertEqual(self.texts(page), [
            # Root has no records of its own, and its total has the ones of the others only once
            root, "17", north, "12", "Bea", city, "5", "Ana", "Dora", f"end {city}", f"end {north}",
            south, "5", "Carla", "Fer", f"end {south}", f"end {root}", "None", "4", "Eva", "end None", "21",
        ])
        left = {item['text']: item['x'] for item in page['items']}
        self.assertEqual([round(left[name] - left[root]) for name in (north, city, south)], [12, 24, 12])
        # By amount, each level apart
        texts = self.texts(self.print_hierarchy(sort={'field': 'color', 'operation': 'sum'}))
        self.assertLess(texts.index(south), texts.index(north))

    def test_hierarchy_with_a_cycle(self):
        self._create_hierarchy()
        # Odoo does not allow it, but some databases have them
        city = self.env['res.partner'].search([('name', '=', "City")])
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET parent_id = %s WHERE id = %s", [city.id, self.root.id])
        self.env.invalidate_all()
        page = self.print_hierarchy()
        self.assertEqual(page['record_count'], 6)
        self.assertEqual({"Ana", "Bea", "Carla", "Dora", "Eva", "Fer"} - set(self.texts(page)), set())
        self.assertEqual(self.texts(page)[-1], "21")

    def test_wrong_hierarchies(self):
        for group, message in (
            ({'field': 'city'}, "not a relation with a hierarchy"), ({'field': 'country_id'}, "not a relation with a hierarchy"),
            ({'field': 'parent_id', 'limit': 3}, "must show all"),
            # Its parent is a contact, not another user
            ({'field': 'user_id'}, "not a relation with a hierarchy"),
        ):
            with self.subTest(group=group), self.assertRaisesRegex(ValidationError, message):
                self.render([{'hierarchical': True, **group}], {})
