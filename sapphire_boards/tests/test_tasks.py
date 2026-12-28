# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestTasks(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.owner, cls.reader, cls.editor, cls.stranger = [
            new_test_user(cls.env, login=f'sapphire_{login}', groups='base.group_user')
            for login in ('owner', 'reader', 'editor', 'stranger')
        ]
        board = cls.env['sapphire.board'].with_user(cls.owner).create({
            'name': 'Shared board',
            'reader_ids': [Command.link(cls.reader.id)],
            'editor_ids': [Command.link(cls.editor.id)],
        })
        piece = cls.env['sapphire.piece'].with_user(cls.owner).create({
            'name': 'To do', 'board_id': board.id, 'piece_type': 'task',
        })
        task = cls.env['sapphire.task'].with_user(cls.owner).create({'piece_id': piece.id, 'name': 'Call'})
        # Bound to the superuser, to set up and to check the results
        cls.board = cls.env['sapphire.board'].browse(board.id)
        cls.piece = cls.env['sapphire.piece'].browse(piece.id)
        cls.task = cls.env['sapphire.task'].browse(task.id)

    def as_user(self, records, user):
        self.env.invalidate_all()
        return records.with_user(user)

    def test_readers_mark_tasks(self):
        data = self.as_user(self.piece, self.reader).get_data()
        self.assertEqual(data['status'], 'ok')
        self.assertFalse(data['can_edit'])
        self.assertEqual([(task['name'], task['is_done']) for task in data['tasks']], [('Call', False)])
        self.as_user(self.task, self.reader).set_done(True)
        self.env.invalidate_all()
        self.assertTrue(self.task.is_done)
        self.assertEqual(self.task.done_by_id, self.reader)
        self.assertTrue(self.task.done_on)
        self.as_user(self.task, self.reader).set_done(False)
        self.env.invalidate_all()
        self.assertFalse(self.task.is_done)
        self.assertFalse(self.task.done_by_id)
        self.assertFalse(self.task.done_on)

    def test_readers_do_not_change_tasks(self):
        with self.assertRaises(AccessError):
            self.as_user(self.task.browse(), self.reader).create({'piece_id': self.piece.id, 'name': 'New'})
        for values in ({'name': 'Changed'}, {'is_done': True}):
            with self.subTest(values), self.assertRaises(AccessError):
                self.as_user(self.task, self.reader).write(values)
        with self.assertRaises(AccessError):
            self.as_user(self.task, self.reader).unlink()

    def test_stranger_does_not_reach_tasks(self):
        with self.assertRaises(AccessError):
            self.as_user(self.task, self.stranger).read(['name'])
        with self.assertRaises(AccessError):
            self.as_user(self.task, self.stranger).set_done(True)
        with self.assertRaises(AccessError):
            self.as_user(self.piece, self.stranger).get_data()
        self.assertFalse(self.task.sudo().is_done)

    def test_editor_changes_tasks(self):
        task = self.as_user(self.task.browse(), self.editor).create({'piece_id': self.piece.id, 'name': 'New'})
        self.as_user(task, self.editor).write({'name': 'Renamed'})
        self.assertEqual(task.sudo().name, 'Renamed')
        board = self.env['sapphire.board'].with_user(self.stranger).create({'name': 'Foreign'})
        foreign = self.env['sapphire.piece'].with_user(self.stranger).create({
            'name': 'Theirs', 'board_id': board.id, 'piece_type': 'task',
        })
        with self.assertRaises(AccessError):
            self.as_user(task, self.editor).write({'piece_id': foreign.id})
        self.assertEqual(task.sudo().piece_id, self.piece)
        self.as_user(task, self.editor).unlink()
        self.assertFalse(task.sudo().exists())

    def test_only_task_lists_have_tasks(self):
        piece = self.piece.create({'name': 'Total', 'board_id': self.board.id, 'model': 'res.partner'})
        with self.assertRaises(ValidationError):
            self.task.create({'piece_id': piece.id, 'name': 'New'})
        with self.assertRaises(ValidationError):
            self.task.piece_id = piece

    def test_copy_of_the_board_starts_unmarked(self):
        self.as_user(self.task, self.reader).set_done(True)
        copy = self.as_user(self.board, self.owner).copy()
        self.env.invalidate_all()
        task = copy.sudo().piece_ids.task_ids
        self.assertNotEqual(task, self.task)
        self.assertRecordValues(task, [{'name': 'Call', 'is_done': False, 'done_by_id': False, 'done_on': False}])

    def test_tasks_leave_with_their_piece(self):
        self.as_user(self.piece, self.owner).unlink()
        self.assertFalse(self.task.exists())

    def test_pieces_without_data(self):
        self.assertFalse(self.piece.model)
        with self.assertRaises(ValidationError):
            self.piece.create({'name': 'Total', 'board_id': self.board.id, 'piece_type': 'kpi'})
        board = self.as_user(self.board, self.owner)
        self.assertEqual([piece['piece_type'] for piece in board.get_board()['pieces']], ['task'])
        self.assertEqual(board.get_filter_candidates(), [])

    def test_copy_a_list_that_shows_something_else(self):
        self.piece.write({'piece_type': 'kpi', 'model': 'res.partner'})
        copy = self.board.copy()
        self.assertFalse(copy.piece_ids.task_ids)
        # They are still there if it is a list again
        self.assertEqual(self.piece.task_ids, self.task)
