# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestBoardTour(HttpCase):

    def test_create_board(self):
        user = new_test_user(self.env, login='sapphire_tour', groups='base.group_user')
        self.start_tour('/odoo/sapphire-boards', 'sapphire_boards_create', login='sapphire_tour')
        board = self.env['sapphire.board'].search([('owner_id', '=', user.id)])
        self.assertEqual(board.name, 'Contacts of the company')
        self.assertEqual(
            [(piece.piece_type, piece.groupby, piece.x, piece.y) for piece in board.piece_ids],
            [('donut', 'country_id', 6, 0)],
        )

    def test_filter_board(self):
        user = new_test_user(self.env, login='sapphire_tour', groups='base.group_user')
        costa_rica, panama = self.env.ref('base.cr'), self.env.ref('base.pa')
        partners = self.env['res.partner'].create([
            {'name': f'Sapphire {index}', 'country_id': country.id}
            for index, country in enumerate((costa_rica, costa_rica, panama), 1)
        ])
        spec = {'model': 'res.partner', 'domain': str([('id', 'in', partners.ids)])}
        board = self.env['sapphire.board'].create({
            'name': 'Countries', 'owner_id': user.id,
            'piece_ids': [
                Command.create({'name': 'Total', 'compare': 'previous', **spec}),
                Command.create({'name': 'By country', 'piece_type': 'table', 'groupby': 'country_id', 'x': 8, **spec}),
                Command.create({'name': 'Chart', 'piece_type': 'bar', 'groupby': 'country_id', 'x': 16, **spec}),
            ],
        })
        self.start_tour('/odoo/sapphire-boards', 'sapphire_boards_filter', login='sapphire_tour')
        self.assertEqual(board.filters, [{'model': 'res.partner', 'field': 'country_id'}])
        self.assertEqual(board.refresh_minutes, 5)
