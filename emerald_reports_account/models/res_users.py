# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models
from odoo.exceptions import UserError

USER_TEMPLATE = 'emerald_reports_account.user_template'


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _get_company_ids(self):
        """ The user of the templates can print the invoices of any company, one at a time. """
        # For every user and request: without a query
        if self.id and self.id == self.env['ir.model.data']._xmlid_to_res_id(USER_TEMPLATE):
            return self.env['res.company'].sudo().search([])._ids
        return super()._get_company_ids()

    @api.ondelete(at_uninstall=False)
    def _unlink_except_user_template(self):
        if self.env['ir.model.data']._xmlid_to_res_id(USER_TEMPLATE) in self.ids:
            raise UserError(self.env._("This user prints the invoice templates of Emerald Reports. It cannot be deleted."))
