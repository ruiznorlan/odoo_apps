# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

# Also the credit notes, that take away: that is why the amounts are the ones with a sign
INVOICES = "[('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted')]"
BILLS = "[('move_type', 'in', ('in_invoice', 'in_refund')), ('state', '=', 'posted')]"


class SapphirePiece(models.Model):
    _inherit = 'sapphire.piece'

    @api.model
    def _get_catalog(self):
        measures = {
            'amount_untaxed_signed:sum': self.env._("Amount without taxes"),
            'amount_total_signed:sum': self.env._("Amount with taxes"),
        }
        groups = {'invoice_date:month': self.env._("Month")}
        invoices = {'model': 'account.move', 'date_field': 'invoice_date', 'icon': 'payments'}
        return [
            {
                'id': 'invoices', 'label': self.env._("Invoices"), 'domain': INVOICES, **invoices,
                'measures': {**measures, 'amount_residual_signed:sum': self.env._("To collect")},
                'groups': {
                    **groups,
                    'partner_id': self.env._("Customer"),
                    'invoice_user_id': self.env._("Salesperson"),
                    'payment_state': self.env._("Payment"),
                    'invoice_date_due:month': self.env._("Due month"),
                    'partner_id.country_id': self.env._("Country of the customer"),
                },
            },
            {
                # Odoo writes them with the opposite sign: what the company owes is negative
                'id': 'bills', 'label': self.env._("Supplier bills"), 'domain': BILLS, **invoices,
                'measures': {**measures, 'amount_residual_signed:sum': self.env._("To pay")},
                'groups': {
                    **groups,
                    'partner_id': self.env._("Supplier"),
                    'payment_state': self.env._("Payment"),
                    'invoice_date_due:month': self.env._("Due month"),
                },
            },
            *super()._get_catalog(),
        ]

    @api.model
    def _get_main_links(self):
        return {**super()._get_main_links(), 'account.move': {'res.partner': 'partner_id', 'res.users': 'invoice_user_id'}}
