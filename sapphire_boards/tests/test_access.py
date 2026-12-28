# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from psycopg2.errors import CheckViolation

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestAccess(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.owner, cls.reader, cls.editor, cls.group_reader, cls.stranger = [
            new_test_user(cls.env, login=f'sapphire_{login}', groups='base.group_user')
            for login in ('owner', 'reader', 'editor', 'group_reader', 'stranger')
        ]
        cls.manager = new_test_user(
            cls.env, login='sapphire_manager', groups='sapphire_boards.sapphire_boards_group_manager',
        )
        cls.group = cls.env['res.groups'].create({
            'name': 'Sapphire test group',
            'user_ids': [Command.link(cls.group_reader.id)],
        })
        board = cls.env['sapphire.board'].with_user(cls.owner).create({
            'name': 'Shared board',
            'reader_ids': [Command.link(cls.reader.id)],
            'editor_ids': [Command.link(cls.editor.id)],
            'reader_group_ids': [Command.link(cls.group.id)],
        })
        piece = cls.env['sapphire.piece'].with_user(cls.owner).create({
            'name': 'Partners', 'board_id': board.id, 'model': 'res.partner',
        })
        # Bound to the superuser, to set up and to check the results
        cls.board = cls.env['sapphire.board'].browse(board.id)
        cls.piece = cls.env['sapphire.piece'].browse(piece.id)

    def as_user(self, records, user):
        self.env.invalidate_all()
        return records.with_user(user)

    def piece_values(self, board, **values):
        return {'name': 'New piece', 'board_id': board.id, 'model': 'res.partner', **values}

    def test_stranger_sees_nothing(self):
        for record in (self.board, self.piece):
            with self.subTest(record._name):
                with self.assertRaises(AccessError):
                    self.as_user(record, self.stranger).read(['name'])
                found = self.as_user(record.browse(), self.stranger).search([('id', '=', record.id)])
                self.assertFalse(found)
        with self.assertRaises(AccessError):
            self.as_user(self.board, self.stranger).get_board()
        with self.assertRaises(AccessError):
            self.as_user(self.piece, self.stranger).get_data()

    def test_readers_only_read(self):
        layout = {str(self.piece.id): {'x': 1, 'y': 1, 'w': 2, 'h': 2}}
        for user in (self.reader, self.group_reader):
            with self.subTest(user.login):
                data = self.as_user(self.board, user).get_board()
                self.assertFalse(data['can_edit'])
                self.assertFalse(data['can_share'])
                self.assertFalse(data['can_delete'])
                self.assertEqual(self.as_user(self.piece, user).get_data()['status'], 'ok')
                with self.assertRaises(AccessError):
                    self.as_user(self.board, user).write({'name': 'Changed'})
                with self.assertRaises(AccessError):
                    self.as_user(self.board, user).write({'style': 'bold'})
                with self.assertRaises(AccessError):
                    self.as_user(self.board, user).unlink()
                with self.assertRaises(AccessError):
                    self.as_user(self.piece, user).write({'name': 'Changed'})
                with self.assertRaises(AccessError):
                    self.as_user(self.piece, user).unlink()
                with self.assertRaises(AccessError):
                    self.as_user(self.piece.browse(), user).create(self.piece_values(self.board))
                with self.assertRaises(AccessError):
                    self.as_user(self.board, user).save_layout(layout)

    def test_editor_changes_the_board(self):
        self.as_user(self.board, self.editor).write({'name': 'Changed by editor'})
        self.assertEqual(self.board.name, 'Changed by editor')
        piece = self.as_user(self.piece.browse(), self.editor).create(self.piece_values(self.board))
        self.as_user(piece, self.editor).write({'name': 'Changed piece'})
        self.assertEqual(piece.sudo().name, 'Changed piece')
        self.as_user(self.board, self.editor).save_layout({str(piece.id): {'x': 2, 'y': 3, 'w': 5, 'h': 6}})
        self.assertRecordValues(piece.sudo(), [{'x': 2, 'y': 3, 'w': 5, 'h': 6}])
        # The whole width, and not one column more
        self.as_user(self.board, self.editor).save_layout({str(piece.id): {'x': 0, 'y': 0, 'w': 24, 'h': 200}})
        with self.assertRaises(CheckViolation), mute_logger('odoo.sql_db'), self.cr.savepoint():
            self.as_user(self.board, self.editor).save_layout({str(piece.id): {'x': 1, 'y': 0, 'w': 24, 'h': 6}})
            piece.sudo().flush_recordset()
        self.as_user(piece, self.editor).unlink()
        self.assertFalse(piece.sudo().exists())
        with self.assertRaises(AccessError):
            self.as_user(self.board, self.editor).unlink()
        self.assertTrue(self.board.exists())

    def test_look_of_the_board(self):
        look = {'style': 'soft', 'has_icons': True, 'has_trends': True}
        self.assertEqual({name: self.as_user(self.board, self.reader).get_board()[name] for name in look}, look)
        look = {'style': 'header', 'has_icons': False, 'has_trends': False}
        self.as_user(self.board, self.editor).write(look)
        self.assertEqual({name: self.as_user(self.board, self.reader).get_board()[name] for name in look}, look)

    def test_owner_keeps_the_board_in_a_company_of_theirs(self):
        company = self.env['res.company'].create({'name': 'Sapphire other company'})
        board = self.as_user(self.board, self.owner)
        with self.assertRaises(AccessError):
            board.write({'company_id': company.id})
        board.write({'company_id': self.owner.company_id.id})

    def test_editor_does_not_share(self):
        company = self.env['res.company'].create({'name': 'Sapphire other company'})
        self.editor.company_ids = [Command.link(company.id)]
        for field, value in (
            ('active', False),
            ('owner_id', self.editor.id),
            ('company_id', company.id),
            ('reader_ids', [Command.link(self.stranger.id)]),
            ('reader_group_ids', [Command.clear()]),
            ('editor_ids', [Command.link(self.stranger.id)]),
            ('editor_group_ids', [Command.link(self.group.id)]),
        ):
            with self.subTest(field), self.assertRaises(AccessError):
                self.as_user(self.board, self.editor).write({field: value})

    def test_owner_shares_and_deletes(self):
        self.as_user(self.board, self.owner).write({'reader_ids': [Command.link(self.stranger.id)]})
        self.assertEqual(self.as_user(self.board, self.stranger).get_board()['id'], self.board.id)
        self.assertTrue(self.as_user(self.board, self.owner).get_board()['can_delete'])
        self.as_user(self.board, self.owner).unlink()
        self.assertFalse(self.board.exists())
        self.assertFalse(self.piece.exists())

    def test_owner_of_a_new_board(self):
        for user in (self.owner, self.reader, self.editor, self.group_reader, self.stranger):
            with self.subTest(user.login), self.assertRaises(AccessError):
                self.as_user(self.board.browse(), user).create({'name': 'Forged', 'owner_id': self.manager.id})
        board = self.as_user(self.board.browse(), self.manager).create({'name': 'Given', 'owner_id': self.stranger.id})
        self.assertEqual(board.sudo().owner_id, self.stranger)

    def test_manager_manages_every_board(self):
        data = self.as_user(self.board, self.manager).get_board()
        self.assertTrue(data['can_edit'])
        self.assertTrue(data['can_share'])
        self.assertTrue(data['can_delete'])
        self.as_user(self.board, self.manager).write({'name': 'Changed by manager'})
        self.as_user(self.piece, self.manager).write({'name': 'Changed by manager'})
        self.as_user(self.board, self.manager).write({'reader_ids': [Command.link(self.stranger.id)]})
        self.assertIn(self.stranger, self.board.reader_ids)
        self.as_user(self.board, self.manager).unlink()
        self.assertFalse(self.board.exists())

    def test_pieces_stay_out_of_foreign_boards(self):
        board = self.as_user(self.board.browse(), self.stranger).create({'name': 'Own board'})
        piece = self.as_user(self.piece.browse(), self.stranger).create(self.piece_values(board))
        with self.assertRaises(AccessError):
            self.as_user(piece, self.stranger).write({'board_id': self.board.id})
        self.assertEqual(piece.sudo().board_id.id, board.id)
        with self.assertRaises(AccessError):
            self.as_user(self.piece.browse(), self.stranger).create(self.piece_values(self.board))

    def test_layout_ignores_foreign_pieces(self):
        board = self.as_user(self.board.browse(), self.owner).create({'name': 'Second board'})
        place = {'x': self.piece.x, 'y': self.piece.y, 'w': self.piece.w, 'h': self.piece.h}
        self.as_user(board, self.owner).save_layout({str(self.piece.id): {'x': 3, 'y': 4, 'w': 5, 'h': 6}})
        self.env.invalidate_all()
        self.assertRecordValues(self.piece, [place])

    def test_copy_belongs_to_who_copies(self):
        self.board.editor_group_ids = self.group
        copy = self.as_user(self.board, self.reader).copy()
        self.env.invalidate_all()
        copy = copy.sudo()
        self.assertEqual(copy.owner_id, self.reader)
        self.assertEqual(copy.piece_ids.mapped('name'), ['Partners'])
        self.assertNotEqual(copy.piece_ids, self.piece)
        self.assertFalse(copy.reader_ids)
        self.assertFalse(copy.editor_ids)
        self.assertFalse(copy.reader_group_ids)
        self.assertFalse(copy.editor_group_ids)

    def test_data_of_a_model_without_access(self):
        piece = self.piece.create(self.piece_values(self.board, model='ir.config_parameter'))
        self.assertEqual(self.as_user(piece, self.reader).get_data(), {'status': 'no_access'})

    def test_data_follows_record_restrictions(self):
        categories = self.env['res.partner.category'].create([{'name': 'Visible'}, {'name': 'Hidden'}])
        self.env['ir.access'].create({
            'name': 'Only visible categories (test)',
            'model_id': self.env['ir.model']._get_id('res.partner.category'),
            'operation': 'r',
            'domain': "[('name', '=', 'Visible')]",
        })
        piece = self.piece.create(self.piece_values(
            self.board, model='res.partner.category', domain=str([('id', 'in', categories.ids)]),
        ))
        data = self.as_user(piece, self.reader).get_data()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['total'], 1)

    def test_board_of_another_company(self):
        company = self.env['res.company'].create({'name': 'Sapphire company B'})
        self.board.company_id = company
        self.editor.company_ids = [Command.link(company.id)]
        # The same sharing opens the board to who has the company
        self.assertEqual(self.as_user(self.board, self.editor).get_board()['id'], self.board.id)
        for record in (self.board, self.piece):
            with self.subTest(record._name):
                with self.assertRaises(AccessError):
                    self.as_user(record, self.reader).read(['name'])
                self.assertFalse(self.as_user(record.browse(), self.reader).search([('id', '=', record.id)]))
        with self.assertRaises(AccessError):
            self.as_user(self.board, self.reader).get_board()
        with self.assertRaises(AccessError):
            self.as_user(self.piece, self.reader).get_data()

    def test_preview_without_boards(self):
        Piece = self.as_user(self.piece.browse(), self.stranger)
        self.assertEqual(Piece.preview_data({'model': 'ir.config_parameter'}), {'status': 'no_access'})
        self.assertEqual(Piece.preview_data({'model': 'res.partner'})['status'], 'ok')
