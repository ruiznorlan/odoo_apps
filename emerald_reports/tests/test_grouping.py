# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import report_run


@tagged('post_install', '-at_install')
class TestGrouping(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category = cls.env['res.partner.category'].create({'name': "Emerald"})
        countries = {code: cls.env.ref(f'base.{code}') for code in ('cr', 'mx')}
        cls.partners = cls.env['res.partner'].create([
            {'name': name, 'country_id': countries[code].id if code else False, 'color': color, 'ref': ref,
             'category_id': cls.category.ids}
            for name, code, color, ref in (
                ("Ana", 'mx', 1, "x"), ("Beto", 'cr', 2, "x"), ("Carla", None, 3, False),
                ("Dora", 'cr', 4, "y"), ("Eva", 'mx', 6, "y"),
            )
        ])
        cls.domain = f"[('category_id', 'in', {cls.category.ids})]"

    def render(self, groups, sections, model='res.partner', **data):
        report = self.env['emerald.report'].create({
            'name': "Test", 'model_id': self.env['ir.model']._get_id(model),
            'definition': self.grouped_definition(groups, sections, **{'domain': self.domain, **data}),
        })
        return report.get_page()

    def field(self, name='name', element_id='f'):
        return self.element(element_id, 'field', field=name, width=200)

    def summary(self, name, operation, element_id='s', **values):
        return self.element(element_id, 'summary', field=name, operation=operation, width=200, **values)

    @property
    def group_name(self):
        return self.element('n', 'special', special='group_name', width=200)

    def test_filter_and_order(self):
        sections = {'detail': (15, [self.field()])}
        self.assertEqual(self.texts(self.render([], sections)), ["Ana", "Beto", "Carla", "Dora", "Eva"])
        self.assertEqual(
            self.texts(self.render([], sections, order=[{'field': 'color', 'direction': 'desc'}])),
            ["Eva", "Dora", "Carla", "Beto", "Ana"],
        )
        domain = f"['&', ('category_id', 'in', {self.category.ids}), ('color', '>', 3)]"
        self.assertEqual(self.texts(self.render([], sections, domain=domain)), ["Dora", "Eva"])
        # Relative dates are text, not expressions
        for operator, names in (('>=', ["Ana", "Beto", "Carla", "Dora", "Eva"]), ('<', [])):
            domain = f"[('category_id', 'in', {self.category.ids}), ('create_date', '{operator}', 'today -1m')]"
            self.assertEqual(sorted(self.texts(self.render([], sections, domain=domain))), names)

    def test_groups_with_summaries(self):
        page = self.render([{'field': 'country_id'}], {
            ('group_header', 'g1'): (15, [self.group_name]),
            'detail': (15, [self.field()]),
            ('group_footer', 'g1'): (15, [self.summary('color', 'sum')]),
            'report_footer': (15, [self.summary('color', 'sum', 'total')]),
        })
        self.assertEqual(self.texts(page), [
            "Costa Rica", "Beto", "Dora", "6",
            "Mexico", "Ana", "Eva", "7",
            # Without a value, always at the end
            "None", "Carla", "3",
            "16",
        ])

    def test_descending_groups(self):
        page = self.render([{'field': 'country_id', 'direction': 'desc'}], {
            ('group_header', 'g1'): (15, [self.group_name]), 'detail': (15, [self.field()]),
        })
        self.assertEqual(
            self.texts(page), ["Mexico", "Ana", "Eva", "Costa Rica", "Beto", "Dora", "None", "Carla"],
        )

    def test_nested_groups(self):
        page = self.render([{'field': 'ref'}, {'field': 'country_id.code'}], {
            ('group_header', 'g1'): (15, [self.group_name]),
            ('group_header', 'g2'): (15, [{**self.group_name, 'id': 'n2'}]),
            'detail': (15, [self.field()]),
            ('group_footer', 'g1'): (15, [self.summary('name', 'count')]),
        })
        self.assertEqual(self.texts(page), [
            "x", "CR", "Beto", "MX", "Ana", "2",
            "y", "CR", "Dora", "MX", "Eva", "2",
            "None", "None", "Carla", "1",
        ])

    def test_groups_with_the_same_name(self):
        parents = self.env['res.partner'].create([{'name': "Juan Mora"}, {'name': "Juan Mora"}])
        for index, partner in enumerate(self.partners[:4]):
            partner.write({'parent_id': parents[index % 2].id, 'color': 10})
        texts = ["Peña", "Pena", "Peña", "PENA", "Pena"]
        for partner, text in zip(self.partners, texts, strict=True):
            partner.ref = text
        for direction in ('asc', 'desc'):
            with self.subTest(direction=direction):
                sections = {('group_footer', 'g1'): (15, [self.summary('color', 'sum')])}
                page = self.render([{'field': 'parent_id', 'direction': direction}], sections)
                self.assertEqual(self.texts(page), ["20", "20", "6"])
                sections = {('group_footer', 'g1'): (15, [self.summary('name', 'count')])}
                page = self.render([{'field': 'ref', 'direction': direction}], sections)
                self.assertCountEqual(self.texts(page), ["2", "2", "1"])

    def test_stable_order(self):
        self.patch(type(self.env['res.partner']), '_order', 'active')
        sections = {'detail': (15, [self.field()])}
        names = self.texts(self.render([], sections))
        self.partners[0].ref = "updated"
        self.partners[0].flush_recordset()
        self.assertEqual(self.texts(self.render([], sections)), names)

    def test_filter_with_a_wrong_value(self):
        with self.assertRaises(UserError), mute_logger('odoo.sql_db'):
            self.render([], {'detail': (15, [self.field()])}, domain="[('id', '=', 'a')]")

    def test_operations(self):
        page = self.render([], {'report_footer': (80, [
            self.summary('color', operation, f's{y}', y=y)
            for y, operation in ((0, 'sum'), (15, 'average'), (30, 'minimum'), (45, 'maximum'))
        ] + [self.summary('ref', 'count', 'c', y=60)])})
        # Empty values are not counted
        self.assertEqual(self.texts(page), ["16", "3.20", "1", "6", "4"])

    def test_summaries_match_odoo(self):
        [(total, count)] = self.env['res.partner']._read_group(
            [('category_id', 'in', self.category.ids)], [], ['color:sum', '__count'],
        )
        page = self.render([], {'report_footer': (40, [
            self.summary('color', 'sum'), self.summary('name', 'count', 'c', y=20),
        ])})
        self.assertEqual(self.texts(page), [str(total), str(count)])

    def test_summary_without_records(self):
        page = self.render([], {'report_footer': (80, [
            self.summary('color', 'sum'), self.summary('color', 'maximum', 'm', y=20),
            self.summary('name', 'count', 'c', y=40),
        ])}, domain="[('id', '=', 0)]")
        self.assertEqual(self.texts(page), ["0", "0"])

    def test_dates_by_interval(self):
        self.env.user.tz = 'America/Costa_Rica'
        # The first one is still in February in Costa Rica
        for partner, date in zip(self.partners, (
            '2026-03-01 03:00:00', '2026-03-01 12:00:00', '2026-03-31 12:00:00', '2025-12-31 12:00:00', '2026-02-02 12:00:00',
        ), strict=True):
            self.env.cr.execute("UPDATE res_partner SET create_date = %s WHERE id = %s", [date, partner.id])
        self.partners.invalidate_recordset()
        expected = {
            'month': ["December 2025", "Dora", "February 2026", "Ana", "Eva", "March 2026", "Beto", "Carla"],
            'quarter': ["Q4 2025", "Dora", "Q1 2026", "Ana", "Beto", "Carla", "Eva"],
            'year': ["2025", "Dora", "2026", "Ana", "Beto", "Carla", "Eva"],
        }
        for interval, texts in expected.items():
            with self.subTest(interval=interval):
                page = self.render([{'field': 'create_date', 'interval': interval}], {
                    ('group_header', 'g1'): (15, [self.group_name]), 'detail': (15, [self.field()]),
                })
                self.assertEqual(self.texts(page), texts)

    def test_weeks_begin_as_in_the_language(self):
        self.env.user.tz = 'UTC'
        for partner, date in zip(self.partners, ('2026-01-03', '2026-01-04', '2026-01-05', '2026-01-05', '2026-01-05'), strict=True):
            self.env.cr.execute("UPDATE res_partner SET create_date = %s WHERE id = %s", [f'{date} 12:00:00', partner.id])
        self.partners.invalidate_recordset()
        lang = self.env['res.lang']._lang_get(self.env.user.lang)
        for week_start, counts in (('7', ["1", "4"]), ('1', ["2", "3"])):
            lang.week_start = week_start
            with self.subTest(week_start=week_start):
                page = self.render([{'field': 'create_date', 'interval': 'week'}], {
                    ('group_footer', 'g1'): (15, [self.summary('name', 'count')]),
                })
                self.assertEqual(self.texts(page), counts)

    def _create_amounts(self):
        """ Use the credit limits of two companies with different currencies as amounts. """
        usd, crc = self.env['res.currency'].with_context(active_test=False).search(
            [('name', 'in', ('USD', 'CRC'))], order='name desc',
        )
        crc.write({'active': True, 'symbol': '₡', 'position': 'before'})
        return usd, crc

    def test_currencies_are_never_added_up(self):
        usd, crc = self._create_amounts()
        amounts = iter([(100, usd), (50, crc), (25.5, usd), (1000, crc), (0, self.env['res.currency'])])
        values = {partner.id: next(amounts) for partner in self.partners}
        source_class = 'odoo.addons.emerald_reports.engine.datasource.DataSource'
        original_type = self.env['res.partner']._fields['color']
        self.assertEqual(original_type.type, 'integer')

        def read(source, record, path):
            if path == 'color':
                amount, currency = values[record.id]
                return amount, currency.id
            return original_read(source, record, path)

        from odoo.addons.emerald_reports.engine.datasource import DataSource  # noqa: PLC0415
        original_read, original_get_type, original_format = DataSource.read, DataSource.get_type, DataSource.format
        self.patch(DataSource, 'read', read)
        self.patch(DataSource, 'get_type', lambda source, path: 'monetary' if path == 'color' else original_get_type(source, path))
        self.patch(DataSource, 'format', lambda source, path, value, options=None: (
            f'{source.env["res.currency"].browse(value[1]).name} {value[0]:.2f}'
            if path == 'color' else original_format(source, path, value, options)
        ))
        page = self.render([], {
            'report_footer': (30, [
                self.summary('color', 'sum', height=12), self.element('below', text="Below", y=15),
            ]),
        })
        self.assertTrue(source_class)
        self.assertEqual(set(self.texts(page)), {"USD 125.50", "CRC 1050.00", "Below"})
        lines = {item['text']: item['y'] for item in page['items']}
        # Both totals are visible: the section grows and what is below moves down
        self.assertLess(max(lines["USD 125.50"], lines["CRC 1050.00"]), lines["Below"])

    def test_text_that_grows(self):
        self.partners[0].ref = "one two three four five six seven eight nine ten"
        element = self.element('r', 'field', field='ref', width=60)
        sections = {'detail': (14, [element, self.element('n', 'field', field='name', x=100)])}
        page = self.render([], sections)
        self.assertTrue(any(text.endswith('…') for text in self.texts(page)))
        element['can_grow'] = True
        page = self.render([], sections)
        texts = self.texts(page)
        self.assertEqual(" ".join(texts).count('…'), 0)
        self.assertIn("ten", " ".join(texts))
        y = {item['text']: item['y'] for item in page['items']}
        self.assertGreater(y["Beto"] - y["Ana"], 28)
        self.assertAlmostEqual(y["Dora"] - y["Carla"], 14, places=1)

    def test_suppress_blank_section(self):
        page = self.render([], {'detail': (15, [self.element('r', 'field', field='ref')], {'suppress_blank': True}),
                                'report_footer': (15, [self.element('e', text="End")])})
        items = {item['text']: item['y'] for item in page['items']}
        self.assertEqual(self.texts(page), ["x", "x", "y", "y", "End"])
        self.assertAlmostEqual(items["End"] - items["y"], 15, places=1)

    def test_page_and_record_numbers_are_not_blank(self):
        page = self.render([], {
            'detail': (15, [self.element('r', 'special', special='record_number')], {'suppress_blank': True}),
            'report_footer': (15, [self.element('p', 'special', special='page_n_of_m')], {'suppress_blank': True}),
        })
        self.assertEqual(self.texts(page), ["1", "2", "3", "4", "5", "Page 1 of 1"])

    def test_stacked_texts_that_grow(self):
        self.partners[0].ref = "word " * 1500
        page = self.render([], {'detail': (30, [
            self.element(name, 'field', field='ref', y=y, can_grow=True) for name, y in (('a', 0), ('b', 15))
        ])})
        self.assertGreater(page['page_count'], 1)

    def test_repeated_header_that_grows(self):
        self.partners.write({'country_id': False})
        self.partners[2].ref = "one two three four five six seven eight nine ten"
        definition = self.grouped_definition([{'field': 'country_id', 'repeat_header': True}], {
            ('group_header', 'g1'): (15, [self.element('r', 'field', field='ref', width=40, can_grow=True)]),
            'detail': (300, [self.field()]),
        }, domain=self.domain, order=[{'field': 'name'}])
        report = self.env['emerald.report'].create({
            'name': "Test", 'model_id': self.env['ir.model']._get_id('res.partner'), 'definition': definition,
        })
        # The header of the group, not one with the values of the first record of the page
        self.assertEqual(self.texts(report.get_page(2)), ["x", "Carla", "Dora"])

    def test_objects_per_page(self):
        elements = [self.element(f'e{index}', text="x", width=5, height=5) for index in range(400)]
        self.patch(report_run, 'MAX_OBJECTS_PER_PAGE', 1000)
        with self.assertRaises(UserError):
            self.render([{'field': 'name'}], {('group_header', 'g1'): (5, elements)})

    def test_backgrounds(self):
        page = self.render([], {'detail': (
            15, [], {'background': '#aabbcc', 'alternate_background': '#DDEEFF'},
        )})
        self.assertEqual([item['color'] for item in page['items']], ['#AABBCC', '#DDEEFF', '#AABBCC', '#DDEEFF', '#AABBCC'])

    def test_group_field_the_user_cannot_read(self):
        from odoo.exceptions import AccessError  # noqa: PLC0415
        self.patch(self.env['res.partner']._fields['ref'], 'groups', 'base.group_system')
        for groups, sections, data in (
            ([{'field': 'ref'}], {}, {}),
            ([], {'report_footer': (15, [self.summary('ref', 'count')])}, {}),
            ([], {'detail': (15, [self.field()])}, {'domain': "[('ref', '=', 'x')]"}),
            ([], {'detail': (15, [self.field()])}, {'order': [{'field': 'ref'}]}),
        ):
            report = self.env['emerald.report'].create({
                'name': "x", 'model_id': self.env['ir.model']._get_id('res.partner'),
                'definition': self.grouped_definition(groups, sections, **data),
            })
            self.env.invalidate_all()
            with self.subTest(groups=groups, data=data), self.assertRaises(AccessError):
                report.with_user(self.report_user).get_page()
