# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Values of a report that come from an SQL query."""

import re
import unicodedata
from dataclasses import dataclass

from odoo import fields
from odoo.exceptions import UserError, ValidationError

from .datasource import Source, check_attachments, check_operations
from .definition import field_paths, image_paths, summary_specs
from .formats import format_day, format_moment, format_number
from .sql_query import run_query

# Names that a definition can use
COLUMN_NAME_RE = re.compile(r'[A-Za-z_]\w*', re.ASCII)
# Types that the designer can choose for a column, by the one of PostgreSQL
COMPATIBLE_TYPES = {
    'integer': ('integer', 'float', 'monetary', 'char'),
    'float': ('float', 'monetary'),
    'boolean': ('boolean',),
    'date': ('date',),
    'datetime': ('datetime', 'date'),
    'char': ('char',),
}


@dataclass(slots=True)
class Column:
    """ How to print a column of the query. """
    name: str
    type: str
    currency_column: str = ''  # the one with the id of the currency, that of the company by default


class SqlSource(Source):
    """ The rows of a query. What identifies each one is its position.

    :param dict columns: ``{name: Column}`` chosen by the designer
    """

    def __init__(self, env, query, columns, max_records, record_id=None):
        super().__init__(env)
        found, self._rows = run_query(env, query, max_records + 1, record_id)
        self._positions = {name: position for position, (name, _type) in enumerate(found)}
        self._columns = {name: merge_column(name, found_type, columns.get(name)) for name, found_type in found}
        self._currencies = {}
        types = dict(found)
        for column in self._columns.values():
            if column.type == 'monetary' and types.get(column.currency_column, 'integer') != 'integer':
                raise UserError(env._("The column “%s” must be the id of a currency.", column.currency_column))

    def check_definition(self, definition):
        check_columns(self.env, definition, {name: column.type for name, column in self._columns.items()})

    def search_ids(self, data, limit, ids=None):
        positions = list(range(len(self._rows)))
        # By the last column first, as the sort is stable. Without a value, always at the end
        for item in reversed(data['order']):
            column = self._positions[item['field']]
            filled = [position for position in positions if self._rows[position][column] is not None]
            empty = [position for position in positions if self._rows[position][column] is None]
            filled.sort(key=lambda position: _sort_key(self._rows[position][column]), reverse=item['direction'] == 'desc')
            positions = filled + empty
        return positions[:limit]

    def load(self, ids, paths):
        return [self._rows[position] for position in ids]

    def iter_values(self, ids, paths):
        for position in ids:
            record = [self._rows[position]]
            yield tuple(self.read(record, path) for path in paths)

    def get_type(self, path):
        return self._columns[path].type

    def read(self, record, path):
        value = record[0][self._positions[path]]
        column = self._columns[path]
        if value is None:
            return None
        match column.type:
            case 'monetary':
                if column.currency_column in self._positions:
                    return value, record[0][self._positions[column.currency_column]] or False
                return value, self.env.company.currency_id.id
            case 'date' if hasattr(value, 'hour'):
                return fields.Datetime.context_timestamp(self.env.user, value).date()
            case 'char':
                return str(value)
        return value

    def format(self, path, value, options=None):
        if value is None:
            return ''
        env = self.env
        match self.get_type(path):
            case 'integer':
                return format_number(env, value, 0, options)
            case 'float':
                return format_number(env, value, 2, options)
            case 'monetary':
                return format_number(env, value[0], 2, options, self._get_currency(value[1]))
            case 'boolean':
                return env._("Yes") if value else env._("No")
            case 'date':
                return format_day(env, value, options)
            case 'datetime':
                return format_moment(env, value, options)
        return value

    def _get_currency(self, currency_id):
        """ Return a currency, checking only once that the id of the query exists. """
        if currency_id not in self._currencies:
            self._currencies[currency_id] = self.env['res.currency'].browse(currency_id or ()).exists()
        return self._currencies[currency_id]


def merge_column(name, found_type, column):
    """ Return a column with the type chosen by the designer, if the query still allows it. """
    if column and column.type in COMPATIBLE_TYPES[found_type]:
        return column
    return Column(name, found_type)


def check_columns(env, definition, types):
    """ Check that the columns of a normalized definition exist and are used properly.

    :param dict types: ``{name: type}`` of the columns of the query
    :raise ValidationError: at the first one that is not right
    """
    if image_paths(definition):
        raise ValidationError(env._("The images of a query cannot be printed."))
    names = [
        *field_paths(definition),
        *(path for path, _operation in summary_specs(definition)),
        *(group['field'] for group in definition['groups']),
        *(item['field'] for item in definition['data']['order']),
    ]
    for name in names:
        if name not in types:
            raise ValidationError(env._("The report uses the column “%s”, that the query does not return.", name))
    check_attachments(env, definition)
    check_operations(env, definition, types.__getitem__)


def detect_columns(env, query, record_id=None, limit=100):
    """ Run a query and return the name and type of its columns, and how many rows it has up to ``limit``. """
    columns, rows = run_query(env, query, limit, record_id)
    if not columns:
        raise UserError(env._("The query returns no column."))
    for name, _type in columns:
        if not COLUMN_NAME_RE.fullmatch(name):
            raise UserError(env._(
                "Rename the column “%s” with AS: use only letters without accents, digits and underscores.", name,
            ))
    return columns, len(rows)


def _sort_key(value):
    if isinstance(value, str):
        decomposed = unicodedata.normalize('NFKD', value)
        return ''.join(char for char in decomposed if not unicodedata.combining(char)).casefold()
    return value
