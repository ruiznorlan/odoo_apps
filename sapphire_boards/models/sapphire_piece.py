# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast
from datetime import date, datetime

from psycopg2 import DataError

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

from .sapphire_piece_filter import DATE_TYPES, NO_DATE, STEPS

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
SPEC_FIELDS = ('piece_type', 'model', 'domain', 'measure', 'groupby', 'limit', 'sort', 'date_field', 'compare')
# The answers of a piece without choices
EMPTY_SPEC = {
    'piece_type': 'kpi', 'domain': '[]', 'measure': '__count', 'groupby': False, 'limit': 0, 'sort': 'value',
    'date_field': False, 'compare': False,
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
    date_field = fields.Char(
        string="Date of the period",
        help="The date that the period of the board filters. Empty for the main one of the data, and “none” for no date.",
    )
    compare = fields.Selection([('previous', "Previous period"), ('year', "Previous year")], string="Compare with")
    x = fields.Integer()
    y = fields.Integer()
    w = fields.Integer(default=8)
    h = fields.Integer(default=15)

    _place = models.Constraint(
        f'CHECK (x >= 0 AND y >= 0 AND h BETWEEN 1 AND 200 AND w >= 1 AND x + w <= {COLUMNS})',
        "The piece is outside of the board.",
    )

    @api.constrains('model', 'domain', 'measure', 'groupby', 'limit', 'date_field')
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
    def get_data(self, query=None):
        """ Return the data of a piece with the access rights of who looks at it.

        :param dict query: the period and the filters of the board, see ``sapphire_piece_filter.py``
        """
        self.ensure_one()
        self.check_access('read')
        return self._read_data(self._get_spec(), query)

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
            Model = self._check_model_spec({**EMPTY_SPEC, 'model': model})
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
        dates = [{'id': group['id'].partition(':')[0], 'label': group['label']} for group in groups if group['type'] == 'date']
        return {'label': label, 'measures': measures, 'groups': groups, 'dates': dates, 'main_date': self._get_main_date(Model)}

    # -------------------------------------------------------------------------
    # Data
    # -------------------------------------------------------------------------

    def _read_data(self, spec, query=None):
        try:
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
            'status': 'ok', 'type': value_type,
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
        limit = min(spec['limit'] or DEFAULT_LIMIT, MAX_LIMIT)
        if ':' in groupby:
            # Some write it for "never", and Odoo cannot calculate the end of that year
            never = ~Domain(groupby.partition(':')[0], '>=', '9999-01-01')
            domain &= never
            every_date &= never
            result['domain'] = list(domain)
        result['group_label'] = self._get_field(Model, groupby.partition(':')[0])._description_string(self.env)
        if spec['sort'] == 'group' and ':' in groupby:
            is_period = groupby.partition(':')[0] == date_path
            end = min(stop, max(tomorrow, start + STEPS['day'])) if start and stop and start < stop else None
            groups, truncated = self._read_periods(
                Model, domain, groupby, aggregate, limit, (start, end) if is_period and end else None,
            )
            months = FILLED_GRANULARITIES.get(groupby.partition(':')[2])
            if can_compare and is_period and months and spec['piece_type'] == 'line' and groups:
                # The whole period, each month with the one at the same distance from the beginning
                previous = self._shift_range(start, stop, step)
                before = Model.formatted_read_group(
                    every_date & self._get_range_domain(Model, date_path, *previous), [groupby], [aggregate],
                    order=groupby, limit=MAX_LIMIT,
                )
                values = {self._get_month_number(group[groupby][0]) // months: group[aggregate] or 0 for group in before}
                first, last, previous_first, previous_last = (
                    self._get_month_number(day.replace(day=1)) // months
                    for day in (start, stop - STEPS['day'], previous[0], previous[1] - STEPS['day'])
                )
                distance = first - previous_first
                # 30 days can touch two months or three: then there is no month for each month
                if values and last - first == previous_last - previous_first:
                    result['previous'] = [
                        values.get(self._get_month_number(group[groupby][0]) // months - distance, 0) for group in groups
                    ]
                    result['previous_label'] = self._format_range(*previous)
        else:
            order = {
                'value': f'{aggregate} DESC, {groupby}',
                'value_asc': f'{aggregate} ASC, {groupby}',
            }.get(spec['sort'], groupby)
            groups = Model.formatted_read_group(domain, [groupby], [aggregate], order=order, limit=limit + 1)
            groups, truncated = groups[:limit], 'first' if len(groups) > limit else False
        result['truncated'] = truncated
        result['rows'] = [{
            'value': group[aggregate] or 0,
            'domain': group['__extra_domain'],
            **self._format_group(Model, groupby, group[groupby]),
        } for group in groups]
        if spec['piece_type'] == 'pie':
            # The shares are of everything, also of what is not shown
            if truncated and (spec['measure'] == '__count' or spec['measure'].endswith(':sum')):
                [total] = Model.formatted_read_group(domain, [], [aggregate])
                result['total'] = total[aggregate] or 0
            else:
                result['total'] = sum(row['value'] for row in result['rows'])
        return result

    def _read_total(self, Model, domain, aggregate, date_path, days):
        [total] = Model.formatted_read_group(domain & self._get_range_domain(Model, date_path, *days), [], [aggregate])
        return total[aggregate] or 0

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
        model_name = spec['model']
        Model = self.env.get(model_name) if isinstance(model_name, str) else None
        if Model is None or Model._abstract or Model._transient:
            raise ValidationError(self.env._("The data “%s” is not available.", model_name))
        limit = spec['limit']
        texts = [value for name, value in spec.items() if name not in ('model', 'limit')]
        if not isinstance(limit, int) or limit < 0 or not all(text is False or isinstance(text, str) for text in texts):
            raise ValidationError(self.env._("The piece has a value that is not valid."))
        self._get_aggregate(Model, spec['measure'])
        if spec['groupby']:
            self._check_groupby(Model, spec['groupby'])
        if spec['date_field'] and spec['date_field'] != NO_DATE and self._get_field(Model, spec['date_field']).type not in DATE_TYPES:
            raise ValidationError(self.env._("“%s” is not a date.", spec['date_field']))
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
