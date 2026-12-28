# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

ENTRIES = ('invoices', 'bills')


@tagged('post_install', '-at_install')
class TestAccountCatalog(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.accountant = new_test_user(cls.env, login='sapphire_accountant', groups='account.group_account_invoice')
        cls.employee = new_test_user(cls.env, login='sapphire_employee', groups='base.group_user')
        cls.partner_a.country_id = cls.env.ref('base.cr')
        cls.invoice(100)
        cls.invoice(30, move_type='out_refund')
        cls.invoice(500, post=False)
        cls.invoice(70, move_type='in_invoice')

    @classmethod
    def invoice(cls, price, move_type='out_invoice', post=True, **values):
        return cls._create_invoice_one_line(
            price_unit=price, move_type=move_type, partner_id=cls.partner_a, invoice_date='2019-01-01', post=post, **values,
        )

    def read(self, catalog_id, **spec):
        Piece = self.env['sapphire.piece'].with_user(self.accountant)
        entry = next(entry for entry in Piece.get_sources() if entry['id'] == catalog_id)
        values = {'model': entry['model'], 'domain': entry['domain'], 'date_field': entry['date_field'], **spec}
        data = Piece.preview_data(values)
        self.assertEqual(data['status'], 'ok', data.get('message'))
        return data

    def test_only_for_who_can_read(self):
        for user, offered in ((self.accountant, True), (self.employee, False)):
            with self.subTest(user.login):
                sources = {entry['id'] for entry in self.env['sapphire.piece'].with_user(user).get_sources()}
                templates = {template['id'] for template in self.env['sapphire.board'].with_user(user).get_templates()}
                self.assertEqual([key in sources for key in ENTRIES], [offered] * len(ENTRIES))
                self.assertEqual('invoicing' in templates, offered)

    def test_measures_and_groups(self):
        Piece = self.env['sapphire.piece'].with_user(self.accountant)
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
        Board = self.env['sapphire.board'].with_user(self.accountant)
        template = next(template for template in Board._get_templates() if template['id'] == 'invoicing')
        board, notes = Board._create_from_data(template)
        self.assertEqual(notes, [])
        self.assertEqual(board.piece_ids.mapped('name'), [piece['name'] for piece in template['pieces']])
        self.assertEqual(board.filters, template['filters'])
        for piece in board.piece_ids:
            with self.subTest(piece.name):
                data = piece.get_data({'period': {'id': board.period}})
                self.assertEqual(data['status'], 'ok', data.get('message'))

    def test_what_each_name_counts(self):
        # The credit note takes away, and the draft does not count
        self.assertEqual(self.read('invoices', measure='amount_untaxed_signed:sum')['total'], 70)
        # What the company owes is negative
        self.assertEqual(self.read('bills', measure='amount_untaxed_signed:sum')['total'], -70)

    def test_used_credit_note_is_not_a_payment(self):
        invoice = self.invoice(200)
        wizard = self.env['account.move.reversal'].with_context(active_model='account.move', active_ids=invoice.ids).create(
            {'journal_id': invoice.journal_id.id},
        )
        wizard.modify_moves()
        self.assertEqual(invoice.payment_state, 'reversed')
        Board = self.env['sapphire.board'].with_user(self.accountant)
        board = Board.browse(Board.create_from_template('invoicing'))
        rows = board.piece_ids.filtered(lambda piece: piece.piece_type == 'donut').get_data()['rows']
        self.assertTrue(all(row['value'] >= 0 for row in rows), rows)

    def test_suggested_date_is_the_one_of_the_invoice(self):
        Piece = self.env['sapphire.piece'].with_user(self.accountant)
        description = Piece.describe_model('account.move', 'invoices')
        self.assertEqual((description['catalog_date'], description['main_date']), ('invoice_date', 'date'))
        labels = {item['id']: item['label'] for item in description['dates']}
        self.assertEqual(labels['invoice_date'], self.env['account.move']._fields['invoice_date'].string)

    def test_foreign_currency(self):
        currency = self.setup_other_currency('EUR', rates=[('2000-01-01', 2.0)])
        invoice = self.invoice(300, currency_id=currency.id)
        self.assertEqual((invoice.currency_id, invoice.amount_untaxed), (currency, 300))
        data = self.read('invoices', measure='amount_untaxed_signed:sum')
        # 70 in the currency of the company, and 300 euros at 2 euros each
        self.assertEqual((data['total'], data['currency_id']), (220, self.env.company.currency_id.id))
