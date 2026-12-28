# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

from .sapphire_piece import QUOTATIONS, SALES, SOLD_PRODUCTS


class SapphireBoard(models.Model):
    _inherit = 'sapphire.board'

    @api.model
    def _get_templates(self):
        orders = {'model': 'sale.order', 'domain': SALES}
        amount = {**orders, 'measure': 'amount_untaxed:sum'}
        products = {
            'model': 'sale.order.line', 'domain': SOLD_PRODUCTS, 'date_field': 'order_id.date_order', 'measure': 'price_subtotal:sum',
        }
        return [
            *super()._get_templates(),
            {
                'id': 'sales',
                'name': self.env._("Sales"),
                'description': self.env._("How much is sold, to whom, what and by whom."),
                'period': 'year',
                'filters': [{'model': 'sale.order', 'field': 'user_id'}, {'model': 'sale.order', 'field': 'partner_id'}],
                'pieces': [
                    {**amount, 'name': self.env._("Sales"), 'piece_type': 'kpi', 'compare': 'year', 'x': 0, 'y': 0, 'w': 8, 'h': 8},
                    {**orders, 'name': self.env._("Orders"), 'piece_type': 'kpi', 'compare': 'year', 'options': {'color': 2}, 'x': 8, 'y': 0, 'w': 8, 'h': 8},
                    {
                        'model': 'sale.order', 'domain': QUOTATIONS, 'measure': 'amount_untaxed:sum', 'name': self.env._("Open quotations"),
                        'piece_type': 'kpi', 'date_field': 'none', 'options': {'color': 3}, 'x': 16, 'y': 0, 'w': 8, 'h': 8,
                    },
                    {
                        **amount, 'name': self.env._("Sales by month"), 'piece_type': 'line', 'groupby': 'date_order:month', 'sort': 'group',
                        'compare': 'year', 'x': 0, 'y': 8, 'w': 16, 'h': 15,
                    },
                    {
                        **amount, 'name': self.env._("Sales by salesperson"), 'piece_type': 'bar', 'groupby': 'user_id', 'limit': 10,
                        'options': {'color': 4}, 'x': 16, 'y': 8, 'w': 8, 'h': 15,
                    },
                    {
                        **amount, 'name': self.env._("Best customers"), 'piece_type': 'bar', 'groupby': 'partner_id', 'limit': 10,
                        'options': {'color': 2}, 'x': 0, 'y': 23, 'w': 12, 'h': 16,
                    },
                    {
                        **products, 'name': self.env._("Best products"), 'piece_type': 'bar', 'groupby': 'product_id', 'limit': 10,
                        'options': {'color': 1}, 'x': 12, 'y': 23, 'w': 12, 'h': 16,
                    },
                ],
            },
        ]
