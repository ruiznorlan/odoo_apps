# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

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

    def test_interrupted(self):
        """ A report that the server stops does not block the ones of the others. """
        self.run_job()
        jobs = self.env['emerald.report.job']
        for state in ('running', 'pending'):
            job = jobs.search([], limit=1).copy({'state': state, 'file': False})
            jobs += job
        with self.mock_mail_gateway(), patch.object(self.env.registry['ir.cron'], '_commit_progress', lambda *args, **kwargs: 1):
            jobs._cron_run()
        self.assertEqual(jobs.mapped('state'), ['failed', 'done'])
        self.assertIn("too long", jobs[0].error)

    def test_main_company(self):
        """ The active company is the one of the report, whatever its order is. """
        first, second = self.env['res.company'].create([{'name': "AAA"}, {'name': "ZZZ"}])
        self.report_user.company_ids += first + second
        self.report.definition = self.definition(detail=(12, [self.element('c', 'special', special='company_name')]))
        report = self.report.with_user(self.report_user).with_context(allowed_company_ids=[second.id, first.id])
        report.action_run_in_background('html')
        job = self.env['emerald.report.job'].search([], limit=1)
        with self.mock_mail_gateway():
            job._run()
        content = job.file.content.decode()
        self.assertIn("ZZZ", content)
        self.assertNotIn("AAA", content)
