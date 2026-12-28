# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from .common import EmeraldReportsMailCommon


@tagged('post_install', '-at_install')
class TestTour(HttpCase, EmeraldReportsMailCommon):

    def test_export_actions_tour(self):
        self.start_tour(
            f'/odoo/{self.report.id}/action-emerald_reports.emerald_report_action_viewer', 'emerald_reports_mail_viewer',
            login=self.report_user.login,
        )
        job = self.env['emerald.report.job'].search([])
        self.assertEqual((job.file_format, job.parameters['person']), ('xlsx', "ana"))
        schedule = self.env['emerald.report.schedule'].search([])
        self.assertEqual((schedule.user_id, schedule.partner_ids), (self.report_user, self.partners[0]))
        self.assertEqual(schedule.parameters, {'person': "ana", 'since': 'previous_month_start'})
