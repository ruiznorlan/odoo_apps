# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _get_company_ids(self):
        """ The user of the templates can print the invoices of any company, one at a time. """
        user = self.env.ref('emerald_reports_account.user_template', raise_if_not_found=False)
        if user and self.id == user.id:
            return self.env['res.company'].sudo().search([])._ids
        return super()._get_company_ids()
