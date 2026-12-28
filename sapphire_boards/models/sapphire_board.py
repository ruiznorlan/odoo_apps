# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError

# Also to archive it: that takes the board away from everyone
SHARING_FIELDS = {'active', 'owner_id', 'company_id', 'reader_ids', 'reader_group_ids', 'editor_ids', 'editor_group_ids'}
MANAGER_GROUP = 'sapphire_boards.sapphire_boards_group_manager'


class SapphireBoard(models.Model):
    _name = 'sapphire.board'
    _description = "Sapphire Board"
    _order = 'name, id'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    owner_id = fields.Many2one(
        'res.users', string="Owner", required=True, default=lambda self: self.env.user,
        ondelete='restrict', index=True, copy=False, domain=[('share', '=', False)],
    )
    company_id = fields.Many2one(
        'res.company', string="Company", index='btree_not_null',
        help="Leave it empty to use the board in every company.",
    )
    reader_ids = fields.Many2many(
        'res.users', 'sapphire_board_reader_rel', 'board_id', 'user_id', string="Users who can view",
        copy=False, domain=[('share', '=', False)],
    )
    reader_group_ids = fields.Many2many(
        'res.groups', 'sapphire_board_reader_group_rel', 'board_id', 'group_id', string="Groups that can view", copy=False,
    )
    editor_ids = fields.Many2many(
        'res.users', 'sapphire_board_editor_rel', 'board_id', 'user_id', string="Users who can edit",
        copy=False, domain=[('share', '=', False)],
    )
    editor_group_ids = fields.Many2many(
        'res.groups', 'sapphire_board_editor_group_rel', 'board_id', 'group_id', string="Groups that can edit", copy=False,
    )
    piece_ids = fields.One2many('sapphire.piece', 'board_id', string="Pieces", copy=True)

    def write(self, vals):
        if not self.env.su and SHARING_FIELDS & vals.keys() and not all(board._can_share() for board in self):
            raise AccessError(self.env._("Only the owner of a board decides who can open it."))
        if not self.env.su and vals.get('company_id') and vals['company_id'] not in self.env.user.company_ids.ids:
            raise AccessError(self.env._("You do not belong to that company, and you would lose the board."))
        return super().write(vals)

    def _can_share(self):
        self.ensure_one()
        return self.sudo().owner_id == self.env.user or self.env.user.has_group(MANAGER_GROUP)

    def action_open(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('sapphire_boards.sapphire_board_action_open')
        return dict(action, name=self.name, context={'active_id': self.id})

    @api.readonly
    def get_board(self):
        """ Return what the client needs to draw the board, without the data of its pieces. """
        self.ensure_one()
        self.check_access('read')
        return {
            'id': self.id,
            'name': self.name,
            'can_edit': self.has_access('write'),
            'can_share': self._can_share(),
            'sources': self.env['sapphire.piece'].get_sources(),
            'pieces': [piece._get_client_values() for piece in self.piece_ids],
        }

    def save_layout(self, layout):
        """ Store the place of the pieces.

        :param dict layout: ``{piece id: {'x': , 'y': , 'w': , 'h': }}``; the pieces of other boards are ignored
        """
        self.ensure_one()
        self.check_access('write')
        for piece in self.piece_ids:
            place = layout.get(str(piece.id))
            if place:
                piece.write({name: int(place[name]) for name in ('x', 'y', 'w', 'h')})
