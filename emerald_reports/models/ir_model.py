# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class IrModel(models.Model):
    _inherit = 'ir.model'

    def unlink(self):
        """ When an application is uninstalled, its reports go with their actions, that the database would leave. """
        if 'emerald_reports' not in self.pool.uninstalling_modules:
            self.env['emerald.report'].sudo().with_context(active_test=False).search([('model_id', 'in', self.ids)]).unlink()
        return super().unlink()
