# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import format_date


class SapphireTask(models.Model):
    """ What a team has to do, beside the figures that it is about. Who can open the board marks it as done. """
    _name = 'sapphire.task'
    _description = "Sapphire Task"
    _order = 'is_done, sequence, id'

    piece_id = fields.Many2one('sapphire.piece', string="Piece", required=True, ondelete='cascade', index=True)
    name = fields.Char(string="Task", required=True, copy=True)
    sequence = fields.Integer(default=10)
    is_done = fields.Boolean(string="Done", copy=False)
    done_by_id = fields.Many2one('res.users', string="Done by", readonly=True, copy=False, ondelete='set null')
    done_on = fields.Datetime(string="Done on", readonly=True, copy=False)

    @api.constrains('piece_id')
    def _check_piece(self):
        if any(task.piece_id.piece_type != 'task' for task in self):
            raise ValidationError(self.env._("Only a task list has tasks."))

    def write(self, vals):
        if not self.env.su and 'piece_id' in vals:
            # The access of the origin is checked before and the one of the destination would not be
            self.env['sapphire.piece'].browse(vals['piece_id']).check_access('write')
        return super().write(vals)

    def set_done(self, is_done):
        """ Mark a task, also if the user can only view its board: the rest of the task cannot be changed. """
        self.ensure_one()
        self.check_access('read')
        is_done = bool(is_done)
        self.sudo().write({
            'is_done': is_done,
            'done_by_id': is_done and self.env.uid,
            'done_on': is_done and fields.Datetime.now(),
        })

    def _get_client_data(self, piece):
        return {
            'status': 'ok',
            'piece_type': 'task',
            'can_edit': piece.has_access('write'),
            'tasks': [{
                'id': task.id,
                'name': task.name,
                'is_done': task.is_done,
                'done_note': task.is_done and task.done_on and self.env._(
                    "%(user)s, %(date)s", user=task.sudo().done_by_id.name or '', date=format_date(self.env, task.done_on),
                ),
            } for task in self],
        }
