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
    partner_ids = fields.Many2many('res.partner', string="Recipients", required=True)
    body = fields.Html(string="Message")
    send_empty = fields.Boolean(string="Send without Records", help="Also send the report when it has no records.")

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

    _check_interval = models.Constraint('CHECK (interval_number BETWEEN 1 AND 1000)', "The interval must be between 1 and 1000.")

    @api.depends('report_id')
    def _compute_name(self):
        for schedule in self:
            schedule.name = schedule.report_id.name or schedule.name

    @api.depends('start_date', 'interval_number', 'interval_type', 'user_id')
    def _compute_nextcall(self):
        now = fields.Datetime.now()
        for schedule in self:
            schedule.nextcall = schedule._get_next_date(now)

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

    @api.constrains('partner_ids')
    def _check_recipients(self):
        for schedule in self:
            if not schedule.partner_ids:
                raise ValidationError(self.env._("Choose the recipients."))

    @api.constrains('report_id', 'parameters', 'user_id', 'company_ids', 'active')
    def _check_report(self):
        for schedule in self.filtered('active'):
            if schedule.report_id.source_type == 'sql' and schedule.report_id.sudo().model_id:
                raise ValidationError(self.env._("A report of documents is printed from each document. It cannot be scheduled."))
            report = schedule._get_report()
            ParameterSet(report.env, report._read_definition(), schedule.parameters or None)

    def _get_report(self):
        """ Return the report as the user of the schedule. """
        self.ensure_one()
        return self.report_id._with_owner(self.user_id, self.company_ids)

    # -------------------------------------------------------------------------
    # Sending
    # -------------------------------------------------------------------------

    @api.model
    def _cron_send(self):
        schedules = self.search([('nextcall', '<=', fields.Datetime.now())])
        self.env['ir.cron']._commit_progress(remaining=len(schedules))
        for schedule in schedules:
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
        values = {'last_date': now, 'has_failed': False}
        env = self.with_context(lang=self.user_id.lang).env
        try:
            # What fails is undone, to be able to write the error
            with self.env.cr.savepoint():
                report = self._get_report()
                name, content, count = report._render_file(self.file_format, self.parameters or None)
                if count or self.send_empty:
                    self._send_email(name, content)
                    values['last_result'] = env._("Sent to %s recipients.", len(self.partner_ids))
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

    def _send_email(self, name, content):
        without_email = self.partner_ids.filtered(lambda partner: not partner.email)
        if without_email:
            raise UserError(self.env._("These recipients have no email: %s", ', '.join(without_email.mapped('name'))))
        self.env['mail.mail'].sudo().create({
            'subject': self.name,
            'body_html': self.body or '',
            'email_from': self.user_id.email_formatted,
            'author_id': self.user_id.partner_id.id,
            'recipient_ids': [Command.set(self.partner_ids.ids)],
            'attachment_ids': [Command.create({'name': name, 'raw': BinaryBytes(content)})],
            'auto_delete': True,
        }).send_after_commit()
