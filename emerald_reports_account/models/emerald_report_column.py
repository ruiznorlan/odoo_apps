# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models
from odoo.fields import Domain


class EmeraldReportColumn(models.Model):
    _inherit = 'emerald.report.column'

    @api.model
    def _access_domain(self, operation):
        """ The columns tell the type and the currency of what a template prints. """
        domain = super()._access_domain(operation)
        if operation != 'read' and (locked_ids := self.env['emerald.report']._get_locked_ids()):
            domain &= Domain('report_id', 'not in', locked_ids)
        return domain

    def write(self, vals):
        result = super().write(vals)
        if 'report_id' in vals:
            # Neither can they be moved to a template
            self.check_access('write')
        return result
