# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

from .sapphire_piece import INVOICES

UNPAID = INVOICES[:-1] + ", ('payment_state', 'in', ('not_paid', 'partial'))]"
# Not the credit notes: once they are used they are paid, with a negative amount
ONLY_INVOICES = "[('move_type', '=', 'out_invoice'), ('state', '=', 'posted')]"
OVERDUE = UNPAID[:-1] + ", ('invoice_date_due', '<', 'today')]"


class SapphireBoard(models.Model):
    _inherit = 'sapphire.board'

    @api.model
    def _get_templates(self):
        invoices = {'model': 'account.move', 'domain': INVOICES, 'date_field': 'invoice_date'}
        amount = {**invoices, 'measure': 'amount_untaxed_signed:sum'}
        # What is owed is owed today, whatever the period of the board is
        residual = {'model': 'account.move', 'measure': 'amount_residual_signed:sum', 'date_field': 'none'}
        return [
            *super()._get_templates(),
            {
                'id': 'invoicing',
                'name': self.env._("Invoicing"),
                'description': self.env._("What is invoiced, what is still to collect and what is late."),
                'period': 'year',
                'filters': [{'model': 'account.move', 'field': 'invoice_user_id'}, {'model': 'account.move', 'field': 'partner_id'}],
                'pieces': [
                    {**amount, 'name': self.env._("Invoiced"), 'piece_type': 'kpi', 'compare': 'year', 'x': 0, 'y': 0, 'w': 8, 'h': 8},
                    {**residual, 'domain': UNPAID, 'name': self.env._("To collect"), 'piece_type': 'kpi', 'options': {'color': 3}, 'x': 8, 'y': 0, 'w': 8, 'h': 8},
                    {**residual, 'domain': OVERDUE, 'name': self.env._("Overdue"), 'piece_type': 'kpi', 'options': {'color': 1}, 'x': 16, 'y': 0, 'w': 8, 'h': 8},
                    {
                        **amount, 'name': self.env._("Invoiced by month"), 'piece_type': 'line', 'groupby': 'invoice_date:month',
                        'sort': 'group', 'compare': 'year', 'x': 0, 'y': 8, 'w': 16, 'h': 15,
                    },
                    {
                        **invoices, 'domain': ONLY_INVOICES, 'measure': 'amount_total_signed:sum', 'name': self.env._("Invoices by payment"), 'piece_type': 'donut',
                        'groupby': 'payment_state', 'x': 16, 'y': 8, 'w': 8, 'h': 15,
                    },
                    {
                        **amount, 'name': self.env._("Best customers"), 'piece_type': 'bar', 'groupby': 'partner_id', 'limit': 10,
                        'options': {'color': 2}, 'x': 0, 'y': 23, 'w': 12, 'h': 16,
                    },
                    {
                        **residual, 'domain': OVERDUE, 'name': self.env._("Who is late"), 'piece_type': 'table', 'groupby': 'partner_id',
                        'limit': 20, 'options': {'color': 1}, 'x': 12, 'y': 23, 'w': 12, 'h': 16,
                    },
                ],
            },
        ]
