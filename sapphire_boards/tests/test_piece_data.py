# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPieceData(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='sapphire_user', groups='base.group_user')
        cls.partners = cls.env['res.partner'].create([
            {'name': 'Sapphire A', 'function': 'Miner', 'color': 1},
            {'name': 'Sapphire B', 'function': 'Miner', 'color': 2},
            {'name': 'Sapphire C', 'function': 'Jeweler', 'color': 5},
        ])
        cls.domain = str([('id', 'in', cls.partners.ids)])
        cls.Piece = cls.env['sapphire.piece'].with_user(cls.user)

    def preview(self, **spec):
        return self.Piece.preview_data({'model': 'res.partner', 'domain': self.domain, **spec})

    def test_total(self):
        self.assertEqual(self.preview()['total'], 3)
        self.assertEqual(self.preview(measure='color:sum')['total'], 8)

    def test_groups_sorted_and_limited(self):
        data = self.preview(groupby='function', measure='color:sum')
        self.assertEqual([(row['label'], row['value']) for row in data['rows']], [('Jeweler', 5), ('Miner', 3)])
        self.assertFalse(data['truncated'])
        data = self.preview(groupby='function', measure='color:sum', limit=1, sort='value_asc')
        self.assertEqual([row['label'] for row in data['rows']], ['Miner'])
        self.assertTrue(data['truncated'])

    def test_group_domain_opens_its_records(self):
        for row in self.preview(groupby='create_date:month')['rows']:
            records = self.env['res.partner'].search([('id', 'in', self.partners.ids), *row['domain']])
            self.assertEqual(len(records), row['value'])

    def test_model_without_access(self):
        self.assertEqual(self.preview(model='ir.config_parameter', domain='[]'), {'status': 'no_access'})

    def test_filter_is_never_run(self):
        data = self.preview(domain="[('id', '=', __import__('os').getpid())]")
        self.assertEqual(data['status'], 'invalid')

    def test_invalid_pieces_are_not_saved(self):
        board = self.env['sapphire.board'].with_user(self.user).create({'name': 'Board'})
        for spec in (
            {'model': 'no.model'},
            {'model': 'res.partner', 'measure': 'name:sum'},
            {'model': 'res.partner', 'measure': 'color:array_agg'},
            {'model': 'res.partner', 'groupby': 'create_date'},
            {'model': 'res.partner', 'groupby': 'missing'},
            {'model': 'res.partner', 'domain': '[("missing", "=", 1)]'},
        ):
            with self.subTest(spec), self.assertRaises(ValidationError):
                self.Piece.create({'name': 'Piece', 'board_id': board.id, **spec})
