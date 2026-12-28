# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import ReportRun, normalize_definition

CODES = {
    'report_header': 'RH', 'group_header': 'GH', 'detail': 'D', 'group_footer': 'GF', 'report_footer': 'RF',
}


@tagged('post_install', '-at_install')
class TestPagination(EmeraldReportsCommon):
    """ The body of the page is 100 points high: letter without margins, less the page header and footer. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.partner.industry'].search([]).active = False

    def paginate(self, names, groups=(), page_height=100, **sections):
        """ Return the pages as text. ``names`` are the records; the group is their first letter. """
        self.env['res.partner.industry'].search([]).active = False
        self.env['res.partner.industry'].create([
            {'name': f'{number:03}', 'full_name': name} for number, name in enumerate(names)
        ])
        definition = self.grouped_definition(groups, {
            'page_header': ((792 - page_height) / 2, []), 'page_footer': ((792 - page_height) / 2, []),
            **{
                (key[:-3], key[-2:]) if key.startswith('group') else key:
                (value, []) if isinstance(value, (int, float)) else (value[0], [], value[1])
                for key, value in sections.items()
            },
        })
        definition['page'].update(margin_top=0, margin_bottom=0)
        run = ReportRun(self.env, "x", 'res.partner.industry', normalize_definition(self.env, definition), 1000)
        self.assertEqual([page.number for page in run.pages], list(range(1, run.page_count + 1)))
        self.assertEqual(len(list(run.iter_pages())), run.page_count)
        for page in run.pages:
            self.assertLessEqual(sum(block.height for block in page.blocks), page_height + 0.01)
        return [' '.join(self._block_code(block) for block in page.blocks) for page in run.pages]

    def _block_code(self, block):
        section_type = block.section['type']
        code = CODES[section_type]
        if section_type == 'detail':
            return f'{block.record}'
        return f'{code}{block.group.level + 1}{block.group.name}' if section_type.startswith('group') else code

    def test_no_records(self):
        self.assertEqual(self.paginate([], detail=10), [''])
        self.assertEqual(self.paginate([], report_header=10, detail=10, report_footer=10), ['RH RF'])
        self.assertEqual(
            self.paginate([], [{'field': 'full_name'}], group_header_g1=10, detail=10, report_footer=10), ['RF'],
        )

    def test_exact_page(self):
        self.assertEqual(self.paginate('aaa', detail=50), ['0 1', '2'])
        self.assertEqual(self.paginate('aa', detail=50), ['0 1'])

    def test_report_header_and_footer(self):
        self.assertEqual(self.paginate('aaa', report_header=60, detail=40, report_footer=30), ['RH 0', '1 2', 'RF'])
        self.assertEqual(self.paginate('a', report_header=100, detail=40), ['RH', '0'])

    def test_rounded_heights_do_not_lose_a_record(self):
        self.assertEqual(self.paginate('aaa', page_height=0.3, detail=0.1), ['0 1 2'])

    def test_sections_taller_than_the_page(self):
        for sections in ({'detail': 101}, {'report_header': 101}, {'report_footer': 101}):
            with self.subTest(sections=sections), self.assertRaises(UserError):
                self.paginate('a', **sections)
        with self.assertRaises(UserError):
            self.paginate('a', page_height=-10, detail=1)

    def test_groups(self):
        self.assertEqual(
            self.paginate('aab', [{'field': 'full_name'}], group_header_g1=10, detail=10, group_footer_g1=10, report_footer=10),
            ['GH1a 0 1 GF1a GH1b 2 GF1b RF'],
        )

    def test_nested_groups(self):
        self.assertEqual(
            self.paginate(
                'aab', [{'field': 'full_name'}, {'field': 'active'}],
                group_header_g1=5, group_header_g2=5, detail=5, group_footer_g2=5, group_footer_g1=5,
            ),
            ['GH1a GH2Yes 0 1 GF2Yes GF1a GH1b GH2Yes 2 GF2Yes GF1b'],
        )

    def test_group_header_is_not_left_alone(self):
        # The header fits on the first page, but not with its first record
        self.assertEqual(
            self.paginate('aab', [{'field': 'full_name'}], group_header_g1=20, detail=30),
            ['GH1a 0 1', 'GH1b 2'],
        )

    def test_keep_group_together(self):
        sections = {'group_header_g1': 10, 'detail': 20}
        self.assertEqual(
            self.paginate('aabbb', [{'field': 'full_name'}], **sections), ['GH1a 0 1 GH1b 2 3', '4'],
        )
        self.assertEqual(
            self.paginate('aabbb', [{'field': 'full_name', 'keep_together': True}], **sections),
            ['GH1a 0 1', 'GH1b 2 3 4'],
        )
        # A group taller than a page is split as usual
        self.assertEqual(
            self.paginate('abbbbbb', [{'field': 'full_name', 'keep_together': True}], **sections),
            ['GH1a 0 GH1b 1 2 3', '4 5 6'],
        )

        # Also when its footer is not printed
        self.assertEqual(
            self.paginate(
                'aaabbbccccc', [{'field': 'full_name', 'keep_together': True}], group_header_g1=10, detail=20,
            ),
            ['GH1a 0 1 2', 'GH1b 3 4 5 GH1c 6', '7 8 9 10'],
        )

    def test_keep_inner_group_together(self):
        groups = [{'field': 'full_name'}, {'field': 'active', 'keep_together': True}]
        sections = {'group_header_g1': 10, 'group_header_g2': 10, 'detail': 12, 'group_footer_g2': 6}
        # The outer header goes with the inner group
        self.assertEqual(
            self.paginate('aabbb', groups, **sections),
            ['GH1a GH2Yes 0 1 GF2Yes', 'GH1b GH2Yes 2 3 4 GF2Yes'],
        )
        # The inner group would not fit below the repeated header: a new page is useless
        groups[0]['repeat_header'] = True
        self.assertEqual(
            self.paginate('aaaaaaa', groups, **sections, report_header=10),
            ['RH GH1a GH2Yes 0 1 2 3 4', 'GH1a 5 6 GF2Yes'],
        )

    def test_outer_header_is_not_left_alone(self):
        # The inner group fits on a page, but not below the outer header
        groups = [{'field': 'full_name'}, {'field': 'active', 'keep_together': True}]
        self.assertEqual(
            self.paginate('aaaa', groups, group_header_g1=10, group_header_g2=10, detail=22),
            ['GH1a GH2Yes 0 1 2', '3'],
        )

    def test_headers_of_finished_groups_are_not_repeated(self):
        group = {'field': 'full_name', 'repeat_header': True}
        self.assertEqual(
            self.paginate('aa', [group], group_header_g1=20, detail=40, report_footer=(10, {'new_page_before': True})),
            ['GH1a 0 1', 'RF'],
        )
        self.assertEqual(
            self.paginate(
                'aa', [group, {'field': 'active', 'repeat_header': True}],
                group_header_g1=10, group_header_g2=10, detail=40, group_footer_g1=10,
            ),
            ['GH1a GH2Yes 0 1', 'GH1a GF1a'],
        )

    def test_repeat_group_header(self):
        self.assertEqual(
            self.paginate('aaaaab', [{'field': 'full_name', 'repeat_header': True}], group_header_g1=20, detail=40),
            ['GH1a 0 1', 'GH1a 2 3', 'GH1a 4', 'GH1b 5'],
        )
        # Not printed twice when a group begins at the top of the page
        self.assertEqual(
            self.paginate(
                'aab', [{'field': 'active', 'repeat_header': True}, {'field': 'full_name', 'repeat_header': True}],
                group_header_g1=10, group_header_g2=10, detail=40,
            ),
            ['GH1Yes GH2a 0 1', 'GH1Yes GH2b 2'],
        )

    def test_new_page(self):
        self.assertEqual(self.paginate('aa', detail=(10, {'new_page_after': True}), report_footer=10), ['0', '1 RF'])
        self.assertEqual(self.paginate('a', report_header=(10, {'new_page_after': True}), detail=10), ['RH', '0'])
        self.assertEqual(
            self.paginate('ab', [{'field': 'full_name'}], group_header_g1=(10, {'new_page_before': True}), detail=10),
            ['GH1a 0', 'GH1b 1'],
        )

    def test_hidden_section(self):
        self.assertEqual(
            self.paginate(
                'aab', [{'field': 'full_name'}], detail=(10, {'hidden': True}), group_footer_g1=10, report_footer=10,
            ),
            ['GF1a GF1b RF'],
        )
