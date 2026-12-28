# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

COLUMNS = 12
DEFAULT_LIMIT = 100
MAX_LIMIT = 500
DATE_GRANULARITIES = ('day', 'week', 'month', 'quarter', 'year')
MEASURE_FUNCTIONS = ('sum', 'avg', 'min', 'max')
MEASURE_TYPES = ('integer', 'float', 'monetary')
GROUP_TYPES = ('many2one', 'selection', 'boolean', 'char', 'date', 'datetime')
# What the client sends to preview a piece that is not saved
SPEC_FIELDS = ('piece_type', 'model', 'domain', 'measure', 'groupby', 'limit', 'sort')


class SapphirePiece(models.Model):
    _name = 'sapphire.piece'
    _description = "Sapphire Piece"
    _order = 'board_id, y, x, id'

    name = fields.Char(string="Title", required=True)
    board_id = fields.Many2one('sapphire.board', string="Board", required=True, ondelete='cascade', index=True)
    piece_type = fields.Selection(
        [('kpi', "Indicator"), ('bar', "Bars"), ('line', "Lines"), ('pie', "Pie"), ('table', "Table")],
        string="Shown as", required=True, default='kpi',
    )
    # A name instead of a link to ir.model, that employees cannot read
    model = fields.Char(string="Data", required=True)
    domain = fields.Char(string="Filter", required=True, default='[]')
    measure = fields.Char(required=True, default='__count', help="A field and how to add it up, such as amount_total:sum.")
    groupby = fields.Char(string="Split by", help="A field, with its period if it is a date, such as date_order:month.")
    limit = fields.Integer(help="Only the first groups. 0 means all of them.")
    sort = fields.Selection(
        [('value', "Highest first"), ('value_asc', "Lowest first"), ('group', "By name or date")],
        required=True, default='value',
    )
    x = fields.Integer()
    y = fields.Integer()
    w = fields.Integer(default=4)
    h = fields.Integer(default=4)

    _place = models.Constraint(
        'CHECK (x >= 0 AND y >= 0 AND h BETWEEN 1 AND 50 AND w >= 1 AND x + w <= 12)',
        "The piece is outside of the board.",
    )

    @api.constrains('model', 'domain', 'measure', 'groupby')
    def _check_spec(self):
        for piece in self:
            piece._check_model_spec(piece._get_spec())

    def write(self, vals):
        if not self.env.su and 'board_id' in vals:
            # The access of the origin is checked before and the one of the destination would not be
            self.env['sapphire.board'].browse(vals['board_id']).check_access('write')
        return super().write(vals)

    # -------------------------------------------------------------------------
    # Client
    # -------------------------------------------------------------------------

    def _get_spec(self):
        self.ensure_one()
        return {name: self[name] for name in SPEC_FIELDS}

    def _get_client_values(self):
        return {'id': self.id, 'name': self.name, **self._get_spec(), **{name: self[name] for name in 'xywh'}}

    @api.readonly
    def get_data(self):
        """ Return the data of a piece with the access rights of who looks at it. """
        self.ensure_one()
        self.check_access('read')
        return self._read_data(self._get_spec())

    @api.model
    @api.readonly
    def preview_data(self, spec):
        """ Return the data of a piece that is not saved yet. """
        self.browse().check_access('read')
        spec = {'domain': '[]', 'measure': '__count', 'groupby': False, 'limit': 0, 'sort': 'value', 'piece_type': 'kpi', **spec}
        return self._read_data({name: spec[name] for name in SPEC_FIELDS})

    # -------------------------------------------------------------------------
    # Data
    # -------------------------------------------------------------------------

    def _read_data(self, spec):
        try:
            Model = self._check_model_spec(spec)
            if not Model.has_access('read'):
                return {'status': 'no_access'}
            return self._read_groups(Model, spec)
        except AccessError:
            return {'status': 'no_access'}
        except (UserError, ValueError) as error:
            # A field that was removed, or a filter that is no longer valid: the rest of the board goes on
            return {'status': 'invalid', 'message': str(error)}

    def _read_groups(self, Model, spec):
        domain = self._eval_domain(Model, spec['domain'])
        aggregate, value_type = self._get_aggregate(Model, spec['measure'])
        result = {'status': 'ok', 'type': value_type}
        if value_type == 'monetary':
            result['currency_id'] = self.env.company.currency_id.id
        if not spec['groupby']:
            [total] = Model.formatted_read_group(domain, [], [aggregate])
            return dict(result, total=total[aggregate] or 0, rows=[])

        groupby = spec['groupby']
        order = {
            'value': f'{aggregate} DESC, {groupby}',
            'value_asc': f'{aggregate} ASC, {groupby}',
        }.get(spec['sort'], groupby)
        limit = min(spec['limit'] or DEFAULT_LIMIT, MAX_LIMIT)
        groups = Model.formatted_read_group(domain, [groupby], [aggregate], order=order, limit=limit + 1)
        return dict(
            result,
            truncated=len(groups) > limit,
            rows=[{
                **self._format_group(Model, groupby, group[groupby]),
                'value': group[aggregate] or 0,
                'domain': group['__extra_domain'],
            } for group in groups[:limit]],
        )

    def _format_group(self, Model, groupby, value):
        """ Return the key and the label of a group: Odoo gives pairs for links and dates, and the bare value otherwise. """
        if isinstance(value, (list, tuple)):
            return {'key': value[0], 'label': value[1]}
        field = self._get_field(Model, groupby.partition(':')[0])
        if field.type == 'boolean':
            return {'key': value, 'label': self.env._("Yes") if value else self.env._("No")}
        if value is False or value is None:
            return {'key': False, 'label': self.env._("None")}
        if field.type == 'selection':
            return {'key': value, 'label': dict(field._description_selection(self.env)).get(value, value)}
        return {'key': value, 'label': str(value)}

    # -------------------------------------------------------------------------
    # Validation
    # -------------------------------------------------------------------------

    def _check_model_spec(self, spec):
        """ Return the model of a piece, once it is known that its fields can be measured and grouped.

        :raise ValidationError: if the piece cannot be calculated by anyone
        """
        model_name = spec['model']
        Model = self.env.get(model_name) if isinstance(model_name, str) else None
        if Model is None or Model._abstract or Model._transient:
            raise ValidationError(self.env._("The data “%s” is not available.", model_name))
        self._get_aggregate(Model, spec['measure'])
        if spec['groupby']:
            self._check_groupby(Model, spec['groupby'])
        self._eval_domain(Model, spec['domain'])
        return Model

    def _get_aggregate(self, Model, measure):
        """ Return the aggregate for the ORM and the type of its value. """
        if measure == '__count':
            return measure, 'integer'
        name, _separator, function = (measure or '').partition(':')
        field = Model._fields.get(name)
        if not field or function not in MEASURE_FUNCTIONS or field.type not in MEASURE_TYPES or not field._description_groupable(self.env):
            raise ValidationError(self.env._("“%s” cannot be measured.", measure))
        if field.type == 'monetary' and function == 'sum':
            # In the currency of the company, as amounts of several currencies cannot be added up
            return f'{name}:sum_currency', 'monetary'
        return measure, 'float' if function == 'avg' and field.type == 'integer' else field.type

    def _check_groupby(self, Model, groupby):
        path, _separator, granularity = groupby.partition(':')
        field = self._get_field(Model, path)
        is_date = field.type in ('date', 'datetime')
        if field.type not in GROUP_TYPES or is_date != (granularity in DATE_GRANULARITIES) or (granularity and not is_date):
            raise ValidationError(self.env._("The data cannot be split by “%s”.", groupby))

    def _get_field(self, Model, path):
        """ Return the stored field at the end of a path of many2one fields. """
        *links, name = path.split('.')
        for link in links:
            field = Model._fields.get(link)
            if not field or field.type != 'many2one' or not field.store:
                raise ValidationError(self.env._("“%s” is not available.", path))
            Model = self.env[field.comodel_name]
        field = Model._fields.get(name)
        if not field or not field.store:
            raise ValidationError(self.env._("“%s” is not available.", path))
        return field

    def _eval_domain(self, Model, domain):
        """ Read a filter as Odoo does with the saved ones: only values, that never run as code. """
        try:
            domain = Domain(ast.literal_eval(domain or '[]'))
            domain.validate(Model)
        except AccessError:
            raise
        except Exception as error:
            raise ValidationError(self.env._("The filter is not valid: %s", error)) from error
        return domain
