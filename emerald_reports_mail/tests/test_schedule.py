# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from .common import EmeraldReportsMailCommon


@tagged('post_install', '-at_install')
class TestSchedule(EmeraldReportsMailCommon):

    def create_schedule(self, user=None, **values):
        return self.env['emerald.report.schedule'].with_user(user or self.report_user).create({
            'report_id': self.report.id, 'file_format': 'csv', 'partner_ids': self.partners.ids, **values,
        }).sudo()

    def test_send(self):
        schedule = self.create_schedule(parameters={'person': "ana"}, body="<p>Hello</p>", name="Monthly")
        with self.mock_mail_gateway(mail_unlink_sent=False):
            schedule.with_user(self.report_user).action_send_now()
        mail = self._new_mails
        self.assertEqual((mail.subject, mail.recipient_ids, mail.author_id), ("Monthly", self.partners, self.report_user.partner_id))
        self.assertEqual(mail.attachment_ids.name, f"{self.report.name}.csv")
        content = mail.attachment_ids.raw.content.decode()
        self.assertIn("Ana", content)
        self.assertNotIn("Bea", content)
        self.assertEqual(len(self._mails), 2)
        self.assertFalse(schedule.has_failed)
        self.assertTrue(schedule.last_date)

    def test_dates(self):
        self.report_user.tz = 'America/New_York'
        with freeze_time('2026-01-10'):
            schedule = self.create_schedule(start_date='2026-01-31 14:00:00', interval_type='months')
            self.assertEqual(schedule.nextcall, datetime(2026, 1, 31, 14))
        for now, expected in (
            ('2026-01-31 14:00:00', datetime(2026, 2, 28, 14)),
            # At nine in the morning, also in summer, and again the 31st
            ('2026-02-28 14:00:00', datetime(2026, 3, 31, 13)),
            # Without the ones that the server has missed
            ('2027-05-05 00:00:00', datetime(2027, 5, 31, 13)),
        ):
            with self.subTest(now=now):
                self.assertEqual(schedule._get_next_date(datetime.fromisoformat(now)), expected)
        schedule.write({'interval_type': 'days', 'interval_number': 10})
        self.assertEqual(schedule._get_next_date(datetime(2026, 2, 10, 13, 59)), datetime(2026, 2, 10, 14))

    def test_cron(self):
        with freeze_time('2026-01-10'):
            schedule = self.create_schedule(start_date='2026-01-31 14:00:00')
        with freeze_time('2026-01-31 14:05:00'), self.mock_mail_gateway():
            due = self.env['emerald.report.schedule'].search([('nextcall', '<=', datetime.now())])
            self.assertEqual(due, schedule)
            due._send()
        self.assertEqual(len(self._new_mails), 1)
        self.assertEqual(schedule.nextcall, datetime(2026, 2, 28, 14))

    def test_without_records(self):
        schedule = self.create_schedule(parameters={'person': "nobody"})
        with self.mock_mail_gateway():
            schedule._send()
        self.assertFalse(self._new_mails)
        self.assertIn("no records", schedule.last_result)
        schedule.send_empty = True
        with self.mock_mail_gateway():
            schedule._send()
        self.assertEqual(len(self._new_mails), 1)

    def test_only_with_alerts(self):
        with self.assertRaisesRegex(ValidationError, "no alerts"):
            self.create_schedule(only_alerts=True)
        self.report.definition = {**self.report.definition, 'alerts': [
            {'name': "Look <b>", 'condition': '{name} = "nobody"', 'message': "It is {name}"},
        ]}
        schedule = self.create_schedule(only_alerts=True, body="<p>Hello</p>")
        with self.mock_mail_gateway():
            schedule._send()
        self.assertFalse(self._new_mails)
        self.assertIn("no record meets the alerts", schedule.last_result)
        self.assertFalse(schedule.has_failed)
        self.report.definition = {**self.report.definition, 'alerts': [
            {'name': "Look <b>", 'condition': '{name} = "Ana"', 'message': "It is {name}"},
        ]}
        schedule.action_approve_report()
        with self.mock_mail_gateway(mail_unlink_sent=False):
            schedule._send()
        self.assertEqual(len(self._new_mails), 1)
        self.assertIn("<strong>Look &lt;b&gt;</strong> (1): It is Ana", self._new_mails.body_html)
        self.assertIn("<p>Hello</p>", self._new_mails.body_html)

    @mute_logger('odoo.addons.emerald_reports_mail.models.emerald_report_schedule')
    def test_the_user_loses_the_access(self):
        schedule = self.create_schedule()
        self.report_user.group_ids -= self.env.ref('emerald_reports.emerald_reports_group_user')
        with self.mock_mail_gateway():
            schedule._send()
        # Only the notification to the user
        self.assertFalse(self._new_mails.filtered('attachment_ids'))
        self.assertTrue(schedule.has_failed)
        self.assertTrue(schedule.nextcall)
        self.assertTrue(self.env['mail.message'].search([('partner_ids', 'in', self.report_user.partner_id.ids), ('subject', 'ilike', "could not be sent")]))

    @mute_logger('odoo.addons.emerald_reports_mail.models.emerald_report_schedule')
    def test_recipient_without_email(self):
        schedule = self.create_schedule()
        self.partners[0].email = False
        with self.mock_mail_gateway():
            schedule._send()
        self.assertFalse(self._new_mails.filtered('attachment_ids'))
        self.assertIn("Ana", schedule.last_result)

    def test_other_users(self):
        """ Nobody sends what others can read, except the administrators. """
        with self.assertRaises(AccessError):
            self.create_schedule(user_id=self.designer.id)
        schedule = self.create_schedule()
        with self.assertRaises(AccessError):
            schedule.with_user(self.report_user).user_id = self.designer
        with self.assertRaises(AccessError):
            schedule.with_user(self.designer).read(['name'])
        schedule = self.create_schedule(
            self.env.ref('base.user_admin'), user_id=self.report_user.id, company_ids=self.report_user.company_ids.ids,
        )
        self.assertEqual(schedule.user_id, self.report_user)

    def test_companies(self):
        company = self.env['res.company'].create({'name': "Not allowed"})
        with self.assertRaises(AccessError):
            self.create_schedule(company_ids=company.ids)
        # Neither when they are chosen by an administrator
        with self.assertRaisesRegex(UserError, "Not allowed"):
            self.create_schedule(self.env.ref('base.user_root'), user_id=self.report_user.id, company_ids=company.ids)

    def test_wrong_schedules(self):
        for values, error in (
            ({'parameters': {'person': 3}}, UserError), ({'partner_ids': []}, ValidationError),
        ):
            with self.subTest(values=values), self.assertRaises(error):
                self.create_schedule(**values)

    def test_action_schedule(self):
        report = self.report.with_user(self.report_user)
        since = report.get_parameters()[1]['value']
        action = report.action_schedule({'person': "ana", 'since': since, 'other': 1})
        # The relative date is not fixed
        self.assertEqual(action['context']['default_parameters'], {'person': "ana"})
        action = report.action_schedule({'person': None, 'since': '2020-01-01'})
        self.assertEqual(action['context']['default_parameters'], {'since': '2020-01-01'})

    @mute_logger('odoo.addons.emerald_reports_mail.models.emerald_report_schedule')
    def test_changed_report(self):
        """ Whoever designs the report cannot receive with it what only the user of the schedule can read. """
        admin = self.env.ref('base.user_admin')
        schedule = self.create_schedule(admin)
        self.designer.partner_id.email = 'designer@example.com'
        schedule.partner_ids = self.designer.partner_id
        report = self.report.with_user(self.designer)
        report.name = "Another name"
        self.assertFalse(schedule.is_outdated)
        report.write({
            'model_id': self.env['ir.model']._get_id('ir.config_parameter'),
            'definition': self.definition(detail=(12, [self.element('v', 'field', field='value')])),
        })
        self.assertTrue(schedule.is_outdated)
        with self.mock_mail_gateway():
            schedule._send()
        self.assertFalse(self._new_mails.filtered('attachment_ids'))
        self.assertIn("has changed", schedule.last_result)
        # Neither if its user later changes something else
        self.report.with_user(admin).definition = self.definition(detail=(20, [self.element('v', 'field', field='value')]))
        self.assertTrue(schedule.is_outdated)
        with self.assertRaises(AccessError):
            schedule.with_user(self.designer).action_approve_report()
        schedule.with_user(admin).write({'approved_report': self.report._get_fingerprint()})
        self.assertTrue(schedule.is_outdated)
        schedule.with_user(admin).action_approve_report()
        self.assertFalse(schedule.is_outdated or schedule.has_failed)
        self.report.with_user(admin).definition = self.definition(detail=(30, [self.element('v', 'field', field='value')]))
        self.assertFalse(schedule.is_outdated)

    def test_changed_subreport(self):
        """ What a subreport prints also needs to be confirmed. """
        admin = self.env.ref('base.user_admin')
        subreport = self.create_report(detail=(12, [self.element('n', 'field', field='name')]))
        self.report.definition = self.definition(detail=(12, [self.element('s', 'subreport', report_id=subreport.id, links=[])]))
        schedule = self.create_schedule(admin)
        self.assertFalse(schedule.is_outdated)
        subreport.with_user(self.designer).definition = self.definition(detail=(12, [self.element('n', 'field', field='email')]))
        schedule.invalidate_recordset()
        self.assertTrue(schedule.is_outdated)

    def test_unarchive(self):
        with freeze_time('2026-01-10'):
            schedule = self.create_schedule(start_date='2026-01-31 14:00:00')
            schedule.active = False
        with freeze_time('2026-06-15'):
            schedule.active = True
            self.assertEqual(schedule.nextcall, datetime(2026, 6, 30, 14))

    @mute_logger('odoo.addons.emerald_reports_mail.models.emerald_report_schedule')
    def test_recipients(self):
        with self.assertRaises(ValidationError):
            self.env['emerald.report.schedule'].with_user(self.report_user).create({'report_id': self.report.id})
        partner = self.env['res.partner'].create({'name': "Zoe", 'email': 'zoe@example.com'})
        schedule = self.create_schedule(partner_ids=partner.ids)
        partner.active = False
        schedule.invalidate_recordset(['partner_ids'])
        with self.mock_mail_gateway():
            schedule._send()
        self.assertIn("no recipients", schedule.last_result)
        self.env['ir.access'].create({
            'name': "Without Ana", 'model_id': self.env['ir.model']._get_id('res.partner'), 'operation': 'r',
            'domain': "[('name', '!=', 'Ana')]",
        })
        with self.assertRaises(AccessError):
            self.create_schedule()

    def test_attachment_is_deleted(self):
        schedule = self.create_schedule()
        with self.mock_mail_gateway(mail_unlink_sent=True):
            schedule._send()
        self.assertFalse(self.env['ir.attachment'].search([('name', '=', f"{self.report.name}.csv")]))
        self.assertFalse(schedule.mail_failure)

    def test_mail_failure(self):
        schedule = self.create_schedule()
        schedule.last_mail_id = self.env['mail.mail'].create({'state': 'exception', 'failure_reason': "Refused"})
        self.assertEqual(schedule.with_user(self.report_user).mail_failure, "Refused")

    def test_interrupted(self):
        """ A delivery that the server stops is not the first one of the next time. """
        with freeze_time('2026-01-10'):
            schedule = self.create_schedule(start_date='2026-01-31 14:00:00')
        with (
            freeze_time('2026-01-31 14:05:00'),
            patch.object(self.env.registry['ir.cron'], '_commit_progress', lambda *args, **kwargs: 1),
            # It does not reach the end
            patch.object(self.env.registry['emerald.report.schedule'], '_send'),
        ):
            self.env['emerald.report.schedule']._cron_send()
        self.assertEqual(schedule.nextcall, datetime(2026, 2, 28, 14))
        self.assertTrue(schedule.has_failed)

    def test_change_the_report_in_the_form(self):
        other = self.report.copy()
        with Form(self.env['emerald.report.schedule'].with_user(self.report_user).with_context(
            default_report_id=self.report.id, default_parameters={'person': "ana"},
        )) as form:
            self.assertEqual(form.parameters, {'person': "ana"})
            form.partner_ids.add(self.partners[0])
            form.report_id = other
            self.assertFalse(form.parameters)
