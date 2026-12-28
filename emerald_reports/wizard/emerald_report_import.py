# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from odoo import fields, models
from odoo.exceptions import UserError

MAX_FILE_SIZE = 20 * 1024 * 1024


class EmeraldReportImport(models.TransientModel):
    """ Creates the reports of a file exported from another database. """
    _name = 'emerald.report.import'
    _description = "Import Reports"

    file = fields.Binary(required=True, attachment=False)
    file_name = fields.Char()

    def action_import(self):
        self.ensure_one()
        if self.file.size > MAX_FILE_SIZE:
            raise UserError(self.env._("The file is too large."))
        try:
            data = json.loads(self.file.content.decode())
        except (ValueError, RecursionError):
            raise UserError(self.env._("This is not a file with reports. Export it from the list of reports.")) from None
        reports = self.env['emerald.report']._import_reports(data)
        action = self.env['ir.actions.act_window']._for_xml_id('emerald_reports.emerald_report_action')
        if len(reports) == 1:
            return {**action, 'views': [(False, 'form')], 'view_mode': 'form', 'res_id': reports.id}
        return {**action, 'name': self.env._("Imported Reports"), 'domain': [('id', 'in', reports.ids)]}
