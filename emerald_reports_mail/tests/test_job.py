# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import EmeraldReportsMailCommon


@tagged('post_install', '-at_install')
class TestJob(EmeraldReportsMailCommon):

    def run_job(self, file_format='csv', parameters=None):
        self.report.with_user(self.report_user).action_run_in_background(file_format, parameters)
        job = self.env['emerald.report.job'].search([], limit=1)
        with self.mock_mail_gateway():
            job._run()
        return job

    def get_notification(self):
        return self.env['mail.message'].search([('partner_ids', 'in', self.report_user.partner_id.ids)], limit=1)

    def test_run(self):
        job = self.run_job(parameters={'person': "bea"})
        self.assertEqual((job.state, job.file_name, job.user_id), ('done', f"{self.report.name}.csv", self.report_user))
        content = job.file.content.decode()
        self.assertIn("Bea", content)
        self.assertNotIn("Ana", content)
        self.assertIn(f'/web/content/emerald.report.job/{job.id}/file', self.get_notification().body)

    def test_run_with_the_access_of_the_user(self):
        job = self.run_job()
        self.assertIn("Ana", job.file.content.decode())
        # From now on, the user cannot read one of them
        self.env['ir.access'].create({
            'name': "Without Ana", 'model_id': self.env['ir.model']._get_id('res.partner'), 'operation': 'r',
            'domain': "[('name', '!=', 'Ana')]",
        })
        self.assertNotIn("Ana", self.run_job().file.content.decode())

    @mute_logger('odoo.addons.emerald_reports_mail.models.emerald_report_job')
    def test_errors(self):
        self.report.with_user(self.report_user).action_run_in_background('pdf')
        job = self.env['emerald.report.job'].search([], limit=1)
        self.report_user.active = False
        with self.mock_mail_gateway():
            job._run()
        self.assertEqual(job.state, 'failed')
        self.assertIn("archived", job.error)
        self.assertFalse(job.file)

    def test_wrong_requests(self):
        report = self.report.with_user(self.report_user)
        with self.assertRaises(UserError):
            report.action_run_in_background('exe')
        with self.assertRaises(UserError):
            report.action_run_in_background('pdf', {'person': 3})
        with self.assertRaises(AccessError):
            self.report.with_user(self.internal_user).action_run_in_background('pdf')

    def test_access(self):
        job = self.run_job()
        self.assertEqual(self.env['emerald.report.job'].with_user(self.report_user).search([]), job)
        with self.assertRaises(AccessError):
            job.with_user(self.designer).read(['file_name'])
        with self.assertRaises(AccessError):
            job.with_user(self.report_user).write({'state': 'pending'})
