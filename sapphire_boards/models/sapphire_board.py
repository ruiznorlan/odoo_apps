# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sapphire_piece_filter import AUTHOR_GROUP

# Also to archive it: that takes the board away from everyone
SHARING_FIELDS = {'active', 'owner_id', 'company_id', 'reader_ids', 'reader_group_ids', 'editor_ids', 'editor_group_ids'}
FILTER_TYPES = ('many2one', 'selection', 'boolean')
# How the board looks
LOOK_FIELDS = ('style', 'has_icons', 'has_trends')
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

    filters = fields.Json(help="What can be filtered in the whole board: a list with the model and the field of each one.")
    period = fields.Selection(
        [
            ('all', "All dates"), ('day', "Today"), ('week', "This week"), ('month', "This month"), ('quarter', "This quarter"),
            ('year', "This year"), ('last_30_days', "Last 30 days"), ('last_month', "Last month"),
            ('last_quarter', "Last quarter"), ('last_year', "Last year"),
        ],
        string="Opens with", required=True, default='all', help="The period of the board until the person viewing it chooses another one.",
    )
    style = fields.Selection(
        [('plain', "White"), ('soft', "Soft"), ('header', "Header"), ('bold', "Bold")], required=True, default='soft',
        help="Where the color of each piece is: only in its chart, in its whole background, behind its title, or in the "
             "whole background of the totals.",
    )
    has_icons = fields.Boolean(string="Icons", default=True, help="An icon beside the title of each piece.")
    has_trends = fields.Boolean(string="Trends", default=True, help="A small line in the indicators, with how they got to their figure.")
    refresh_minutes = fields.Integer(string="Update every (minutes)", help="0 to update only when the board is opened.")

    _refresh_minutes = models.Constraint(
        'CHECK (refresh_minutes BETWEEN 0 AND 1440)', "A board is updated at least once a day, or never.",
    )

    @api.constrains('filters')
    def _check_filters(self):
        for board in self:
            filters = board.filters or []
            if not isinstance(filters, list) or not all(isinstance(item, dict) and item.keys() == {'model', 'field'} for item in filters):
                raise ValidationError(self.env._("The filters of the board are not valid."))
            if any(item in filters[:index] for index, item in enumerate(filters)):
                raise ValidationError(self.env._("The board has the same filter twice."))
            for item in filters:
                if not self._get_filter_field(item):
                    raise ValidationError(self.env._("The board cannot be filtered by “%s”.", item['field']))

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
            'can_delete': self.has_access('unlink'),
            'is_author': self.env.user.has_group(AUTHOR_GROUP),
            'sources': self.env['sapphire.piece'].get_sources(),
            'pieces': [piece._get_client_values() for piece in self.piece_ids],
            'filters': self._describe_filters(self.filters or []),
            'refresh_minutes': self.refresh_minutes,
            'period': self.period,
            **{name: self[name] for name in LOOK_FIELDS},
            'can_export': self.env.user.has_group('base.group_allow_export'),
        }

    @api.readonly
    def get_filter_candidates(self):
        """ Return what the pieces of a board can be filtered by, that is not a filter yet. """
        self.ensure_one()
        self.check_access('read')
        filters = [
            {'model': name, 'field': group['id']}
            for name in dict.fromkeys(self.piece_ids.mapped('model'))
            for group in (self.env['sapphire.piece'].describe_model(name) or {'groups': []})['groups']
            if group['type'] in FILTER_TYPES and group['id'] not in models.MAGIC_COLUMNS
        ]
        # The customer of the orders is also the one of the invoices

        def get_key(item):
            return (item['relation'], item['field']) if item['relation'] else (item['model'], item['field'])

        known = {get_key(item) for item in self._describe_filters(self.filters or [])}
        # What the board already shows is what it will most likely be filtered by
        shown = {(piece.model, piece.groupby) for piece in self.piece_ids}
        filters.sort(key=lambda item: (item['model'], item['field']) not in shown)
        candidates = {}
        for item in self._describe_filters(filters):
            if get_key(item) not in known:
                candidates.setdefault(get_key(item), item)
        labels = [item['label'] for item in candidates.values()]
        for item in candidates.values():
            if labels.count(item['label']) > 1:
                item['label'] = f"{item['label']} ({self.env['ir.model'].sudo()._get(item['model']).name})"
        return list(candidates.values())

    def add_filter(self, model, field):
        """ Add a filter and return those that the user can use. The others are not lost. """
        self.ensure_one()
        item = {'model': model, 'field': field}
        self.filters = self._get_other_filters(item) + [item]
        return self._describe_filters(self.filters)

    def remove_filter(self, model, field):
        self.ensure_one()
        self.filters = self._get_other_filters({'model': model, 'field': field})
        return self._describe_filters(self.filters)

    def _get_other_filters(self, item):
        """ Return the rest of the filters, also those that the user cannot see but not those of a removed application. """
        return [other for other in self.filters or [] if other != item and self._get_filter_field(other)]

    @api.model
    def _get_filter_field(self, item):
        """ Return the field of a filter, or ``None`` if a board cannot be filtered by it. """
        Model = self.env.get(item['model']) if isinstance(item['model'], str) else None
        field = Model._fields.get(item['field']) if Model is not None and isinstance(item['field'], str) else None
        return field if field and field.store and field.type in FILTER_TYPES else None

    def _describe_filters(self, filters):
        """ Return what the client needs to offer some filters, without those that the user cannot read. """
        result = []
        for item in filters:
            field = self._get_filter_field(item)
            if not field:
                continue
            Model = self.env[item['model']]
            if not Model.has_access('read') or not Model._has_field_access(field, 'read'):
                continue
            options = False
            if field.type == 'selection':
                options = [list(option) for option in field._description_selection(self.env)]
            elif field.type == 'boolean':
                options = [[True, self.env._("Yes")], [False, self.env._("No")]]
            result.append({
                'model': item['model'],
                'field': item['field'],
                'label': field._description_string(self.env),
                'relation': field.type == 'many2one' and field.comodel_name,
                'options': options,
            })
        return result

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
