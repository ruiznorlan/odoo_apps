# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast

from psycopg2 import DataError

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

COLUMNS = 24
DEFAULT_LIMIT = 100
MAX_LIMIT = 500
DATE_GRANULARITIES = ('day', 'week', 'month', 'quarter', 'year')
# Months of the periods that are shown when they are empty. Not the days nor the weeks: they would be too many
FILLED_GRANULARITIES = {'month': 1, 'quarter': 3, 'year': 12}
MEASURE_FUNCTIONS = ('sum', 'avg', 'min', 'max')
MEASURE_TYPES = ('integer', 'float', 'monetary')
GROUP_TYPES = ('many2one', 'selection', 'boolean', 'char', 'date', 'datetime')
TECHNICAL_PREFIXES = ('message_', 'activity_', 'access_', 'my_activity')
# What the client sends to preview a piece that is not saved
SPEC_FIELDS = ('piece_type', 'model', 'domain', 'measure', 'groupby', 'limit', 'sort')


class SapphirePiece(models.Model):
    _name = 'sapphire.piece'
    _description = "Sapphire Piece"
    _order = 'board_id, y, x, id'

    # Without the suffix that Odoo adds to the copies: that is only for the board
    name = fields.Char(string="Title", required=True, copy=True)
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
    w = fields.Integer(default=8)
    h = fields.Integer(default=15)

    _place = models.Constraint(
        f'CHECK (x >= 0 AND y >= 0 AND h BETWEEN 1 AND 200 AND w >= 1 AND x + w <= {COLUMNS})',
        "The piece is outside of the board.",
    )

    @api.constrains('model', 'domain', 'measure', 'groupby', 'limit')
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

    @api.model
    @api.readonly
    def get_sources(self):
        """ Return the data offered first when a piece is created, among those that the user can read. """
        return [
            {'model': model, 'label': label}
            for model, label in self._get_sources()
            if model in self.env and self.env[model].has_access('read')
        ]

    @api.model
    def _get_sources(self):
        """ Other modules add here the data of their application. """
        return [('res.partner', self.env._("Contacts"))]

    @api.model
    @api.readonly
    def describe_model(self, model):
        """ Return what can be measured in some data and how it can be split, the most usual first.

        Return ``False`` if the user cannot read them, or if their application was removed.
        """
        try:
            Model = self._check_model_spec({'model': model, 'measure': '__count', 'groupby': False, 'domain': '[]'})
        except ValidationError:
            return False
        if not Model.has_access('read'):
            return False
        measures = [{'id': '__count', 'label': self.env._("Quantity"), 'type': 'integer'}]
        groups = []
        for name, field in Model.fields_get(attributes=['string', 'type', 'store', 'aggregator', 'groupable']).items():
            if not field['store'] or not field.get('groupable', True) or name in models.MAGIC_COLUMNS[:1] or name.startswith(TECHNICAL_PREFIXES):
                continue
            if field['type'] in MEASURE_TYPES and field.get('aggregator') == 'sum':
                measures.append({'id': f'{name}:sum', 'label': field['string'], 'type': field['type']})
            elif field['type'] in GROUP_TYPES and field['type'] != 'char':
                is_date = field['type'] in ('date', 'datetime')
                groups.append({'id': f'{name}:month' if is_date else name, 'label': field['string'], 'type': 'date' if is_date else field['type']})
        rank = {'date': 0, 'many2one': 1, 'selection': 2, 'boolean': 3}
        main_fields = [part.split()[0] for part in Model._order.split(',')]

        def sort_key(group):
            name = group['id'].partition(':')[0]
            return name in models.MAGIC_COLUMNS, rank[group['type']], name not in main_fields, group['label']

        groups.sort(key=sort_key)
        measures[1:] = sorted(measures[1:], key=lambda measure: (measure['type'] != 'monetary', measure['label']))
        label = self.env['ir.model'].sudo()._get(model).name
        return {'label': label, 'measures': measures, 'groups': groups}

    # -------------------------------------------------------------------------
    # Data
    # -------------------------------------------------------------------------

    def _read_data(self, spec):
        try:
            Model = self._check_model_spec(spec)
            if not Model.has_access('read'):
                return {'status': 'no_access'}
            with self.env.cr.savepoint(flush=False):
                return self._read_groups(Model, spec)
        except AccessError:
            return {'status': 'no_access'}
        except DataError:
            # Such as a text compared with a number, that only the database notices
            return {'status': 'invalid', 'message': self.env._("The filter has a value that is not valid.")}
        except (UserError, ValueError, OverflowError) as error:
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
        limit = min(spec['limit'] or DEFAULT_LIMIT, MAX_LIMIT)
        if ':' in groupby:
            # Some write it for "never", and Odoo cannot calculate the end of that year
            domain &= ~Domain(groupby.partition(':')[0], '>=', '9999-01-01')
        if spec['sort'] == 'group' and ':' in groupby:
            groups, truncated = self._read_periods(Model, domain, groupby, aggregate, limit)
        else:
            order = {
                'value': f'{aggregate} DESC, {groupby}',
                'value_asc': f'{aggregate} ASC, {groupby}',
            }.get(spec['sort'], groupby)
            groups = Model.formatted_read_group(domain, [groupby], [aggregate], order=order, limit=limit + 1)
            groups, truncated = groups[:limit], 'first' if len(groups) > limit else False
        result['truncated'] = truncated
        result['rows'] = [{
            **self._format_group(Model, groupby, group[groupby]),
            'value': group[aggregate] or 0,
            'domain': group['__extra_domain'],
        } for group in groups]
        if spec['piece_type'] == 'pie':
            # The shares are of everything, also of what is not shown
            if truncated and (spec['measure'] == '__count' or spec['measure'].endswith(':sum')):
                [total] = Model.formatted_read_group(domain, [], [aggregate])
                result['total'] = total[aggregate] or 0
            else:
                result['total'] = sum(row['value'] for row in result['rows'])
        return result

    def _read_periods(self, Model, domain, groupby, aggregate, limit):
        """ Return the last periods with data, and the empty ones among them: a line would hide them.

        :return: the groups by date, those without a date at the end, and ``'last'`` if there are more periods
        """
        # Two more: the records without a date, and the period that tells that there are more
        groups = Model.formatted_read_group(domain, [groupby], [aggregate], order=f'{groupby} DESC', limit=limit + 2)[::-1]
        undated = [group for group in groups if not group[groupby]]
        periods = [group for group in groups if group[groupby]]
        truncated = 'last' if len(periods) > limit else False
        periods = periods[-limit:]
        path, _separator, granularity = groupby.partition(':')
        months = FILLED_GRANULARITIES.get(granularity)
        # Odoo does not fill the dates of a linked record
        if months and periods and '.' not in path:
            first, last = (self._get_month_number(group[groupby][0]) for group in (periods[0], periods[-1]))
            span = (last - first) // months + 1
            # One wrong date, centuries away, would bury the data among thousands of empty periods
            if len(periods) < span <= MAX_LIMIT:
                start = next(leaf for leaf in periods[0]['__extra_domain'] if len(leaf) == 3 and leaf[1] == '>=')
                periods = Model.with_context(fill_temporal=True).formatted_read_group(
                    domain & Domain([start]), [groupby], [aggregate], order=groupby,
                )
                if len(periods) > limit:
                    truncated = 'last'
        return periods[-limit:] + undated, truncated

    @api.model
    def _get_month_number(self, start):
        """ Count the months until the start of a period, that can be the last day of the previous month in UTC. """
        # Not read as a date: the years before 1000 come without their zeros
        year, month, day = str(start).split()[0].split('-')
        return int(year) * 12 + int(month) + (int(day) > 15)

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
        limit = spec.get('limit', 0)
        texts = [spec.get(name, '') for name in ('domain', 'measure', 'groupby', 'sort', 'piece_type')]
        if not isinstance(limit, int) or limit < 0 or not all(text is False or isinstance(text, str) for text in texts):
            raise ValidationError(self.env._("The piece has a value that is not valid."))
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
