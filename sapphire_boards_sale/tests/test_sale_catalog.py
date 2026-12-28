# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

ENTRIES = ('sales', 'sold_products', 'quotations')


@tagged('post_install', '-at_install')
class TestSaleCatalog(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = new_test_user(cls.env, login='sapphire_sales', groups='sales_team.group_sale_manager')
        cls.employee = new_test_user(cls.env, login='sapphire_employee', groups='base.group_user')
        cls.partner = cls.env['res.partner'].create({'name': 'Sapphire customer', 'country_id': cls.env.ref('base.cr').id})
        cls.product = cls.env['product.product'].create({'name': 'Sapphire', 'taxes_id': [Command.clear()]})
        cls.confirmed, cls.cancelled, cls.quotation = [cls.order(price) for price in (100, 40, 7)]
        (cls.confirmed + cls.cancelled).action_confirm()
        cls.cancelled._action_cancel()

    @classmethod
    def order(cls, price, **values):
        return cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'user_id': cls.manager.id,
            'order_line': [
                Command.create({'display_type': 'line_section', 'name': 'Section'}),
                Command.create({'product_id': cls.product.id, 'product_uom_qty': 1, 'price_unit': price}),
            ],
            **values,
        })

    def read(self, catalog_id, **spec):
        Piece = self.env['sapphire.piece'].with_user(self.manager)
        entry = next(entry for entry in Piece.get_sources() if entry['id'] == catalog_id)
        values = {'model': entry['model'], 'domain': entry['domain'], 'date_field': entry['date_field'], **spec}
        data = Piece.preview_data(values)
        self.assertEqual(data['status'], 'ok', data.get('message'))
        return data

    def test_only_for_who_can_read(self):
        for user, offered in ((self.manager, True), (self.employee, False)):
            with self.subTest(user.login):
                sources = {entry['id'] for entry in self.env['sapphire.piece'].with_user(user).get_sources()}
                templates = {template['id'] for template in self.env['sapphire.board'].with_user(user).get_templates()}
                self.assertEqual([key in sources for key in ENTRIES], [offered] * len(ENTRIES))
                self.assertEqual('sales' in templates, offered)

    def test_trend_of_an_amount_with_empty_months(self):
        order, other = self.order(100), self.order(50)
        (order + other).action_confirm()
        order.date_order, other.date_order = '2025-01-10 12:00:00', '2025-04-10 12:00:00'
        Piece = self.env['sapphire.piece'].with_user(self.manager)
        query = {'period': {'id': 'custom', 'start': '2025-01-01', 'stop': '2025-06-30'}, 'trend': True}
        for model, date_field, measure in (
            ('sale.order', 'date_order', 'amount_untaxed:sum'), ('sale.order.line', 'order_id.date_order', 'price_subtotal:sum'),
        ):
            with self.subTest(model):
                link = 'order_id' if model == 'sale.order.line' else 'id'
                spec = {'model': model, 'date_field': date_field, 'measure': measure, 'domain': str([(link, 'in', (order + other).ids)])}
                data = Piece.preview_data(spec, query)
                self.assertEqual(data['trend'] and data['trend']['values'], [100, 0, 0, 50, 0, 0], data)

    def test_measures_and_groups(self):
        Piece = self.env['sapphire.piece'].with_user(self.manager)
        catalog = {entry['id']: entry for entry in Piece._get_catalog()}
        for key in ENTRIES:
            entry = catalog[key]
            description = Piece.describe_model(entry['model'], key)
            measures, groups = list(entry['measures']), list(entry['groups'])
            self.assertEqual([item['id'] for item in description['measures'][1:len(measures) + 1]], measures)
            self.assertEqual([item['id'] for item in description['groups'][:len(groups)]], groups)
            for measure in ('__count', *measures):
                with self.subTest(key, measure=measure):
                    self.read(key, measure=measure)
            for groupby in groups:
                with self.subTest(key, groupby=groupby):
                    self.assertTrue(self.read(key, piece_type='bar', groupby=groupby)['rows'])

    def test_template(self):
        Board = self.env['sapphire.board'].with_user(self.manager)
        template = next(template for template in Board._get_templates() if template['id'] == 'sales')
        board, notes = Board._create_from_data(template)
        self.assertEqual(notes, [])
        self.assertEqual(board.piece_ids.mapped('name'), [piece['name'] for piece in template['pieces']])
        self.assertEqual(board.filters, template['filters'])
        for piece in board.piece_ids:
            with self.subTest(piece.name):
                data = piece.get_data({'period': {'id': board.period}})
                self.assertEqual(data['status'], 'ok', data.get('message'))

    def test_what_each_name_counts(self):
        self.assertEqual(self.read('sales', measure='amount_untaxed:sum')['total'], 100)
        self.assertEqual(self.read('quotations', measure='amount_untaxed:sum')['total'], 7)
        self.assertEqual(self.read('sold_products')['total'], 1)
        self.assertEqual(self.read('sold_products', measure='price_subtotal:sum')['total'], 100)

    def test_foreign_currency(self):
        currency = self.env.ref('base.EUR')
        self.assertNotEqual(currency, self.env.company.currency_id)
        currency.write({
            'active': True,
            'rate_ids': [Command.clear(), Command.create({'name': '2000-01-01', 'rate': 2.0})],
        })
        pricelist = self.env['product.pricelist'].create({'name': 'Sapphire euros', 'currency_id': currency.id})
        order = self.order(300, pricelist_id=pricelist.id)
        order.action_confirm()
        self.assertEqual((order.currency_id, order.amount_untaxed), (currency, 300))
        data = self.read('sales', measure='amount_untaxed:sum')
        # 100 in the currency of the company, and 300 euros at 2 euros each
        self.assertEqual((data['total'], data['currency_id']), (250, self.env.company.currency_id.id))


@tagged('post_install', '-at_install')
class TestSaleSalespersonFilter(AccountTestInvoicingCommon):

    def test_invoices_of_the_salesperson_of_the_orders(self):
        # The field of the invoices is told by the module of Invoicing, that installs itself
        if not self.env['ir.module.module'].sudo().search_count([
            ('name', '=', 'sapphire_boards_account'), ('state', '=', 'installed'),
        ]):
            self.skipTest("sapphire_boards_account is not installed")
        user = new_test_user(
            self.env, login='sapphire_both', groups='sales_team.group_sale_manager,account.group_account_invoice',
        )
        other = new_test_user(self.env, login='sapphire_other', groups='sales_team.group_sale_salesman')
        for salesperson, price in ((user, 100), (other, 40)):
            self._create_invoice_one_line(
                price_unit=price, partner_id=self.partner_a, invoice_user_id=salesperson.id, post=True,
            )
        data = self.env['sapphire.piece'].with_user(user).preview_data(
            {'model': 'account.move', 'measure': 'amount_untaxed_signed:sum'},
            {'filters': [{'model': 'sale.order', 'groupby': 'user_id', 'values': [user.id]}]},
        )
        self.assertEqual((data['status'], data['ignored'], data['total']), ('ok', [], 100))
