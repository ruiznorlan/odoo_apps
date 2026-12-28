# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from .common import EmeraldReportsCommon


@tagged('post_install', '-at_install')
class TestDesigner(HttpCase, EmeraldReportsCommon):

    def test_designer_tour(self):
        self.env['res.partner'].create({'name': "AAA Emerald Customer"})
        self.start_tour('/odoo/emerald-reports', 'emerald_reports_designer', login='emerald_designer')
        report = self.env['emerald.report'].search([('name', '=', "Tour Report")])
        sections = {section['type']: section for section in report.definition['sections']}
        self.assertEqual(
            [element.get('field') for element in sections['detail']['elements']], ['name', 'country_id.code'],
        )
        # Each field got its title above
        self.assertEqual(len(sections['page_header']['elements']), 2)
        self.assertEqual(
            [element['x'] for element in sections['detail']['elements']],
            [element['x'] for element in sections['page_header']['elements']],
        )
        self.assertEqual([element['text'] for element in sections['report_footer']['elements']], ["The end"])
        self.assertTrue(sections['report_footer']['elements'][0]['style']['bold'])

    def test_preview_error_tour(self):
        report = self.create_report(detail=(1500, []))
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_preview_error', login='emerald_designer',
        )
        self.assertEqual(report.definition['sections'][2]['height'], 1500)
