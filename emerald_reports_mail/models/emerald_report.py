# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import hashlib
import json

from odoo import models
from odoo.exceptions import UserError
from odoo.tools.misc import get_lang

from odoo.addons.emerald_reports.engine import ParameterSet
from odoo.addons.emerald_reports.models.emerald_report import EXPORT_FORMATS

# As the technical names are the ones of the routes
FORMAT_SELECTION = [
    ('pdf', "PDF"), ('xlsx', "Excel, with the design"), ('xlsx_data', "Excel, only data"),
    ('csv', "CSV, only data"), ('docx', "Word"), ('html', "Web page (HTML)"),
]


class EmeraldReport(models.Model):
    _inherit = 'emerald.report'

    def write(self, vals):
        if vals.keys().isdisjoint(('definition', 'model_id', 'source_type', 'sql_query')):
            return super().write(vals)
        schedules = self.env['emerald.report.schedule'].sudo().with_context(active_test=False).search([('report_id', 'in', self.ids)])
        if not self.env.user.has_group('base.group_system'):
            # The other users have to confirm that they want to send what this one has designed
            schedules = schedules.filtered(lambda schedule: schedule.user_id == self.env.user)
        # Neither what somebody else had changed before
        schedules = schedules.filtered(lambda schedule: not schedule.is_outdated)
        result = super().write(vals)
        schedules._approve_report()
        return result

    def _get_fingerprint(self):
        """ Return what identifies the data that the report reads and how it shows them. """
        report = self.sudo()
        content = json.dumps(
            [report.source_type, report.model_id.model or '', report.sql_query or '', report.definition,
             # What they print is part of the report
             *(subreport._get_fingerprint() for subreport in report._get_subreports())], sort_keys=True,
        )
        return hashlib.sha256(content.encode()).hexdigest()

    def _with_owner(self, user, companies, main_company):
        """ Return the report as it is seen by the user in whose name it runs, with some of their companies.

        :param main_company: the active one, the first of them if it is not there
        :raise UserError: if the user can no longer log in
        """
        if not user.active:
            raise UserError(self.env._("The user %s is archived.", user.name))
        if foreign := companies - user.company_ids:
            raise UserError(self.env._(
                "%(user)s cannot work with these companies: %(companies)s", user=user.name, companies=', '.join(foreign.mapped('name')),
            ))
        companies = (companies & main_company) | companies
        user_env = self.env(user=user.id, su=False, context={'tz': user.tz, 'allowed_company_ids': companies.ids})
        report = user_env['emerald.report'].browse(self.id)
        return report.with_context(lang=get_lang(user_env, user.lang).code)

    def _render_file(self, file_format, parameters=None):
        """ Return the name and the content of a file, and how many records it has. """
        return self._render_run_file(self._prepare_run(parameters=parameters), file_format)

    def _render_run_file(self, run, file_format):
        extension, _mimetype = EXPORT_FORMATS[file_format]
        return f"{self.name.replace('/', '-')}.{extension}", self._render_run(run, file_format), run.record_count

    def _make_error_message(self, error):
        """ Return what can be shown of an error: the other ones may have details of the server. """
        if isinstance(error, UserError):  # and the ones of the access rights
            return str(error)
        return self.env._("The report could not be generated. The administrator can find the reason in the log of the server.")

    def action_run_in_background(self, file_format, parameters=None):
        """ Generate the report later, and tell the user when it is ready.

        :param dict parameters: values of the parameters
        """
        self.ensure_one()
        self.check_access('read')
        if file_format not in EXPORT_FORMATS:
            raise UserError(self.env._("The format of the file is not valid."))
        # Its mistakes are shown now, and not when it is generated
        ParameterSet(self.env, self._read_definition(), parameters)
        self.env['emerald.report.job'].sudo().create({
            'report_id': self.id,
            'user_id': self.env.uid,
            'company_ids': self.env.companies.ids,
            'main_company_id': self.env.company.id,
            'file_format': file_format,
            'parameters': parameters or {},
        })
        self.env.ref('emerald_reports_mail.ir_cron_run_jobs').sudo()._trigger()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': self.env._("“%s” is being generated. You will receive a message when it is ready.", self.name),
            },
        }

    def action_schedule(self, parameters=None):
        """ Open the form to send the report on a schedule.

        :param dict parameters: values of the parameters. The ones that are now the initial
            ones are left out: a relative date has to change with each delivery
        """
        self.ensure_one()
        initial = {
            parameter['name']: parameter['value']
            for parameter in ParameterSet(self.env, self._read_definition(), is_draft=True).describe()
        }
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Schedule"),
            'res_model': 'emerald.report.schedule',
            'views': [(False, 'form')],
            'context': {
                'default_report_id': self.id,
                'default_parameters': {
                    name: value for name, value in (parameters or {}).items() if name in initial and value != initial[name]
                },
            },
        }
