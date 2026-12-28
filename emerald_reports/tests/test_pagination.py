# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine.pagination import paginate


@tagged('post_install', '-at_install')
class TestPagination(EmeraldReportsCommon):

    def paginate(self, record_count, height=100, rh=0, ph=10, d=10, rf=0, pf=10):
        plans = paginate(self.env, {
            'report_header': rh, 'page_header': ph, 'detail': d, 'report_footer': rf, 'page_footer': pf,
        }, height, record_count)
        self.assertEqual([plan.number for plan in plans], list(range(1, len(plans) + 1)))
        self.assertEqual([p.number for p in plans if p.has_report_header], [1])
        self.assertEqual([p.number for p in plans if p.has_report_footer], [len(plans)])
        return [(plan.start, plan.end) for plan in plans]

    def test_no_records(self):
        self.assertEqual(self.paginate(0), [(0, 0)])

    def test_exact_page(self):
        self.assertEqual(self.paginate(8), [(0, 8)])
        self.assertEqual(self.paginate(9), [(0, 8), (8, 9)])

    def test_report_header_takes_room_on_first_page_only(self):
        self.assertEqual(self.paginate(20, rh=30), [(0, 5), (5, 13), (13, 20)])

    def test_report_header_fills_first_page(self):
        self.assertEqual(self.paginate(3, rh=75), [(0, 0), (0, 3)])

    def test_report_footer_moves_to_a_new_page(self):
        self.assertEqual(self.paginate(8, rf=5), [(0, 8), (8, 8)])
        self.assertEqual(self.paginate(7, rf=10), [(0, 7)])

    def test_details_without_height_are_not_printed(self):
        self.assertEqual(self.paginate(50, d=0), [(0, 0)])

    def test_rounded_heights_do_not_lose_a_record(self):
        # 3 * 0.1 > 0.3 with floating point numbers
        self.assertEqual(self.paginate(3, height=0.3, ph=0, pf=0, d=0.1), [(0, 3)])

    def test_sections_taller_than_the_page(self):
        for heights in ({'d': 81}, {'rh': 81}, {'rf': 81}, {'ph': 60, 'pf': 60, 'd': 0}):
            with self.subTest(heights=heights), self.assertRaises(UserError):
                self.paginate(1, **heights)
