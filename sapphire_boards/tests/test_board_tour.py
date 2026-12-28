# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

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
        self.assertRecordValues(board, [{'style': 'bold', 'has_icons': False, 'has_trends': False}])
        self.assertEqual(board.piece_ids.options, {'color': 2})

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

    def test_piece_types(self):
        user = new_test_user(self.env, login='sapphire_tour', groups='base.group_user')
        costa_rica, panama = self.env.ref('base.cr'), self.env.ref('base.pa')
        partners = self.env['res.partner'].create([
            {'name': f'Sapphire {index}', 'country_id': country.id, 'function': function, 'color': color}
            for index, (country, function, color) in enumerate((
                (costa_rica, 'Miner', 2), (costa_rica, 'Jeweler', 3), (panama, 'Miner', -4),
            ), 1)
        ])
        spec = {'model': 'res.partner', 'domain': str([('id', 'in', partners.ids)])}
        pairs = {'groupby': 'country_id', 'groupby2': 'function'}
        pieces = [
            ('Goal', {'piece_type': 'goal', 'goal': 10, **spec}),
            ('Donut', {'piece_type': 'donut', 'groupby': 'country_id', **spec}),
            ('Pie', {'piece_type': 'pie', 'groupby': 'country_id', **spec}),
            ('Funnel', {'piece_type': 'funnel', 'groupby': 'country_id', **spec}),
            ('Area', {'piece_type': 'area', 'groupby': 'create_date:month', 'sort': 'group', **spec}),
            ('Scatter', {'piece_type': 'scatter', 'groupby': 'country_id', 'measure2': 'color:sum', **spec}),
            ('Heat map', {'piece_type': 'heatmap', **pairs, **spec}),
            ('Flow', {'piece_type': 'sankey', **pairs, **spec}),
            ('Map', {'piece_type': 'map', 'groupby': 'country_id', **spec}),
            ('To do', {'piece_type': 'task'}),
            ('Negatives', {'piece_type': 'donut', 'groupby': 'country_id', 'measure': 'color:sum', **spec}),
        ]
        # Four in each row, low enough for all of them to be on the screen and load
        board = self.env['sapphire.board'].create({
            'name': 'Types', 'owner_id': user.id,
            'piece_ids': [
                Command.create({'name': name, 'x': index % 4 * 6, 'y': index // 4 * 9, 'w': 6, 'h': 9, **values})
                for index, (name, values) in enumerate(pieces)
            ],
        })
        self.start_tour('/odoo/sapphire-boards', 'sapphire_boards_types', login='sapphire_tour')
        goal = board.piece_ids.filtered(lambda piece: piece.name == 'Goal')
        self.assertEqual(goal.goal, 20)
        self.assertEqual(goal.options, {'shape': 'gauge'})
        self.assertRecordValues(board.piece_ids.task_ids, [{'name': 'Call', 'is_done': True, 'done_by_id': user.id}])
        self.assertEqual(len(board.piece_ids.filtered(lambda piece: piece.piece_type == 'task')), 2)

    def test_share_board(self):
        user = new_test_user(self.env, login='sapphire_tour', groups='base.group_user,base.group_allow_export')
        template = {
            'id': 'contacts', 'name': 'People', 'description': 'Who they are', 'period': 'year',
            'pieces': [{
                'name': 'By country', 'model': 'res.partner', 'piece_type': 'bar', 'groupby': 'country_id', 'date_field': 'none',
                'x': 0, 'y': 0, 'w': 12, 'h': 12,
            }],
        }
        with patch.object(self.env.registry['sapphire.board'], '_get_templates', lambda self: [template]):
            self.start_tour('/odoo/sapphire-boards', 'sapphire_boards_share', login='sapphire_tour')
        boards = self.env['sapphire.board'].search([('owner_id', '=', user.id)], order='id')
        self.assertRecordValues(boards, [{'name': 'Imported', 'period': 'all'}])
        self.assertEqual(boards.piece_ids.mapped('name'), ['Contacts'])
