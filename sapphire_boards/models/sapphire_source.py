# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import time
from collections import defaultdict
from datetime import UTC, date, datetime

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.orm.models import READ_GROUP_DISPLAY_FORMAT
from odoo.tools import babel_locale_parse, date_utils, format_date, get_lang

from .sapphire_piece import (
    DATE_GRANULARITIES,
    DEFAULT_LIMIT,
    FILLED_GRANULARITIES,
    LINE_TYPES,
    MAX_LIMIT,
    MAX_SIDE,
    MAX_SIDE_DATES,
    MEASURE_FUNCTIONS,
    PAIR_TYPES,
    SHARE_TYPES,
)
from .sapphire_piece_filter import AUTHOR_GROUP, NO_DATE, SOURCE_PREFIX, STEPS
from odoo.addons.sapphire_boards.engine import python_code, sql_query

MAX_ROWS = 10000
SAMPLE_ROWS = 20
DEFAULT_TIMEOUT = 10  # seconds
NUMBER_TYPES = ('integer', 'float', 'monetary')
DATE_TYPES = ('date', 'datetime')
# They get the period of the board, so the source filters it by itself
DATE_PARAMETERS = {'date_from', 'date_until'}


class SapphireSource(models.Model):
    """ Data that an SQL query or some Python code calculate, for what cannot be measured by choosing fields.

    The pieces use it like any other data: their ``model`` is ``source:`` and its id. The source returns a table, that is
    filtered, grouped and added up here. It only knows the access rights of Odoo if it is Python, so each source says who
    can use it.
    """
    _name = 'sapphire.source'
    _description = "Sapphire Source"
    _order = 'name, id'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    source_type = fields.Selection([('sql', "SQL"), ('python', "Python")], string="Written in", required=True, default='sql')
    # Not for who can only use the source: it can show how the data are protected
    query = fields.Text(string="SQL Query", groups=AUTHOR_GROUP)
    code = fields.Text(string="Python Code", groups=AUTHOR_GROUP)
    column_ids = fields.One2many('sapphire.source.column', 'source_id', string="Columns", copy=True)
    company_id = fields.Many2one(
        'res.company', string="Company", index='btree_not_null', help="Leave it empty to use the source in every company.",
    )
    reader_ids = fields.Many2many(
        'res.users', 'sapphire_source_reader_rel', 'source_id', 'user_id', string="Users who can use it",
        copy=False, domain=[('share', '=', False)],
    )
    reader_group_ids = fields.Many2many(
        'res.groups', 'sapphire_source_reader_group_rel', 'source_id', 'group_id', string="Groups that can use it", copy=False,
    )
    is_sql_configured = fields.Boolean(string="SQL Is Configured", compute='_compute_is_sql_configured')

    @api.depends_context('uid')
    def _compute_is_sql_configured(self):
        self.is_sql_configured = sql_query.is_configured(self.env)

    @api.constrains('source_type', 'code')
    def _check_code(self):
        for source in self:
            if source.source_type == 'python' and source.sudo().code:
                python_code.check_code(self.env, source.sudo().code)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        pieces = self.env['sapphire.piece'].sudo().search([('model', 'in', [source._get_key() for source in self])])
        if pieces:
            raise UserError(self.env._(
                "These boards use the source: %s. Archive it, or remove their pieces first.", ', '.join(set(pieces.board_id.mapped('name'))),
            ))

    def _get_key(self):
        return f'{SOURCE_PREFIX}{self.id}'

    # -------------------------------------------------------------------------
    # Run
    # -------------------------------------------------------------------------

    def _get_used_names(self):
        """ Return the names of the values that the source takes into account. """
        source = self.sudo()
        if source.source_type == 'sql':
            return sql_query.get_parameters(source.query)
        return python_code.get_names(source.code)

    def _run(self, start=None, stop=None, filters=None):
        """ Return the table of a source, for the current user.

        :param dict filters: by its name, such as ``filter_partner_id``, the ids of each filter. 0 is for the records without it
        :return: ``([(name, type)], [row])``, where the type is ``None`` if the values do not tell it
        """
        self.ensure_one()
        self.check_access('read')
        source = self.sudo()
        filters = filters or {}
        timeout = max(1, self.env['ir.config_parameter'].sudo().get_int('sapphire_boards.source_timeout', DEFAULT_TIMEOUT))
        values = {
            'user_id': self.env.uid,
            'company_ids': self.env.companies.ids,
            'lang': self.env.lang or 'en_US',
            'tz': str(self.env.tz),
            'date_from': start,
            'date_until': stop,
        }
        show_errors = self.env.user.has_group(AUTHOR_GROUP)
        if source.source_type == 'sql':
            if not (source.query or '').strip():
                raise UserError(self.env._("The source has no query yet."))
            columns, rows = sql_query.run_query(
                self.env, source.query, {**values, **filters}, MAX_ROWS + 1, timeout, show_errors,
            )
        else:
            if not (source.code or '').strip():
                raise UserError(self.env._("The source has no code yet."))
            # As the domains of Odoo write the records without a value
            filters = {name: [value or False for value in ids] for name, ids in filters.items()}
            names, rows = python_code.run_code(
                self.env, source.code, {**values, 'filters': defaultdict(lambda: None, filters)}, timeout, show_errors,
            )
            columns = [(name, self._guess_type(row[index] for row in rows)) for index, name in enumerate(names)]
        if len(rows) > MAX_ROWS:
            # Without some of them, every total would be wrong
            raise UserError(self.env._("The source returns more than %s rows. It has to add them up.", MAX_ROWS))
        if len({name for name, _type in columns}) != len(columns):
            raise UserError(self.env._("The query returns two columns with the same name. Rename one of them with AS."))
        return columns, rows

    @api.model
    def _guess_type(self, values):
        types = {type(value) for value in values if value is not None and value is not False}
        if not types:
            return None
        if types <= {bool}:
            return 'boolean'
        if types <= {int}:
            return 'integer'
        if types <= {int, float}:
            return 'float'
        if types <= {date}:
            return 'date'
        return 'datetime' if types <= {datetime} else 'char'

    def action_test(self):
        """ Run the source, keep its columns and show the first rows. """
        self.ensure_one()
        self.check_access('write')
        started = time.monotonic()
        columns, rows = self._run()
        elapsed = round((time.monotonic() - started) * 1000)
        if columns:
            # Without rows, the code does not tell which columns it has
            self._update_columns(columns)
        test = self.env['sapphire.source.test'].create({
            'source_id': self.id,
            'summary': self.env._("%(rows)s rows and %(columns)s columns in %(time)s ms", rows=len(rows), columns=len(columns), time=elapsed),
            'sample': self._format_sample(columns, rows[:SAMPLE_ROWS]),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Result"),
            'res_model': test._name,
            'res_id': test.id,
            'views': [(False, 'form')],
            'target': 'new',
        }

    def _update_columns(self, columns):
        """ Keep what was written about the columns that are still there. """
        known = {column.name: column for column in self.column_ids}
        commands = [fields.Command.delete(column.id) for name, column in known.items() if name not in dict(columns)]
        for sequence, (name, column_type) in enumerate(columns):
            column = known.get(name)
            if not column:
                label = name.replace('_', ' ').strip().capitalize() or name
                commands.append(fields.Command.create({
                    'name': name, 'label': label, 'column_type': column_type or 'char', 'sequence': sequence,
                }))
                continue
            values = {'sequence': sequence}
            if column_type and column_type != column.column_type and not {column_type, column.column_type} <= set(NUMBER_TYPES):
                values['column_type'] = column_type
            commands.append(fields.Command.update(column.id, values))
        self.column_ids = commands

    def _format_sample(self, columns, rows):
        header = Markup().join(Markup('<th>%s</th>') % name for name, _type in columns)
        body = Markup().join(
            Markup('<tr>%s</tr>') % Markup().join(Markup('<td>%s</td>') % ('' if value is None else value) for value in row)
            for row in rows
        )
        return Markup('<table class="table table-sm"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>') % (header, body)

    # -------------------------------------------------------------------------
    # Pieces
    # -------------------------------------------------------------------------

    def _describe(self):
        """ Return the same as ``sapphire.piece.describe_model``. """
        columns = self.column_ids
        measures = [{'id': '__count', 'label': self.env._("Quantity"), 'type': 'integer'}] + [
            {'id': f'{column.name}:sum', 'label': column.label, 'type': column.column_type}
            # Nobody adds up the ids of the records
            for column in columns if column.column_type in NUMBER_TYPES and column.name != 'id' and not column.name.endswith('_id')
        ]
        groups = [
            {
                'id': f'{column.name}:month' if column.column_type in DATE_TYPES else column.name,
                'label': column.label,
                'type': 'date' if column.column_type in DATE_TYPES else column.column_type,
                'relation': False,
            }
            for column in columns if column.column_type not in NUMBER_TYPES
        ]
        dates = [{'id': column.name, 'label': column.label} for column in columns if column.column_type in DATE_TYPES]
        return {
            'label': self.name, 'measures': measures, 'groups': groups, 'dates': dates,
            'main_date': dates[0]['id'] if dates else None, 'is_source': True,
        }

    def _check_spec(self, spec):
        """ :raise ValidationError: if a piece asks for what the source has not """
        for measure in (spec['measure'], spec['piece_type'] == 'scatter' and spec['measure2']):
            if measure:
                self._get_measure(measure)
        for groupby in (spec['groupby'], spec['piece_type'] in PAIR_TYPES and spec['groupby2']):
            if groupby:
                name, _separator, granularity = groupby.partition(':')
                is_date = self._get_column(name).column_type in DATE_TYPES
                if is_date != (granularity in DATE_GRANULARITIES) or (granularity and not is_date):
                    raise ValidationError(self.env._("The data cannot be split by “%s”.", groupby))
        if spec['date_field'] and spec['date_field'] != NO_DATE and self._get_column(spec['date_field']).column_type not in DATE_TYPES:
            raise ValidationError(self.env._("“%s” is not a date.", spec['date_field']))
        if spec['piece_type'] == 'map':
            raise ValidationError(self.env._("A map needs the data split by country or by province."))
        if spec['domain'] not in (False, '', '[]'):
            raise ValidationError(self.env._("The data of a source are filtered in the source."))

    def _get_column(self, name):
        column = self.column_ids.filtered(lambda column: column.name == name)
        if not column:
            raise ValidationError(self.env._("“%s” is not available.", name))
        return column

    def _get_measure(self, measure):
        """ Return the name of a column, how to add it up and the type of the result. """
        if measure == '__count':
            return None, 'count', 'integer'
        name, _separator, function = (measure or '').partition(':')
        column = self._get_column(name)
        if function not in MEASURE_FUNCTIONS or column.column_type not in NUMBER_TYPES:
            raise ValidationError(self.env._("“%s” cannot be measured.", measure))
        return name, function, 'float' if function == 'avg' and column.column_type == 'integer' else column.column_type

    def _read_piece(self, spec, query):
        """ Return the same as ``sapphire.piece._read_groups``, without the domains: there are no records to open. """
        self._check_spec(spec)
        Piece = self.env['sapphire.piece']
        used_names = self._get_used_names()
        has_parameters = bool(DATE_PARAMETERS & used_names)
        groupby_date = spec['groupby'] and ':' in spec['groupby'] and spec['groupby'].partition(':')[0]
        date_columns = self.column_ids.filtered(lambda column: column.column_type in DATE_TYPES).mapped('name')
        date_name = spec['date_field'] or groupby_date or (date_columns[0] if date_columns else None)
        follows_period = spec['date_field'] != NO_DATE and (has_parameters or bool(date_name))
        (start, stop, step), matches, parameters, ignored = self._apply_filters(
            query.get('filters'), Piece._resolve_period(query.get('period')), date_name if follows_period else None,
            follows_period, used_names,
        )
        tables = {}

        def read(days):
            """ Return the rows of some days, as dictionaries. """
            key = days if has_parameters and follows_period else None
            if key not in tables:
                names, rows = self._run(*(key or (None, None)), filters=parameters)
                names = [name for name, _type in names]
                rows = [dict(zip(names, row, strict=True)) for row in rows]
                missing = {column.name for column in self.column_ids} - set(names)
                if rows and missing:
                    raise UserError(self.env._("The source no longer returns “%s”. Ask its author to test it again.", min(missing)))
                tables[key] = [row for row in rows if all(match(row) for match in matches)]
            rows = tables[key]
            if not has_parameters and follows_period and any(days):
                rows = [row for row in rows if self._is_between(row[date_name], *days)]
            return rows

        name, function, value_type = self._get_measure(spec['measure'])

        def add_up(rows):
            return self._add_up(rows, name, function)

        rows = read((start, stop))
        if spec['compare'] == 'year':
            step = STEPS['year']
        tomorrow = fields.Date.context_today(self) + STEPS['day']
        can_compare = bool(spec['compare'] and follows_period and start and stop and start < min(stop, tomorrow))
        result = {
            'status': 'ok', 'piece_type': spec['piece_type'], 'type': value_type, 'ignored': ignored,
            'ignores_period': not follows_period and spec['date_field'] != NO_DATE and bool(start or stop),
        }
        if value_type == 'monetary':
            result['currency_id'] = self.env.company.currency_id.id
        if not spec['groupby']:
            result['total'] = add_up(rows)
            if spec['piece_type'] == 'goal':
                result['goal'] = Piece._get_period_goal(spec, *((start, stop) if follows_period else (None, None)))
                result['follows_period'] = follows_period
            if spec['piece_type'] == 'kpi' and query.get('trend') is True and date_name and follows_period:
                try:
                    result['trend'] = self._read_trend(rows, date_name, start, stop, has_parameters, add_up, function)
                except (UserError, ValueError, OverflowError):
                    # As in the pieces of Odoo: without it, the total is still shown
                    result['trend'] = False
            if can_compare:
                elapsed = Piece._get_elapsed_range(start, stop)
                previous = Piece._shift_range(*elapsed, step)
                result['previous'] = add_up(read(previous))
                result['previous_label'] = Piece._format_range(*previous)
                result['comparable'] = result['total'] if elapsed == (start, stop) else add_up(read(elapsed))
            return result

        groupby = spec['groupby']
        piece_type = spec['piece_type']
        limit = min(spec['limit'] or DEFAULT_LIMIT, MAX_LIMIT)
        result['group_label'] = self._get_column(groupby.partition(':')[0]).label
        result['is_date'] = ':' in groupby
        if piece_type in PAIR_TYPES:
            return dict(result, **self._read_pairs(rows, groupby, spec['groupby2'], add_up))
        groups = self._split(rows, groupby)
        if spec['sort'] == 'group' and ':' in groupby and piece_type != 'scatter':
            is_period = follows_period and groupby_date == date_name
            end = min(stop, max(tomorrow, start + STEPS['day'])) if start and stop and start < stop else None
            keys = self._fill_periods(groups, groupby, (start, end) if is_period and end else None)
            values = [add_up(groups.get(key, [])) for key in keys]
            dated = [key for key in keys if key]
            result['truncated'] = 'last' if len(dated) > limit else False
            shown = keys[max(0, len(dated) - limit):]
            values = values[len(keys) - len(shown):]
            if can_compare and is_period and piece_type in LINE_TYPES:
                before = {key: add_up(group) for key, group in self._split(read(Piece._shift_range(start, stop, step)), groupby).items()}
                previous = Piece._align_periods(before, shown, groupby.partition(':')[2], (start, stop), step)
                if previous:
                    result['previous'] = previous
                    result['previous_label'] = Piece._format_range(*Piece._shift_range(start, stop, step))
        else:
            totals = {key: add_up(group) for key, group in groups.items()}
            labels = {key: self._format_key(groupby, key) for key in totals}
            keys = sorted(totals, key=lambda key: (key is False, str(key) if ':' in groupby else labels[key].casefold()))
            if spec['sort'] != 'group' or piece_type == 'scatter':
                keys.sort(key=totals.get, reverse=spec['sort'] != 'value_asc' or piece_type == 'scatter')
            result['truncated'] = 'first' if len(keys) > limit else False
            shown = keys[:limit]
            values = [totals[key] for key in shown]
        result['rows'] = [
            {'key': key, 'label': self._format_key(groupby, key), 'value': value} for key, value in zip(shown, values, strict=True)
        ]
        if piece_type == 'scatter':
            name2, function2, result['type2'] = self._get_measure(spec['measure2'])
            for row in result['rows']:
                row['value2'] = self._add_up(groups[row['key']], name2, function2)
            result['measure_label'], result['measure_label2'] = (
                self._get_column(column).label if column else self.env._("Quantity") for column in (name, name2)
            )
        if piece_type in SHARE_TYPES:
            is_whole = function in ('count', 'sum')
            result['total'] = add_up(rows) if is_whole else sum(row['value'] for row in result['rows'])
        return result

    def _read_pairs(self, rows, groupby, groupby2, add_up):
        sides = []
        for side in (groupby, groupby2):
            groups = self._split(rows, side)
            if ':' in side:
                sides.append(sorted(groups, key=lambda key: key or '', reverse=True)[:MAX_SIDE_DATES])
            else:
                sides.append(sorted(groups, key=lambda key: add_up(groups[key]), reverse=True)[:MAX_SIDE])
        pairs = defaultdict(list)
        for row in rows:
            pairs[self._get_row_key(groupby, row), self._get_row_key(groupby2, row)].append(row)
        shown = [pair for pair in pairs if pair[0] in sides[0] and pair[1] in sides[1]]
        result = [{
            'key': key, 'label': self._format_key(groupby, key),
            'key2': key2, 'label2': self._format_key(groupby2, key2),
            'value': add_up(pairs[key, key2]),
        } for key, key2 in shown]
        return {
            'rows': sorted(result, key=lambda row: -row['value']),
            'truncated': 'first' if len(shown) < len(pairs) else False,
            'group_label2': self._get_column(groupby2.partition(':')[0]).label,
            'is_date2': ':' in groupby2,
        }

    def _apply_filters(self, filters, period, date_name, follows_period, used_names):
        """ Apply the filters of the board to the source.

        :return: the period, the conditions of the rows, the parameters of the source and the positions of the ignored filters
        """
        Piece = self.env['sapphire.piece']
        start, stop, step = period
        shortest = None
        matches, parameters, ignored = [], {}, []
        for index, board_filter in enumerate(filters or []):
            field = Piece._get_filter_field(board_filter)
            path, _separator, granularity = board_filter['groupby'].partition(':')
            values = board_filter['values']
            is_own = board_filter['model'] == self._get_key()
            name = path.rpartition('.')[2]
            if granularity and follows_period and len(values) == 1 and values[0] and (not is_own or path == date_name):
                days = Piece._get_group_range(field, granularity, values[0])
                start = max(start or days[0], days[0])
                stop = min(stop or days[1], days[1])
                shortest = min(shortest or (*days, STEPS[granularity]), (*days, STEPS[granularity]), key=lambda group: group[1] - group[0])
            elif is_own:
                self._get_column(path)
                matches.append(lambda row, groupby=board_filter['groupby'], keys=frozenset(values): self._get_row_key(groupby, row) in keys)
            elif field.type == 'many2one' and all(value is False or type(value) is int for value in values):
                ids = [value or 0 for value in values]
                if f'filter_{name}' in used_names:
                    known = parameters.get(f'filter_{name}')
                    parameters[f'filter_{name}'] = [value for value in ids if known is None or value in known]
                elif name in self.column_ids.filtered(lambda column: column.column_type == 'integer').mapped('name'):
                    matches.append(lambda row, name=name, ids=frozenset(ids): (row[name] or 0) in ids)
                else:
                    ignored.append(index)
            else:
                ignored.append(index)
        return (start, stop, step or (shortest and shortest[2])), matches, parameters, ignored

    # -------------------------------------------------------------------------
    # Rows
    # -------------------------------------------------------------------------

    def _get_day(self, value):
        """ Return the day of a date for the user: those with time are in UTC, as in Odoo. """
        if isinstance(value, datetime):
            return value.replace(tzinfo=UTC).astimezone(self.env.tz).date()
        if value is not None and not isinstance(value, date):
            raise UserError(self.env._("“%s” is not a date.", value))
        return value

    def _is_between(self, value, start, stop):
        day = self._get_day(value)
        return bool(day) and (not start or day >= start) and (not stop or day < stop)

    @staticmethod
    def _add_up(rows, name, function):
        if function == 'count':
            return len(rows)
        values = [row[name] for row in rows if isinstance(row[name], (int, float))]
        if not values:
            return 0
        total = sum(values)
        return {'sum': total, 'avg': total / len(values), 'min': min(values), 'max': max(values)}[function]

    def _get_row_key(self, groupby, row):
        name, _separator, granularity = groupby.partition(':')
        value = row[name]
        if granularity:
            day = self._get_day(value)
            return self.env['sapphire.piece']._get_start_of(day, granularity).isoformat() if day else False
        return False if value in (None, '') else value

    def _read_trend(self, rows, date_name, start, stop, has_parameters, add_up, function):
        """ Return the same as ``sapphire.piece._read_trend``. """
        Piece = self.env['sapphire.piece']
        days = Piece._get_trend_days(start, stop)
        if not days or (has_parameters and not all(self._is_between(row[date_name], start, stop) for row in rows)):
            # The code chose the rows by another date: the line would not add up to the total
            return False
        rows = [row for row in rows if self._is_between(row[date_name], *days[:2])]
        groups = self._split(rows, f'{date_name}:{days[2]}')
        values = {fields.Date.to_date(key): add_up(items) for key, items in groups.items()}
        return Piece._build_trend(values, *days, is_sum=function in ('sum', 'count'))

    def _split(self, rows, groupby):
        groups = defaultdict(list)
        for row in rows:
            groups[self._get_row_key(groupby, row)].append(row)
        return groups

    def _format_key(self, groupby, key):
        name, _separator, granularity = groupby.partition(':')
        if granularity == 'week' and key:
            # As Odoo does: the first week of the year is not the same in every language
            year, week = date_utils.weeknumber(babel_locale_parse(get_lang(self.env).code), fields.Date.to_date(key))
            return f'W{week} {year:04}'
        if granularity and key:
            return format_date(self.env, key, date_format=READ_GROUP_DISPLAY_FORMAT[granularity])
        if self._get_column(name).column_type == 'boolean':
            return self.env._("Yes") if key else self.env._("No")
        return self.env._("None") if key is False else str(key)

    def _fill_periods(self, groups, groupby, bounds):
        """ Return the keys of some periods by date, with the empty ones among them and those without date at the end. """
        Piece = self.env['sapphire.piece']
        keys = sorted(key for key in groups if key)
        undated = [False] if False in groups else []
        months = FILLED_GRANULARITIES.get(groupby.partition(':')[2])
        if months and keys:
            numbers = [Piece._get_month_number(key) // months for key in keys]
            first, last = min(numbers), max(numbers)
            if bounds:
                first = min(first, Piece._get_month_number(bounds[0].replace(day=1)) // months)
                last = max(last, Piece._get_month_number((bounds[1] - STEPS['day']).replace(day=1)) // months)
            if last - first < MAX_LIMIT:
                keys = [date(number * months // 12, number * months % 12 + 1, 1).isoformat() for number in range(first, last + 1)]
        return keys + undated


class SapphireSourceColumn(models.Model):
    _name = 'sapphire.source.column'
    _description = "Sapphire Source Column"
    _order = 'source_id, sequence, id'
    _rec_name = 'label'

    source_id = fields.Many2one('sapphire.source', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer()
    name = fields.Char(string="Column", required=True, readonly=True, copy=True)
    label = fields.Char(required=True, translate=True)
    column_type = fields.Selection(
        [
            ('char', "Text"), ('integer', "Whole number"), ('float', "Number"), ('monetary', "Amount"), ('boolean', "Yes or no"),
            ('date', "Date"), ('datetime', "Date and time"),
        ],
        string="Type", required=True, default='char',
    )


class SapphireSourceTest(models.TransientModel):
    _name = 'sapphire.source.test'
    _description = "Result of a Sapphire Source"

    source_id = fields.Many2one('sapphire.source', readonly=True)
    summary = fields.Char(readonly=True)
    sample = fields.Html(readonly=True, sanitize=False)
