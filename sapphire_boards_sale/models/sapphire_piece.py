# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

# The confirmed orders. What each name promises, and not the quotations nor what was cancelled
SALES = "[('state', '=', 'sale')]"
QUOTATIONS = "[('state', 'in', ('draft', 'sent'))]"
SOLD_PRODUCTS = "[('state', '=', 'sale'), ('display_type', '=', False)]"


class SapphirePiece(models.Model):
    _inherit = 'sapphire.piece'

    @api.model
    def _get_catalog(self):
        orders = {
            'model': 'sale.order',
            'measures': {'amount_untaxed:sum': self.env._("Amount without taxes"), 'amount_total:sum': self.env._("Amount with taxes")},
            'groups': {
                'date_order:month': self.env._("Month"),
                'partner_id': self.env._("Customer"),
                'user_id': self.env._("Salesperson"),
                'team_id': self.env._("Sales team"),
                'partner_id.country_id': self.env._("Country of the customer"),
                'partner_id.state_id': self.env._("Province of the customer"),
            },
        }
        return [
            {'id': 'sales', 'label': self.env._("Sales"), 'domain': SALES, 'icon': 'shopping_cart', **orders},
            {
                'id': 'sold_products', 'label': self.env._("Products sold"), 'domain': SOLD_PRODUCTS, 'model': 'sale.order.line',
                'icon': 'inventory_2',
                # The one of the line is when it was written, and not when the order was confirmed
                'date_field': 'order_id.date_order',
                # Not the quantity as “Units”: it would add up dozens and units
                'measures': {'price_subtotal:sum': self.env._("Amount without taxes")},
                'groups': {
                    'product_id': self.env._("Product"),
                    'product_id.product_tmpl_id.categ_id': self.env._("Product category"),
                    'order_id.date_order:month': self.env._("Month"),
                    'order_partner_id': self.env._("Customer"),
                    'salesman_id': self.env._("Salesperson"),
                },
            },
            {'id': 'quotations', 'label': self.env._("Quotations"), 'domain': QUOTATIONS, 'icon': 'description', **orders},
            *super()._get_catalog(),
        ]

    @api.model
    def _get_main_links(self):
        return {
            **super()._get_main_links(),
            'sale.order': {'res.partner': 'partner_id', 'res.users': 'user_id'},
            'sale.order.line': {'res.partner': 'order_partner_id', 'res.users': 'salesman_id'},
        }
