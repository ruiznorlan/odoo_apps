# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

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
            [('kpi', False, 0, 0), ('bar', 'country_id', 3, 0)],
        )
