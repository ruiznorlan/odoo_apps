# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast
import math
from datetime import date, datetime

from psycopg2 import DataError

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

from .sapphire_piece_filter import (
    AUTHOR_GROUP,
    DATE_TYPES,
    NO_DATE,
    SOURCE_PREFIX,
    STEPS,
)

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
SPEC_FIELDS = (
    'piece_type', 'model', 'domain', 'measure', 'groupby', 'limit', 'sort', 'date_field', 'compare',
    'groupby2', 'measure2', 'goal', 'goal_per',
)
# The answers of a piece without choices
EMPTY_SPEC = {
    'piece_type': 'kpi', 'domain': '[]', 'measure': '__count', 'groupby': False, 'limit': 0, 'sort': 'value',
    'date_field': False, 'compare': False, 'groupby2': False, 'measure2': False, 'goal': 0, 'goal_per': False,
}
LINE_TYPES = ('line', 'area')
# The parts of the trend of a total, by how many days it has, and the least that draws a line
TREND_GRANULARITIES = (('day', 45), ('week', 120), ('month', 1830), ('year', 100000))
MIN_TREND = 3
# The groups are shares of a total
SHARE_TYPES = ('pie', 'donut', 'funnel')
PAIR_TYPES = ('heatmap', 'sankey')
# The groups of each side, if there are too many pairs to read them all
MAX_SIDE = 15
MAX_SIDE_DATES = 60
TOTAL_TYPES = ('kpi', 'goal')
MAX_GOAL = 1e15
# They have contents of their own instead of data of Odoo
OWN_TYPES = ('task',)
# The fields that place a group on a map, and that map
MAPS = {'res.country': 'world', 'res.country.state': 'cr'}


def is_storable(text):
    """ Return whether PostgreSQL can store a text: neither a NUL nor half a character. """
    try:
        text.encode()
    except UnicodeEncodeError:
        return False
    return '\0' not in text


OPTIONS = {
    'color': lambda value: type(value) is int and 0 <= value <= 4,
    'labels': lambda value: isinstance(value, bool),
    'unit': lambda value: isinstance(value, str) and len(value) <= 20 and is_storable(value),
    'shape': lambda value: value in ('bar', 'gauge'),
}


class SapphirePiece(models.Model):
    _name = 'sapphire.piece'
    _inherit = ['sapphire.piece.filter']
    _description = "Sapphire Piece"
    _order = 'board_id, y, x, id'

    # Without the suffix that Odoo adds to the copies: that is only for the board
    name = fields.Char(string="Title", required=True, copy=True)
    board_id = fields.Many2one('sapphire.board', string="Board", required=True, ondelete='cascade', index=True)
    piece_type = fields.Selection(
        [
            ('kpi', "Indicator"), ('goal', "Goal"), ('bar', "Bars"), ('line', "Lines"), ('area', "Area"), ('donut', "Donut"),
            ('pie', "Pie"), ('funnel', "Funnel"), ('scatter', "Scatter"), ('heatmap', "Heat map"), ('sankey', "Flow"),
            ('map', "Map"), ('table', "Table"), ('task', "Task list"),
        ],
        string="Shown as", required=True, default='kpi',
    )
    # A name instead of a link to ir.model, that employees cannot read
    model = fields.Char(string="Data", help="Empty in the pieces with contents of their own.")
    domain = fields.Char(string="Filter", required=True, default='[]')
    measure = fields.Char(required=True, default='__count', help="A field and how to add it up, such as amount_total:sum.")
    groupby = fields.Char(string="Split by", help="A field, with its period if it is a date, such as date_order:month.")
    limit = fields.Integer(help="Only the first groups. 0 means all of them.")
    sort = fields.Selection(
        [('value', "Highest first"), ('value_asc', "Lowest first"), ('group', "By name or date")],
        required=True, default='value',
    )
    date_field = fields.Char(
        string="Date of the period",
        help="The date that the period of the board filters. Empty for the main one of the data, and “none” for no date.",
    )
    compare = fields.Selection([('previous', "Previous period"), ('year', "Previous year")], string="Compare with")
    groupby2 = fields.Char(string="And by", help="The other side of a heat map or of a flow.")
    measure2 = fields.Char(string="Second measure", help="The height of the points of a scatter chart.")
    goal = fields.Float()
    goal_per = fields.Selection(
        [('day', "Day"), ('month', "Month"), ('quarter', "Quarter"), ('year', "Year")], string="Goal per",
        help="The goal grows with the period of the board. Empty if it is the same for any period.",
    )
    options = fields.Json(help="How the piece looks: color, labels, unit and shape.")
    shares_total = fields.Boolean(
        string="Show the total to everyone", copy=False,
        help="Anyone who can open the board sees the total as its author does, also without access to the data. Only advanced authors "
             "decide it, and it is undone if someone else changes what the piece measures.",
    )
    total_user_id = fields.Many2one('res.users', string="Total seen as", readonly=True, copy=False, ondelete='set null')
    task_ids = fields.One2many('sapphire.task', 'piece_id', string="Tasks", copy=True)
    x = fields.Integer()
    y = fields.Integer()
    w = fields.Integer(default=8)
    h = fields.Integer(default=15)

    _place = models.Constraint(
        f'CHECK (x >= 0 AND y >= 0 AND h BETWEEN 1 AND 200 AND w >= 1 AND x + w <= {COLUMNS})',
        "The piece is outside the board.",
    )

    @api.constrains('model', 'domain', 'measure', 'groupby', 'limit', 'date_field', 'piece_type', 'groupby2', 'measure2', 'goal', 'goal_per')
    def _check_spec(self):
        for piece in self:
            if piece.piece_type not in OWN_TYPES:
                piece._check_model_spec(piece._get_spec())

    @api.constrains('options')
    def _check_options(self):
        for options in self.mapped('options'):
            self._check_option_values(options)

    @api.model
    def _check_option_values(self, options):
        if options and not (
            isinstance(options, dict) and all(name in OPTIONS and OPTIONS[name](value) for name, value in options.items())
        ):
            raise ValidationError(self.env._("The options of the piece are not valid."))

    @api.constrains('shares_total', 'piece_type', 'groupby')
    def _check_shares_total(self):
        if any(piece.shares_total and (piece.piece_type not in TOTAL_TYPES or piece.groupby) for piece in self):
            raise ValidationError(self.env._("Only a total can be shown to everyone."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [self._prepare_shared_total(vals) for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if self.env.su:
            return super().write(vals)
        if 'board_id' in vals:
            # The access of the origin is checked before and the one of the destination would not be
            self.env['sapphire.board'].browse(vals['board_id']).check_access('write')
        if self.env.user.has_group(AUTHOR_GROUP):
            if {'shares_total', 'board_id', *SPEC_FIELDS} & vals.keys():
                # From now on, the total is the one that this author sees
                vals = {**vals, 'total_user_id': self.env.uid}
            return super().write(vals)
        names = [name for name in ('board_id', *SPEC_FIELDS) if name in vals]
        changed = self.filtered(lambda piece: piece.shares_total and any(
            (piece[name].id if name == 'board_id' else piece[name]) != vals[name] for name in names
        ))
        # Who changes the filter of a total could find out what is behind it
        changed.sudo().write({'shares_total': False, 'total_user_id': False})
        if vals.get('shares_total') and (self - changed).filtered(lambda piece: not piece.shares_total):
            raise AccessError(self.env._("Only advanced authors can show a total to everyone."))
        vals = {name: value for name, value in vals.items() if name != 'total_user_id' and not (name == 'shares_total' and value)}
        return super().write(vals)

    def _prepare_shared_total(self, vals):
        if vals.get('shares_total') and not self.env.user.has_group(AUTHOR_GROUP):
            raise AccessError(self.env._("Only advanced authors can show a total to everyone."))
        return {**vals, 'total_user_id': bool(vals.get('shares_total')) and self.env.uid}

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        for vals in vals_list:
            if vals.get('piece_type') != 'task':
                # Those of a list that now shows something else are kept, in case it is a list again
                vals.pop('task_ids', None)
        return vals_list

    # -------------------------------------------------------------------------
    # Client
    # -------------------------------------------------------------------------

    def _get_spec(self):
        self.ensure_one()
        return {name: self[name] for name in SPEC_FIELDS}

    def _get_client_values(self):
        return {
            'id': self.id, 'name': self.name, 'options': self.options or {}, 'shares_total': self.shares_total,
            **self._get_spec(), **{name: self[name] for name in 'xywh'},
        }

    @api.readonly
    def get_data(self, query=None):
        """ Return the data of a piece with the access rights of who looks at it.

        :param dict query: the period and the filters of the board, see ``sapphire_piece_filter.py``
        """
        self.ensure_one()
        self.check_access('read')
        if self.piece_type == 'task':
            return self.task_ids._get_client_data(self)
        author = self.sudo().total_user_id
        if self.shares_total and author.active and author.has_group(AUTHOR_GROUP):
            return self._read_shared_total(author, query or {})
        return self._read_data(self._get_spec(), query)

    def _read_shared_total(self, author, query):
        """ Return the total that the author of a piece sees, in the company of the board.

        Without the filters nor the dates that the user chooses: with them, a total would tell the detail one by one.
        """
        period = query.get('period')
        is_custom = isinstance(period, dict) and period.get('id') == 'custom'
        company = self.board_id.sudo().company_id or author.company_id
        piece = self.with_user(author).with_context(allowed_company_ids=company.ids)
        data = piece._read_data(self._get_spec(), {'period': {'id': 'all'} if is_custom else period})
        data.pop('domain', None)
        if data['status'] == 'ok':
            data['ignored'] = list(range(len(query.get('filters') or [])))
            data['ignores_period'] = data['ignores_period'] or is_custom
        return data

    @api.model
    @api.readonly
    def preview_data(self, spec, query=None):
        """ Return the data of what a piece shows, that may not be saved yet. """
        self.browse().check_access('read')
        spec = EMPTY_SPEC | spec
        return self._read_data({name: spec[name] for name in SPEC_FIELDS}, query)

    @api.model
    @api.readonly
    def get_sources(self):
        """ Return the data offered first when a piece is created, among those that the user can read. """
        return [
            {
                'id': entry['id'], 'model': entry['model'], 'label': entry['label'],
                'domain': entry.get('domain', '[]'), 'date_field': entry.get('date_field', False),
                'icon': entry.get('icon', False),
            }
            for entry in self._get_catalog()
            if entry['model'] in self.env and self.env[entry['model']].has_access('read')
        ] + [
            {'id': source._get_key(), 'model': source._get_key(), 'label': source.name, 'domain': '[]', 'date_field': False, 'icon': 'database'}
            for source in self.env['sapphire.source'].search([])
        ]

    @api.model
    def _get_catalog(self):
        """ Return the data that are offered with a simple name. Other modules add here those of their application.

        Each one has an ``id``, a ``model`` and a ``label``. It can also have the ``domain`` that its name promises, as text,
        its ``date_field`` if it is not the main one of the model, its ``icon`` among those of Odoo, and the usual ``measures``
        and ``groups``, that are offered first: their ids with a simpler label, or ``None`` for the one of the field.
        """
        return [{
            'id': 'contacts', 'model': 'res.partner', 'label': self.env._("Contacts"), 'icon': 'group',
            'groups': dict.fromkeys(('country_id', 'state_id', 'user_id', 'is_company', 'create_date:month')),
        }]

    @api.model
    @api.readonly
    def describe_model(self, model, catalog_id=None):
        """ Return what can be measured in some data and how it can be split, the most usual first.

        :param str catalog_id: which of the data of the catalog they are, if they are one of them
        Return ``False`` if the user cannot read them, or if their application was removed.
        """
        if source := self._get_source(model):
            return source._describe() if source.has_access('read') else False
        try:
            Model = self._check_model_spec({**EMPTY_SPEC, 'model': model})
        except ValidationError:
            return False
        if not Model.has_access('read'):
            return False
        measures = [{'id': '__count', 'label': self.env._("Quantity"), 'type': 'integer'}]
        groups = []
        for name, field in Model.fields_get(attributes=['string', 'type', 'store', 'aggregator', 'groupable', 'relation']).items():
            if not field['store'] or not field.get('groupable', True) or name in models.MAGIC_COLUMNS[:1] or name.startswith(TECHNICAL_PREFIXES):
                continue
            if field['type'] in MEASURE_TYPES and field.get('aggregator') == 'sum':
                measures.append({'id': f'{name}:sum', 'label': field['string'], 'type': field['type']})
            elif field['type'] in GROUP_TYPES and field['type'] != 'char':
                is_date = field['type'] in ('date', 'datetime')
                groups.append({'id': f'{name}:month' if is_date else name, 'label': field['string'], 'type': 'date' if is_date else field['type'], 'relation': field.get('relation', False)})
        if self._has_partner(Model):
            # Where the customers are, in the data that do not say it by themselves
            partner_label = Model._fields['partner_id']._description_string(self.env)
            for name in ('country_id', 'state_id'):
                field = self.env['res.partner']._fields[name]
                label = f'{partner_label}: {field._description_string(self.env)}'
                groups.append({'id': f'partner_id.{name}', 'label': label, 'type': 'many2one', 'relation': field.comodel_name})
        rank = {'date': 0, 'many2one': 1, 'selection': 2, 'boolean': 3}
        main_fields = [part.split()[0] for part in Model._order.split(',')]

        def sort_key(group):
            name = group['id'].partition(':')[0]
            return name in models.MAGIC_COLUMNS, rank[group['type']], name not in main_fields, group['label']

        groups.sort(key=sort_key)
        measures[1:] = sorted(measures[1:], key=lambda measure: (measure['type'] != 'monetary', measure['label']))
        entry = next((entry for entry in self._get_catalog() if entry['id'] == catalog_id and entry['model'] == model), {})
        measures[1:] = self._put_first(measures[1:], entry.get('measures', {}), lambda name: None)
        groups = self._put_first(groups, entry.get('groups', {}), lambda name: self._describe_group(Model, name))
        label = self.env['ir.model'].sudo()._get(model).name
        # A date is chosen by its own name, and not by “Month”
        dates = [
            {'id': group['id'].partition(':')[0], 'label': group.get('field_label', group['label'])}
            for group in groups if group['type'] == 'date'
        ]
        return {
            'label': label, 'measures': measures, 'groups': groups, 'dates': dates,
            'main_date': self._get_main_date(Model),
            # The one that a piece has to store, as it is not the main one
            'catalog_date': entry.get('date_field', False),
        }

    def _put_first(self, items, labels, describe):
        """ Return some measures or groups with the usual ones first, also those that only the catalog knows. """
        by_id = {item['id']: item for item in items}
        usual = [
            {**item, 'label': label or item['label'], 'field_label': item['label']}
            for name, label in labels.items() if (item := by_id.get(name) or describe(name))
        ]
        return usual + [item for item in items if item['id'] not in labels]

    def _describe_group(self, Model, groupby):
        """ Return a way to split the data by a field of their links, or ``None`` if the user cannot read it. """
        try:
            self._check_groupby(Model, groupby)
        except ValidationError:
            return None
        path, _separator, granularity = groupby.partition(':')
        for name in path.split('.'):
            field = Model._fields[name]
            if not Model.has_access('read') or not Model._has_field_access(field, 'read'):
                return None
            Model = self.env[field.comodel_name] if field.type == 'many2one' else None
        return {
            'id': groupby, 'label': field._description_string(self.env), 'type': 'date' if granularity else field.type,
            'relation': field.type == 'many2one' and field.comodel_name,
        }

    # -------------------------------------------------------------------------
    # Data
    # -------------------------------------------------------------------------

    @api.model
    def _get_source(self, model):
        """ Return the source that the data of a piece come from, or an empty one if they are those of a model. """
        Source = self.env['sapphire.source']
        if not isinstance(model, str) or not model.startswith(SOURCE_PREFIX):
            return Source
        number = model.removeprefix(SOURCE_PREFIX)
        return Source.browse(int(number)).exists() if number.isdecimal() and number.isascii() else Source

    def _read_data(self, spec, query=None):
        try:
            if source := self._get_source(spec['model']):
                self._check_spec_values(spec)
                if not source.has_access('read') or not source.active:
                    return {'status': 'no_access'}
                return source._read_piece(spec, query or {})
            Model = self._check_model_spec(spec)
            if not Model.has_access('read'):
                return {'status': 'no_access'}
            with self.env.cr.savepoint(flush=False):
                # The days of the groups and those of the filters have to be the same
                return self._read_groups(Model.with_context(tz=str(self.env.tz)), spec, query or {})
        except AccessError:
            return {'status': 'no_access'}
        except DataError:
            # Such as a text compared with a number, that only the database notices
            return {'status': 'invalid', 'message': self.env._("The filter has a value that is not valid.")}
        except (UserError, ValueError, OverflowError) as error:
            # A field that was removed, or a filter that is no longer valid: the rest of the board goes on
            return {'status': 'invalid', 'message': str(error)}

    def _read_groups(self, Model, spec, query):
        every_date = self._eval_domain(Model, spec['domain'])
        date_path = self._get_date_path(Model, spec)
        filters_domain, (start, stop, step), ignored = self._apply_filters(
            Model, spec, query.get('filters'), self._resolve_period(query.get('period')),
        )
        every_date &= filters_domain
        domain = every_date
        if date_path:
            domain &= self._get_range_domain(Model, date_path, start, stop)
        if spec['compare'] == 'year':
            step = STEPS['year']
        tomorrow = fields.Date.context_today(self) + STEPS['day']
        # Not a period that has not started: there is nothing to compare yet
        can_compare = bool(spec['compare'] and date_path and start and stop and start < min(stop, tomorrow))
        aggregate, value_type = self._get_aggregate(Model, spec['measure'])
        result = {
            'status': 'ok', 'piece_type': spec['piece_type'], 'type': value_type,
            # To open the records
            'domain': list(domain),
            'ignored': ignored,
            'ignores_period': not date_path and spec['date_field'] != NO_DATE and bool(start or stop),
        }
        if value_type == 'monetary':
            result['currency_id'] = self.env.company.currency_id.id
        if not spec['groupby']:
            [total] = Model.formatted_read_group(domain, [], [aggregate])
            result['total'] = total[aggregate] or 0
            if spec['piece_type'] == 'goal':
                result['goal'] = self._get_period_goal(spec, *((start, stop) if date_path else (None, None)))
                result['follows_period'] = bool(date_path)
            if spec['piece_type'] == 'kpi' and query.get('trend') is True and date_path:
                result['trend'] = self._read_trend(Model, every_date, aggregate, date_path, start, stop)
            if can_compare:
                elapsed = self._get_elapsed_range(start, stop)
                previous = self._shift_range(*elapsed, step)
                result['previous'] = self._read_total(Model, every_date, aggregate, date_path, previous)
                result['previous_label'] = self._format_range(*previous)
                # What is planned for later has nothing to be compared with
                result['comparable'] = result['total']
                if elapsed != (start, stop):
                    result['comparable'] = self._read_total(Model, every_date, aggregate, date_path, elapsed)
            return result

        groupby = spec['groupby']
        piece_type = spec['piece_type']
        limit = min(spec['limit'] or (MAX_LIMIT if piece_type == 'map' else DEFAULT_LIMIT), MAX_LIMIT)
        for group in (groupby, piece_type in PAIR_TYPES and spec['groupby2']):
            if group and ':' in group:
                # Some write it for "never", and Odoo cannot calculate the end of that year
                never = ~Domain(group.partition(':')[0], '>=', '9999-01-01')
                domain &= never
                every_date &= never
        result['domain'] = list(domain)
        result['group_label'] = self._get_group_label(Model, groupby)
        result['is_date'] = ':' in groupby
        if piece_type in PAIR_TYPES:
            return dict(result, **self._read_pairs(Model, domain, groupby, spec['groupby2'], aggregate))
        if piece_type == 'scatter':
            return dict(result, **self._read_points(Model, domain, groupby, aggregate, spec, limit))
        if spec['sort'] == 'group' and ':' in groupby:
            is_period = groupby.partition(':')[0] == date_path
            end = min(stop, max(tomorrow, start + STEPS['day'])) if start and stop and start < stop else None
            groups, truncated = self._read_periods(
                Model, domain, groupby, aggregate, limit, (start, end) if is_period and end else None,
            )
            if can_compare and is_period and piece_type in LINE_TYPES and groups:
                # The whole period, each month with the one at the same distance from the beginning
                previous = self._shift_range(start, stop, step)
                before = Model.formatted_read_group(
                    every_date & self._get_range_domain(Model, date_path, *previous), [groupby], [aggregate],
                    order=groupby, limit=MAX_LIMIT,
                )
                values = self._align_periods(
                    {group[groupby] and group[groupby][0]: group[aggregate] or 0 for group in before},
                    [group[groupby] and group[groupby][0] for group in groups], groupby.partition(':')[2], (start, stop), step,
                )
                if values:
                    result['previous'] = values
                    result['previous_label'] = self._format_range(*previous)
        else:
            order = {
                'value': f'{aggregate} DESC, {groupby}',
                'value_asc': f'{aggregate} ASC, {groupby}',
            }.get(spec['sort'], groupby)
            is_far = order == groupby and '.' in groupby
            groups = Model.formatted_read_group(
                domain, [groupby], [aggregate], order=order, limit=(MAX_LIMIT if is_far else limit) + 1,
            )
            if is_far:
                # Odoo sorts by name the links of the data, but not those of their links
                groups.sort(key=lambda group: (not group[groupby], self._format_group(Model, groupby, group[groupby])['label']))
            groups, truncated = groups[:limit], 'first' if len(groups) > limit else False
        result['truncated'] = truncated
        result['rows'] = [{
            'value': group[aggregate] or 0,
            'domain': group['__extra_domain'],
            **self._format_group(Model, groupby, group[groupby]),
        } for group in groups]
        if piece_type == 'map':
            result['map'] = self._set_places(Model, groupby, result['rows'])
        if piece_type in SHARE_TYPES:
            # The shares are of everything, also of what is not shown
            if truncated and (spec['measure'] == '__count' or spec['measure'].endswith(':sum')):
                [total] = Model.formatted_read_group(domain, [], [aggregate])
                result['total'] = total[aggregate] or 0
            else:
                result['total'] = sum(row['value'] for row in result['rows'])
        return result

    def _read_pairs(self, Model, domain, groupby, groupby2, aggregate):
        """ Return the data split by two fields. If there are too many pairs, all those of the biggest groups. """
        order = f'{aggregate} DESC, {groupby}, {groupby2}'
        groups = Model.formatted_read_group(domain, [groupby, groupby2], [aggregate], order=order, limit=MAX_LIMIT + 1)
        is_truncated = len(groups) > MAX_LIMIT
        if is_truncated:
            # Not the biggest pairs: the rest of the pairs of a group would look like if they had no data
            for side in (groupby, groupby2):
                domain &= self._get_side_domain(Model, domain, side, aggregate)
            groups = Model.formatted_read_group(domain, [groupby, groupby2], [aggregate], order=order)
        rows = []
        for group in groups:
            first, second = (self._format_group(Model, side, group[side]) for side in (groupby, groupby2))
            pair_domain = group['__extra_domain']
            if 'domain' in first or 'domain' in second:
                pair_domain = list(
                    self._get_group_domain(Model, groupby, first['key']) & self._get_group_domain(Model, groupby2, second['key']),
                )
            rows.append({
                'key': first['key'],
                'label': first['label'],
                'key2': second['key'],
                'label2': second['label'],
                'value': group[aggregate] or 0,
                'domain': pair_domain,
            })
        return {
            'rows': rows,
            'truncated': 'first' if is_truncated else False,
            'group_label2': self._get_group_label(Model, groupby2),
            'is_date2': ':' in groupby2,
        }

    def _get_side_domain(self, Model, domain, groupby, aggregate):
        """ Return the domain of the biggest groups of a field, or of the last ones if it is a date. """
        is_date = ':' in groupby
        groups = Model.formatted_read_group(
            domain, [groupby], [aggregate],
            order=f'{groupby} DESC' if is_date else f'{aggregate} DESC, {groupby}',
            limit=MAX_SIDE_DATES if is_date else MAX_SIDE,
        )
        return Domain.OR(
            self._get_group_domain(Model, groupby, self._format_group(Model, groupby, group[groupby])['key']) for group in groups
        )

    def _get_group_domain(self, Model, groupby, key):
        """ Return the domain of a group from its key. """
        path, _separator, granularity = groupby.partition(':')
        if granularity and key:
            return self._get_range_domain(Model, path, *self._get_group_range(self._get_field(Model, path), granularity, key))
        return Domain(path, '=', key)

    def _read_points(self, Model, domain, groupby, aggregate, spec, limit):
        """ Return two measures of each group. """
        aggregate2, type2 = self._get_aggregate(Model, spec['measure2'])
        groups = Model.formatted_read_group(
            domain, [groupby], list(dict.fromkeys((aggregate, aggregate2))), order=f'{aggregate} DESC, {groupby}', limit=limit + 1,
        )
        return {
            'rows': [{
                'value': group[aggregate] or 0,
                'value2': group[aggregate2] or 0,
                'domain': group['__extra_domain'],
                **self._format_group(Model, groupby, group[groupby]),
            } for group in groups[:limit]],
            'truncated': 'first' if len(groups) > limit else False,
            'type2': type2,
            'measure_label': self._get_measure_label(Model, spec['measure']),
            'measure_label2': self._get_measure_label(Model, spec['measure2']),
        }

    def _set_places(self, Model, groupby, rows):
        """ Write in each group its code on the map, that is the one of Odoo, and return the name of the map. """
        comodel = self._get_field(Model, groupby).comodel_name
        places = self.env[comodel].sudo().browse([row['key'] for row in rows if row['key']])
        for place in places:
            # The provinces of other countries are not on the map
            is_there = comodel == 'res.country' or place.country_id.code == 'CR'
            next(row for row in rows if row['key'] == place.id)['code'] = is_there and place.code
        return MAPS[comodel]

    def _align_periods(self, before, keys, granularity, days, step):
        """ Return the values of the periods before, each one at the place of the period that is at the same distance from the
        beginning, or ``None`` if there is not one for each.

        :param dict before: the values by the start of their period
        :param list keys: the starts of the periods that are shown
        """
        months = FILLED_GRANULARITIES.get(granularity)
        if not months or not before:
            return None
        values = {self._get_month_number(key) // months: value for key, value in before.items() if key}
        previous = self._shift_range(*days, step)
        first, last, previous_first, previous_last = (
            self._get_month_number(day.replace(day=1)) // months
            for day in (days[0], days[1] - STEPS['day'], previous[0], previous[1] - STEPS['day'])
        )
        # 30 days can touch two months or three: then there is no month for each month
        if not values or last - first != previous_last - previous_first:
            return None
        distance = first - previous_first
        return [values.get(self._get_month_number(key) // months - distance, 0) if key else 0 for key in keys]

    def _get_period_goal(self, spec, start, stop):
        """ Return the goal of a period, or ``None`` if it depends on the period and there is none. """
        if not spec['goal_per']:
            return spec['goal']
        if not start or not stop or start >= stop:
            return None
        days = (stop - start).days
        if spec['goal_per'] == 'day':
            return spec['goal'] * days
        months = days / (365.25 / 12)
        if start.day == stop.day == 1:
            months = (stop.year - start.year) * 12 + stop.month - start.month
        return spec['goal'] * months / FILLED_GRANULARITIES[spec['goal_per']]

    def _get_group_label(self, Model, groupby):
        return self._get_field(Model, groupby.partition(':')[0])._description_string(self.env)

    def _get_measure_label(self, Model, measure):
        return self.env._("Quantity") if measure == '__count' else Model._fields[measure.partition(':')[0]]._description_string(self.env)

    def _read_total(self, Model, domain, aggregate, date_path, days):
        [total] = Model.formatted_read_group(domain & self._get_range_domain(Model, date_path, *days), [], [aggregate])
        return total[aggregate] or 0

    def _read_trend(self, Model, domain, aggregate, date_path, start, stop):
        """ Return how a total was formed: its value in each part of the period, see ``_build_trend``.

        It is an extra: if it cannot be read, such as a date of a linked record without access, the total is still shown.
        """
        try:
            with self.env.cr.savepoint(flush=False):
                return self._read_trend_values(Model, domain, aggregate, date_path, start, stop)
        except (AccessError, DataError, UserError, ValueError, OverflowError):
            return False

    def _read_trend_values(self, Model, domain, aggregate, date_path, start, stop):
        days = self._get_trend_days(start, stop)
        if not days:
            return False
        start, stop, granularity = days
        groupby = f'{date_path}:{granularity}'
        field = self._get_field(Model, date_path)
        groups = Model.formatted_read_group(
            domain & self._get_range_domain(Model, date_path, start, stop), [groupby], [aggregate],
        )
        if not all(group[groupby] for group in groups):
            # The date is of a linked record that cannot be read: the line would not add up to the total
            return False
        values = {self._get_group_range(field, granularity, group[groupby][0])[0]: group[aggregate] or 0 for group in groups}
        return self._build_trend(values, *days, is_sum=aggregate == '__count' or aggregate.endswith((':sum', ':sum_currency')))

    @api.model
    def _get_trend_days(self, start, stop):
        """ Return the first day of a trend, the one after the last and the size of its parts, or ``None`` if they are too few.

        Without a first day, the last twelve months. What is planned for later is not part of it.
        """
        tomorrow = fields.Date.context_today(self) + STEPS['day']
        stop = min(stop or tomorrow, tomorrow)
        start = max(start, stop - 50 * STEPS['year']) if start else (stop - STEPS['day']).replace(day=1) - 11 * STEPS['month']
        length = (stop - start).days
        if length < MIN_TREND:
            return None
        return start, stop, next(name for name, limit in TREND_GRANULARITIES if length <= limit)

    @api.model
    def _build_trend(self, values, start, stop, granularity, is_sum):
        """ Return the values of a trend in order, and its days as text.

        :param dict values: those of the parts that have data, by their first day
        :param bool is_sum: whether a part without data is worth zero. An average has no value there
        """
        day = self._get_start_of(start, granularity)
        points = []
        while day < stop:
            if is_sum or day in values:
                points.append(values.get(day, 0))
            day += STEPS[granularity]
        if len(points) < MIN_TREND or not any(points):
            return False
        return {'values': points, 'label': self._format_range(start, stop)}

    def _read_periods(self, Model, domain, groupby, aggregate, limit, bounds=None):
        """ Return the last periods with data, and the empty ones among them: a line would hide them.

        :param bounds: the first day that has to be shown and the one after the last, also if they are empty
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
        if months and periods:
            by_number = {self._get_month_number(group[groupby][0]) // months: group for group in periods}
            first, last = min(by_number), max(by_number)
            if bounds and not truncated:
                first = min(first, self._get_month_number(bounds[0].replace(day=1)) // months)
                last = max(last, self._get_month_number((bounds[1] - STEPS['day']).replace(day=1)) // months)
            # One wrong date, centuries away, would bury the data among thousands of empty periods
            if len(periods) <= last - first < MAX_LIMIT:
                date_class = datetime if self._get_field(Model, path).type == 'datetime' else date
                format_group = Model._web_read_group_groupby_formatter(groupby, [])
                for number in set(range(first, last + 1)) - by_number.keys():
                    year, month = divmod(number * months, 12)
                    value, domain = format_group(date_class(year, month + 1, 1))
                    by_number[number] = {groupby: value, aggregate: 0, '__extra_domain': list(domain)}
                periods = [by_number[number] for number in sorted(by_number)]
                if len(periods) > limit:
                    truncated = 'last'
        return periods[-limit:] + undated, truncated

    @api.model
    def _get_month_number(self, start):
        """ Count the months from year 0 until the start of a period, that in UTC can be the last day of the previous month. """
        # Not read as a date: the years before 1000 come without their zeros
        year, month, day = str(start).split()[0].split('-')
        return int(year) * 12 + int(month) - 1 + (int(day) > 15)

    def _format_group(self, Model, groupby, value):
        """ Return the key and the label of a group: Odoo gives pairs for links and dates, and the bare value otherwise. """
        if isinstance(value, (list, tuple)):
            path, _separator, granularity = groupby.partition(':')
            if granularity and value[0].index('-') < 4:
                # Odoo cannot read again the years before 1000, that it writes without their zeros
                key = value[0].zfill(len(value[0]) + 4 - value[0].index('-'))
                days = self._get_group_range(self._get_field(Model, path), granularity, key)
                return {'key': key, 'label': value[1], 'domain': list(self._get_range_domain(Model, path, *days))}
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
        if source := self._get_source(spec['model']).sudo():
            self._check_spec_values(spec)
            source._check_spec(spec)
            return None
        model_name = spec['model']
        Model = self.env.get(model_name) if isinstance(model_name, str) else None
        if Model is None or Model._abstract or Model._transient:
            raise ValidationError(self.env._("The data “%s” is not available.", model_name))
        self._check_spec_values(spec)
        self._get_aggregate(Model, spec['measure'])
        if spec['groupby']:
            self._check_groupby(Model, spec['groupby'])
        if spec['date_field'] and spec['date_field'] != NO_DATE and self._get_field(Model, spec['date_field']).type not in DATE_TYPES:
            raise ValidationError(self.env._("“%s” is not a date.", spec['date_field']))
        self._eval_domain(Model, spec['domain'])
        piece_type = spec['piece_type']
        if piece_type in PAIR_TYPES:
            self._check_groupby(Model, spec['groupby2'])
        elif piece_type == 'scatter':
            self._get_aggregate(Model, spec['measure2'])
        elif piece_type == 'map' and (
            ':' in spec['groupby']
            or getattr(self._get_field(Model, spec['groupby']), 'comodel_name', None) not in MAPS
        ):
            raise ValidationError(self.env._("A map needs the data split by country or by province."))
        return Model

    def _check_spec_values(self, spec):
        """ Check what does not depend on the data of a piece. """
        limit = spec['limit']
        texts = [value for name, value in spec.items() if name not in ('model', 'limit', 'goal')]
        if not isinstance(limit, int) or limit < 0 or not self._is_valid_goal(spec) or not all(text is False or isinstance(text, str) for text in texts):
            raise ValidationError(self.env._("The piece has a value that is not valid."))
        piece_type = spec['piece_type']
        if piece_type in PAIR_TYPES and (not spec['groupby'] or not spec['groupby2'] or spec['groupby'] == spec['groupby2']):
            raise ValidationError(self.env._("Choose two different ways to split the data."))
        if piece_type == 'goal' and spec['groupby']:
            raise ValidationError(self.env._("A goal is only for a total."))
        if piece_type not in TOTAL_TYPES and not spec['groupby']:
            raise ValidationError(self.env._("Choose how to split the data."))

    def _is_valid_goal(self, spec):
        goal = spec['goal']
        return (
            isinstance(goal, (int, float)) and math.isfinite(goal) and abs(goal) <= MAX_GOAL
            and (not spec['goal_per'] or spec['goal_per'] in dict(self._fields['goal_per'].selection))
        )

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
        is_date = field.type in DATE_TYPES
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
