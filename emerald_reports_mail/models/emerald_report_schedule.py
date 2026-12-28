# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
from datetime import UTC
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tools import BinaryBytes

from .emerald_report import FORMAT_SELECTION
from odoo.addons.emerald_reports.engine import ParameterSet

_logger = logging.getLogger(__name__)

# The longest length of each one, to know how many have passed at least
DAYS = {'days': 1, 'weeks': 7, 'months': 31}


class EmeraldReportSchedule(models.Model):
    """ A report sent by email every so often, with what one user can read. """
    _name = 'emerald.report.schedule'
    _description = "Scheduled Report"
    _order = 'nextcall, id'

    name = fields.Char(string="Subject", compute='_compute_name', store=True, readonly=False, required=True, precompute=True)
    active = fields.Boolean(default=True)
    report_id = fields.Many2one('emerald.report', string="Report", required=True, ondelete='cascade', index=True)
    file_format = fields.Selection(FORMAT_SELECTION, string="Format", required=True, default='pdf')
    parameters = fields.Json(help="Values of the parameters that are not the initial ones of the report.")
    user_id = fields.Many2one(
        'res.users', string="Sent as", required=True, default=lambda self: self.env.user, ondelete='cascade', index=True,
        domain="[('share', '=', False)]",
        help="The report has the data that this user can read, in their language.",
    )
    company_ids = fields.Many2many(
        'res.company', string="Companies", required=True, default=lambda self: self.env.companies,
    )
    main_company_id = fields.Many2one(
        'res.company', string="Main Company", required=True, default=lambda self: self.env.company, ondelete='cascade',
        domain="[('id', 'in', company_ids)]", help="The one of the logo and the name of the report.",
    )
    partner_ids = fields.Many2many('res.partner', string="Recipients", required=True)
    body = fields.Html(string="Message")
    send_empty = fields.Boolean(string="Send without Records", help="Also send the report when it has no records.")
    only_alerts = fields.Boolean(
        string="Only with Alerts", help="Send the report only when some record meets one of its alerts. Their messages are added to the email.",
    )

    start_date = fields.Datetime(
        string="First Delivery", required=True, default=lambda self: fields.Datetime.now().replace(minute=0, second=0) + relativedelta(hours=1),
        help="The next ones are at the same time of the day.",
    )
    interval_number = fields.Integer(string="Every", default=1, required=True)
    interval_type = fields.Selection(
        [('days', "Days"), ('weeks', "Weeks"), ('months', "Months")], string="Interval", default='months', required=True,
    )
    nextcall = fields.Datetime(string="Next Delivery", compute='_compute_nextcall', store=True, precompute=True, index=True)
    last_date = fields.Datetime(string="Last Delivery", readonly=True, copy=False)
    last_result = fields.Text(readonly=True, copy=False)
    has_failed = fields.Boolean(readonly=True, copy=False)
    last_mail_id = fields.Many2one('mail.mail', readonly=True, copy=False, ondelete='set null', groups='base.group_system')
    mail_failure = fields.Text(compute='_compute_mail_failure', help="Why the email server has not sent the last delivery.")
    approved_report = fields.Char(readonly=True, copy=False, help="Fingerprint of the report that the user wanted to send.")
    is_outdated = fields.Boolean(compute='_compute_is_outdated')

    _check_interval = models.Constraint('CHECK (interval_number BETWEEN 1 AND 1000)', "The interval must be between 1 and 1000.")

    @api.depends('report_id')
    def _compute_name(self):
        for schedule in self:
            schedule.name = schedule.report_id.name or schedule.name

    # Also when it is unarchived: the deliveries of the meantime are not sent
    @api.depends('start_date', 'interval_number', 'interval_type', 'user_id', 'active')
    def _compute_nextcall(self):
        now = fields.Datetime.now()
        for schedule in self:
            schedule.nextcall = schedule._get_next_date(now)

    @api.depends('last_mail_id.state')
    def _compute_mail_failure(self):
        for schedule in self:
            # Once sent, it is deleted
            mail = schedule.sudo().last_mail_id
            schedule.mail_failure = mail.state == 'exception' and (mail.failure_reason or self.env._("Unknown error"))

    @api.depends('approved_report', 'report_id.definition', 'report_id.model_id', 'report_id.source_type', 'report_id.sql_query')
    def _compute_is_outdated(self):
        for schedule in self:
            schedule.is_outdated = bool(schedule.report_id) and schedule.approved_report != schedule.report_id._get_fingerprint()

    @api.onchange('report_id')
    def _onchange_report_id(self):
        # The values are of the parameters of the other report, even if they have the same names
        previous = self._origin.report_id.id or self.env.context.get('default_report_id')
        if self.report_id.id != previous:
            self.parameters = False

    @api.model_create_multi
    def create(self, vals_list):
        schedules = super().create(vals_list)
        schedules._approve_report()
        return schedules

    def write(self, vals):
        # Whoever decides what is sent, or in whose name, accepts the report as it is now
        to_approve = self.filtered(lambda schedule: any(
            name in vals and vals[name] != schedule[name].id for name in ('report_id', 'user_id')
        ))
        vals = {name: value for name, value in vals.items() if name != 'approved_report'}
        result = super().write(vals)
        to_approve._approve_report()
        return result

    def _approve_report(self):
        """ Write down the report that is going to be sent.

        It is run with the access rights of the user of the schedule. Otherwise, whoever designs it
        could change it to receive what only that user can read.
        """
        for schedule in self:
            super(EmeraldReportSchedule, schedule).write({'approved_report': schedule.report_id._get_fingerprint()})

    def action_approve_report(self):
        self.check_access('write')
        self._approve_report()
        self.write({'has_failed': False, 'last_result': False})

    def _get_next_date(self, now):
        """ Return the first delivery after a moment. The ones that the server has missed are not sent.

        Counted from the first one, so that the 31st is not forever the 28th after February,
        and in the time zone of the user, whose hours change.
        """
        if not self.start_date or self.interval_number < 1 or not self.interval_type:
            return False
        if self.start_date > now:
            return self.start_date
        timezone = ZoneInfo(self.user_id.tz or 'UTC')
        start = self.start_date.replace(tzinfo=UTC).astimezone(timezone).replace(tzinfo=None)
        count = (now - self.start_date).days // (DAYS[self.interval_type] * self.interval_number)
        while True:
            moment = start + relativedelta(**{self.interval_type: count * self.interval_number})
            moment = moment.replace(tzinfo=timezone).astimezone(UTC).replace(tzinfo=None)
            if moment > now:
                return moment
            count += 1

    @api.constrains('user_id')
    def _check_user(self):
        # The constraints always run as superuser: what counts is who is behind
        if self.env.user.has_group('base.group_system'):
            return
        if any(schedule.user_id != self.env.user for schedule in self):
            # It would send what the other user can read
            raise AccessError(self.env._("Only an administrator can send reports as another user."))

    # The report is always there: without recipients, their field is not in the values
    @api.constrains('partner_ids', 'report_id')
    def _check_recipients(self):
        for schedule in self:
            if not schedule.partner_ids:
                raise ValidationError(self.env._("Choose the recipients."))
            # The constraints run as superuser
            schedule.partner_ids.with_user(self.env.user).check_access('read')

    @api.constrains('report_id', 'parameters', 'user_id', 'company_ids', 'main_company_id', 'active', 'only_alerts')
    def _check_report(self):
        for schedule in self.filtered('active'):
            if schedule.report_id.source_type == 'sql' and schedule.report_id.sudo().model_id:
                raise ValidationError(self.env._("A report of documents is printed from each document. It cannot be scheduled."))
            report = schedule._get_report()
            definition = report._read_definition()
            ParameterSet(report.env, definition, schedule.parameters or None)
            if schedule.only_alerts and not definition['alerts']:
                raise ValidationError(self.env._("“%s” has no alerts. Add one in its design, or send it always.", report.name))

    def _get_report(self):
        """ Return the report as the user of the schedule. """
        self.ensure_one()
        return self.report_id._with_owner(self.user_id, self.company_ids, self.main_company_id)

    # -------------------------------------------------------------------------
    # Sending
    # -------------------------------------------------------------------------

    @api.model
    def _cron_send(self):
        schedules = self.search([('nextcall', '<=', fields.Datetime.now())])
        self.env['ir.cron']._commit_progress(remaining=len(schedules))
        for schedule in schedules:
            # If the server stops it, it is not tried again and again before the other ones
            schedule.write({
                'nextcall': schedule._get_next_date(fields.Datetime.now()), 'has_failed': True,
                'last_result': schedule.with_context(lang=schedule.user_id.lang).env._(
                    "The report took too long and the server stopped it. Filter it to have fewer records.",
                ),
            })
            self.env['ir.cron']._commit_progress()
            schedule._send()
            if not self.env['ir.cron']._commit_progress(1):
                break

    def action_send_now(self):
        self.ensure_one()
        self.check_access('write')
        self.sudo()._send()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'danger' if self.has_failed else 'success',
                'message': self.last_result,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _send(self):
        """ Send the report now, and write down the result: an error does not stop the other schedules. """
        self.ensure_one()
        now = fields.Datetime.now()
        report = self.report_id
        values = {'last_date': now, 'has_failed': False, 'last_mail_id': False}
        env = self.with_context(lang=self.user_id.lang).env
        try:
            # What fails is undone, to be able to write the error
            with self.env.cr.savepoint():
                report = self._get_report()
                self.with_env(env)._check_approved()
                run = report._prepare_run(parameters=self.parameters or None)
                alerts = run.get_alerts() if self.only_alerts else []
                if self.only_alerts and not alerts:
                    values['last_result'] = env._("Not sent: no record meets the alerts of the report.")
                elif run.record_count or self.send_empty:
                    name, content, _count = report._render_run_file(run, self.file_format)
                    values['last_mail_id'] = self._send_email(name, content, alerts).id
                    values['last_result'] = env._("Delivered to the email server for %s recipients.", len(self.partner_ids))
                else:
                    values['last_result'] = env._("Not sent: the report has no records.")
        except Exception as error:
            _logger.warning("Error while sending the scheduled report %s", self.id, exc_info=True)
            values.update(has_failed=True, last_result=report._make_error_message(error))
        values['nextcall'] = self._get_next_date(now)
        self.write(values)
        if self.has_failed:
            env['mail.thread'].message_notify(
                partner_ids=self.user_id.partner_id.ids, subject=env._("“%s” could not be sent", self.name),
                body=Markup('<p>{}</p>').format(self.last_result),
            )

    def _check_approved(self):
        if self.is_outdated:
            raise UserError(self.env._(
                "The report has changed since it was scheduled. Look at it and confirm in its schedule that you want to send it.",
            ))

    def _get_alert_list(self, alerts):
        if not alerts:
            return Markup()
        return Markup('<ul>%s</ul>') % Markup().join(
            Markup('<li><strong>%s</strong> (%s): %s</li>') % (alert['name'], alert['count'], alert['message']) for alert in alerts
        )

    def _send_email(self, name, content, alerts=()):
        if not self.partner_ids:
            raise UserError(self.env._("There are no recipients, or they are archived."))
        without_email = self.partner_ids.filtered(lambda partner: not partner.email)
        if without_email:
            raise UserError(self.env._("These recipients have no email: %s", ', '.join(without_email.mapped('name'))))
        mail = self.env['mail.mail'].sudo().create({
            'subject': self.name,
            'body_html': self._get_alert_list(alerts) + (self.body or Markup()),
            'email_from': self.user_id.email_formatted,
            'author_id': self.user_id.partner_id.id,
            'recipient_ids': [Command.set(self.partner_ids.ids)],
            'attachment_ids': [Command.create({
                # To be deleted with the email
                'name': name, 'raw': BinaryBytes(content), 'res_model': 'mail.message', 'res_id': 0,
            })],
            'auto_delete': True,
        })
        mail.send_after_commit()
        return mail.exists()
