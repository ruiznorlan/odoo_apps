# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

AUTHOR = 'sapphire_boards.sapphire_boards_group_author'
SHARING = ('reader_ids', 'reader_group_ids', 'editor_ids', 'editor_group_ids')


@tagged('post_install', '-at_install')
class TestBoardTransfer(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.owner, cls.other, cls.stranger = [
            new_test_user(cls.env, login=f'sapphire_{login}', groups='base.group_user')
            for login in ('owner', 'other', 'stranger')
        ]
        cls.author = new_test_user(cls.env, login='sapphire_author', groups=AUTHOR)

    def boards(self, user):
        return self.env['sapphire.board'].with_user(user)

    def count(self, model):
        return self.env[model].sudo().with_context(active_test=False).search_count([])

    def board(self, user, *pieces, **values):
        board = self.boards(user).create({'name': 'Board', **values})
        for piece in pieces:
            self.env['sapphire.piece'].with_user(user).create({'board_id': board.id, **piece})
        return board

    def content(self, pieces=(), **values):
        return json.dumps({'sapphire_boards': 1, 'name': 'Imported', 'pieces': list(pieces), **values})

    def piece_data(self, **values):
        return {'name': 'Good', 'model': 'res.partner', 'x': 0, 'y': 0, 'w': 8, 'h': 7, **values}

    def import_board(self, user, content, **kwargs):
        result = self.boards(user).import_board(content, **kwargs)
        return self.boards(user).browse(result['id']), result['notes']

    def source(self):
        return self.env['sapphire.source'].with_user(self.author).create({
            'name': 'Secret source', 'source_type': 'sql', 'query': 'SELECT 1 AS secret_total',
            'column_ids': [Command.create({'name': 'secret_total', 'label': 'Total', 'column_type': 'integer'})],
        })

    def source_data(self, key):
        return {
            'key': key, 'name': 'Brought source', 'source_type': 'sql', 'text': 'SELECT 2 AS total',
            'columns': [{'name': 'total', 'label': 'Total', 'column_type': 'integer'}],
        }

    def test_round_trip(self):
        board = self.board(
            self.owner,
            {'name': 'Total', 'model': 'res.partner', 'compare': 'year', 'x': 0, 'y': 0, 'w': 8, 'h': 7},
            {
                'name': 'Bars', 'model': 'res.partner', 'piece_type': 'bar', 'groupby': 'country_id', 'limit': 5,
                'domain': "[('is_company', '=', True)]", 'options': {'color': 2, 'labels': True, 'unit': 'u'},
                'x': 8, 'y': 0, 'w': 16, 'h': 15,
            },
            {
                'name': 'Tasks', 'piece_type': 'task', 'model': False, 'x': 0, 'y': 15, 'w': 8, 'h': 10,
                'task_ids': [Command.create({'name': 'First', 'sequence': 1}), Command.create({'name': 'Second', 'sequence': 2})],
            },
            period='month', refresh_minutes=15, style='bold', has_icons=False, has_trends=False, filters=[{'model': 'res.partner', 'field': 'country_id'}],
            reader_ids=[Command.link(self.stranger.id)],
        )
        exported = board.export_board()
        self.assertFalse(exported['left_out'])
        data = exported['data']
        self.assertEqual(set(data), {
            'sapphire_boards', 'name', 'period', 'refresh_minutes', 'style', 'has_icons', 'has_trends', 'filters', 'pieces',
        })
        self.assertNotIn('shares_total', json.dumps(data))
        self.assertEqual(data['pieces'][-1]['tasks'], ['First', 'Second'])
        copy, notes = self.import_board(self.other, json.dumps(data))
        self.assertFalse(notes)
        self.assertEqual(copy.sudo().owner_id, self.other)
        self.assertEqual(copy.export_board()['data'], data)

    def test_look_of_an_imported_board(self):
        usual = {'style': 'soft', 'has_icons': True, 'has_trends': True}
        for look in ({}, {'style': 'neon', 'has_icons': 'yes', 'has_trends': 0}, {'style': ['bold'], 'has_icons': None}):
            with self.subTest(look):
                board, notes = self.import_board(self.other, self.content([self.piece_data()], **look))
                self.assertFalse(notes)
                self.assertRecordValues(board, [usual])

    def test_import_is_not_shared(self):
        board = self.board(
            self.author, {'name': 'Total', 'model': 'res.partner', 'shares_total': True},
            reader_ids=[Command.link(self.stranger.id)],
            reader_group_ids=[Command.link(self.env.ref('base.group_user').id)],
        )
        data = board.export_board()['data']
        extra = {
            'owner_id': self.stranger.id, 'company_id': self.env.company.id, 'shares_total': True,
            'total_user_id': self.author.id, **{name: [self.stranger.id] for name in SHARING},
        }
        data.update(extra)
        data['pieces'][0].update(extra)
        copy, notes = self.import_board(self.author, json.dumps(data))
        self.assertFalse(notes)
        copy = copy.sudo()
        self.assertEqual(copy.owner_id, self.author)
        self.assertFalse(copy.company_id)
        for name in SHARING:
            self.assertFalse(copy[name], name)
        self.assertRecordValues(copy.piece_ids, [{'shares_total': False, 'total_user_id': False}])

    def test_rejected_files(self):
        valid = self.content([self.piece_data()])
        source = self.source_data('source:1')
        cases = {
            'not text': valid.encode(),
            'too long': valid + ' ' * 1_000_000,
            'not json': 'board',
            'list': '[]',
            'empty': '{}',
            'version 2': self.content(sapphire_boards=2),
            'version true': self.content(sapphire_boards=True),
            'empty name': self.content(name=' '),
            'NUL in name': self.content(name='a\u0000b'),
            'half a character in name': self.content(name='a\ud800'),
            'long name': self.content(name='a' * 201),
            'no pieces': json.dumps({'sapphire_boards': 1, 'name': 'Imported'}),
            '101 pieces': self.content([self.piece_data()] * 101),
            'piece without name': self.content([self.piece_data(name='')]),
            'NaN': self.content([self.piece_data(goal=float('nan'))]),
            'nested': '[' * 100_000 + ']' * 100_000,
            'unknown source type': self.content(sources=[{**source, 'source_type': 'shell'}]),
        }
        count = self.count('sapphire.board')
        for name, content in cases.items():
            with self.subTest(name):
                with self.assertRaises(UserError):
                    self.boards(self.author).import_board(content)
                self.assertEqual(self.count('sapphire.board'), count)

    def test_bad_pieces_are_left_out(self):
        cases = {
            'unknown model': {'model': 'no.model'},
            'code as domain': {'domain': "__import__('os').system('true')"},
            'unknown field in domain': {'domain': "[('no_field', '=', 1)]"},
            'unknown measure': {'measure': 'no_field:sum'},
            'no width': {'w': 0},
            'out of the board': {'x': 23, 'w': 5},
            'boolean place': {'x': True},
            'too low': {'y': 10001},
            'negative limit': {'limit': -1},
            'huge limit': {'limit': 10 ** 30},
            'text goal': {'goal': 'much'},
            'options not a dictionary': {'options': 'red'},
            'NUL in options': {'options': {'unit': '\u0000'}},
            'half a character in options': {'options': {'unit': '\ud800'}},
            'nested options': {'options': {'unit': json.loads('[' * 900 + ']' * 900)}},
            'unknown type': {'piece_type': 'radar'},
            'tasks not text': {'piece_type': 'task', 'tasks': [1]},
        }
        for name, values in cases.items():
            with self.subTest(name):
                content = self.content([self.piece_data(**{'name': name, **values}), self.piece_data()])
                board, notes = self.import_board(self.other, content)
                self.assertEqual(board.sudo().piece_ids.mapped('name'), ['Good'])
                self.assertEqual(len(notes), 1)
                self.assertIn(name, notes[0])

    def test_infinite_number_of_a_file(self):
        # Python reads it as infinite, although it is written as a number
        content = self.content([self.piece_data(name='Infinite', options={'color': 7})]).replace('7', '1e999')
        board, notes = self.import_board(self.other, content)
        self.assertFalse(board.piece_ids)
        self.assertEqual(len(notes), 1)

    def test_repeated_filter(self):
        item = {'model': 'res.partner', 'field': 'country_id'}
        board, notes = self.import_board(self.other, self.content(filters=[item, item]))
        self.assertEqual((board.filters, notes), ([item], []))
        with self.assertRaises(ValidationError):
            board.filters = [item, item]

    def test_records_of_another_database(self):
        for domain, is_told in (
            ("[('country_id', '=', 5)]", True),
            ("[('category_id', 'in', [5, 6])]", True),
            ("[('id', '=', 5)]", True),
            ("[('country_id.name', '=', 'Panama')]", False),
            ("[('country_id', '!=', False)]", False),
            ("[('color', '=', 5)]", False),
        ):
            with self.subTest(domain):
                board, notes = self.import_board(self.other, self.content([self.piece_data(domain=domain)]))
                self.assertEqual((len(board.piece_ids), len(notes)), (1, int(is_told)))

    def test_data_without_access(self):
        for model in ('ir.config_parameter', 'ir.cron'):
            with self.subTest(model):
                board, _notes = self.import_board(self.other, self.content([self.piece_data(model=model)]))
                for piece in board.piece_ids:
                    self.assertEqual(piece.get_data(), {'status': 'no_access'})

    def test_only_authors_bring_sources(self):
        content = self.content([self.piece_data(model='source:1')], sources=[self.source_data('source:1')])
        count = self.count('sapphire.source')
        for accepts in (False, True):
            with self.subTest(accepts=accepts):
                board, notes = self.import_board(self.other, content, accepts_sources=accepts)
                self.assertFalse(board.sudo().piece_ids)
                self.assertEqual(len(notes), 1)
                self.assertEqual(self.count('sapphire.source'), count)

    def test_source_of_this_database_is_not_taken(self):
        key = self.source()._get_key()
        for user in (self.other, self.author):
            with self.subTest(user.login):
                board, notes = self.import_board(user, self.content([self.piece_data(model=key)]))
                self.assertFalse(board.sudo().piece_ids)
                self.assertEqual(len(notes), 1)

    def test_author_reads_the_sources_first(self):
        content = self.content([self.piece_data(model='source:1')], sources=[self.source_data('source:1')])
        counts = self.count('sapphire.board'), self.count('sapphire.source')
        expected = {'sources': [{'name': 'Brought source', 'source_type': 'sql', 'text': 'SELECT 2 AS total'}]}
        for accepts in (False, 'yes', 1):
            with self.subTest(accepts=accepts):
                self.assertEqual(self.boards(self.author).import_board(content, accepts_sources=accepts), expected)
                self.assertEqual((self.count('sapphire.board'), self.count('sapphire.source')), counts)
        board, notes = self.import_board(self.author, content, accepts_sources=True)
        self.assertFalse(notes)
        source = self.env['sapphire.source'].search([('name', '=', 'Brought source')])
        self.assertEqual(board.piece_ids.model, source._get_key())
        self.assertFalse(source.reader_ids)
        self.assertFalse(source.reader_group_ids)

    def test_export_of_a_source(self):
        source = self.source()
        source.reader_ids = self.other
        board = self.board(
            self.author, {'name': 'From source', 'model': source._get_key()}, reader_ids=[Command.link(self.other.id)],
        )
        result = board.with_user(self.other).export_board()
        self.assertEqual(result['left_out'], ['From source'])
        self.assertNotIn('secret_total', json.dumps(result))
        result = board.export_board()
        self.assertFalse(result['left_out'])
        self.assertEqual(result['data']['sources'][0]['text'], 'SELECT 1 AS secret_total')
        self.assertEqual(result['data']['pieces'][0]['model'], result['data']['sources'][0]['key'])

    def test_export_of_a_foreign_board(self):
        board = self.board(self.owner)
        with self.assertRaises(AccessError):
            board.with_user(self.stranger).export_board()

    def test_templates(self):
        templates = [
            {'id': key, 'name': key, 'description': key, 'pieces': [self.piece_data(model=model)]}
            for key, model in (('partners', 'res.partner'), ('parameters', 'ir.config_parameter'))
        ]
        Board = self.boards(self.other)
        with patch.object(self.registry['sapphire.board'], '_get_templates', lambda board: templates):
            self.assertEqual(Board.get_templates(), [{'id': 'partners', 'name': 'partners', 'description': 'partners'}])
            board = Board.browse(Board.create_from_template('partners'))
            self.assertEqual(board.piece_ids.mapped('name'), ['Good'])
            with self.assertRaises(UserError):
                Board.create_from_template('unknown')

    def test_period_and_export_right(self):
        board = self.board(self.owner, period='quarter')
        values = board.get_board()
        self.assertEqual((values['period'], values['can_export']), ('quarter', False))
        self.owner.group_ids = [Command.link(self.env.ref('base.group_allow_export').id)]
        self.assertTrue(board.get_board()['can_export'])
