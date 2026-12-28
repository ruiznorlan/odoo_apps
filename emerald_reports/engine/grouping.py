# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Sort the records by group and calculate the summaries.

Values are read once per record and summarized here, not in the database: this
way the fields that are not stored, the related ones and the access rules work
as in the rest of the report.
"""

import math
import unicodedata
from dataclasses import dataclass, field
from datetime import timedelta

from odoo import fields
from odoo.tools.date_utils import start_of, weeknumber
from odoo.tools.misc import babel_locale_parse, format_date, get_lang

from .datasource import DATE_TYPES, NUMERIC_TYPES

MAX_KEY_LENGTH = 500  # characters that tell two groups apart


@dataclass(slots=True)
class Group:
    """ Consecutive records that share a value. The root contains all of them. """
    level: int  # -1 for the root
    name: str
    start: int
    end: int = 0
    summaries: dict = field(default_factory=dict)


class Grouping:
    """ Sorted ids, groups of each record and summaries of each group. """

    def __init__(self, source, groups, specs, ids):
        self.source = source
        self.groups = groups
        self.first_week_day = int(get_lang(source.env).week_start) - 1  # 0 is Monday
        paths = list(dict.fromkeys([group['field'] for group in groups] + [path for path, _operation in specs]))
        rows = self._read(ids, paths) if paths else []
        columns = {path: position for position, path in enumerate(paths)}

        # Sort by the last group first: the sort is stable, so the records of
        # the innermost group keep the order of the search
        keys = []
        positions = list(range(len(ids)))
        for group in groups:
            column = columns[group['field']]
            keys.append([self._make_key(group, row[column]) for row in rows])
        for group, group_keys in reversed(list(zip(groups, keys, strict=True))):
            filled = [position for position in positions if group_keys[position][0] is not None]
            empty = [position for position in positions if group_keys[position][0] is None]
            filled.sort(key=lambda position: group_keys[position][1], reverse=group['direction'] == 'desc')
            # Without a value, always at the end
            positions = filled + empty

        self.ids = [ids[position] for position in positions]
        self.root = Group(-1, '', 0, len(ids))
        # For each record, its group at every level
        self.groups_by_record = []
        self._build_groups(positions, keys)
        self._summarize(specs, columns, [rows[position] for position in positions] if rows else [])

    def _read(self, ids, paths):
        """ Return the values of each record. The long texts are cut, as all of them are kept in memory. """
        texts = [
            (position, MAX_KEY_LENGTH if any(group['field'] == path for group in self.groups) else 1)
            for position, path in enumerate(paths) if self.source.get_type(path) in ('char', 'text')
        ]
        rows = []
        for row in self.source.iter_values(ids, paths):
            if texts:
                row = list(row)  # noqa: PLW2901
                for position, length in texts:
                    # To count them, it is enough to know that there is one
                    row[position] = (row[position] or '')[:length]
            rows.append(row)
        return rows

    def _build_groups(self, positions, keys):
        self.all_groups = [self.root]
        current = []
        previous = None
        for index, position in enumerate(positions):
            identities = [group_keys[position][0] for group_keys in keys]
            if identities != previous:
                same = 0
                if previous is not None:
                    while identities[same] == previous[same]:
                        same += 1
                for group in current[same:]:
                    group.end = index
                current = current[:same] + [
                    Group(level, self._make_name(self.groups[level], keys[level][position]), index)
                    for level in range(same, len(keys))
                ]
                self.all_groups.extend(current[same:])
                previous = identities
            self.groups_by_record.append(current)
        for group in current:
            group.end = len(positions)

    def _make_key(self, group, value):
        """ Return what identifies the group of a value, how to sort it and the value.

        Only the same value gives the same sorting key. Otherwise the records of two
        groups with the same name would be mixed, and each group split in several.
        """
        field_type = self.source.get_type(group['field'])
        if _is_empty(value, field_type):
            return None, None, None
        if field_type in DATE_TYPES:
            if field_type == 'datetime' and group['interval']:
                value = fields.Datetime.context_timestamp(self.source.env.user, value).date()
            if group['interval']:
                if group['interval'] == 'week':
                    value -= timedelta(days=(value.weekday() - self.first_week_day) % 7)
                else:
                    value = start_of(value, group['interval'])
            return value, value.isoformat(), value
        match field_type:
            case 'many2one':
                return value[0], (_text_key(value[1]), value[0]), value
            case 'monetary' | 'integer' | 'float' | 'boolean':
                return value, value, value
            case _:
                return value, (_text_key(self.source.format(group['field'], value)), value), value

    def _make_name(self, group, key):
        value = key[2]
        env = self.source.env
        if value is None:
            return env._("None")
        match group['interval']:
            case None:
                return self.source.format(group['field'], value)
            case 'day':
                return format_date(env, value)
            case 'week':
                locale = babel_locale_parse(get_lang(env).code)
                year, week = weeknumber(locale, value, self.first_week_day)
                return env._("Week %(week)s of %(year)s", week=week, year=year)
            case 'month':
                return format_date(env, value, date_format='LLLL yyyy')
            case 'quarter':
                return format_date(env, value, date_format='QQQ yyyy')
            case 'year':
                return format_date(env, value, date_format='yyyy')

    # -------------------------------------------------------------------------
    # Summaries
    # -------------------------------------------------------------------------

    def _summarize(self, specs, columns, rows):
        for path, operation in specs:
            column = [row[columns[path]] for row in rows]
            for group in self.all_groups:
                group.summaries[path, operation] = self._calculate(path, operation, column[group.start:group.end])

    def _calculate(self, path, operation, values):
        """ Return the values to print: amounts in different currencies are never added up. """
        field_type = self.source.get_type(path)
        if operation == 'count':
            return [sum(not _is_empty(value, field_type) for value in values)]
        if field_type != 'monetary':
            values = [value for value in values if value is not None and value is not False]
            result = _aggregate(operation, values)
            if not values and field_type == 'float' and not path.startswith('@'):
                # With the decimals of its column
                result = 0.0 if operation == 'sum' else None
            return [] if result is None else [result]
        by_currency = {}
        for value in values:
            if value is not None:
                by_currency.setdefault(value[1], []).append(value[0])
        if len(by_currency) > 1:
            # A zero without currency adds nothing
            by_currency = {
                currency: amounts for currency, amounts in by_currency.items() if currency or any(amounts)
            }
        return [
            (_aggregate(operation, amounts), currency)
            for currency, amounts in sorted(by_currency.items())
        ]


def _is_empty(value, field_type):
    """ Return whether there is no value. Zero and the boolean ``False`` are values. """
    if value is None:
        return True
    return not value and field_type not in NUMERIC_TYPES | {'boolean'}


def _aggregate(operation, values):
    if not values:
        return 0 if operation == 'sum' else None
    match operation:
        case 'sum':
            # The sum of integers is another one, also when it is printed
            return sum(values) if all(isinstance(value, int) for value in values) else math.fsum(values)
        case 'average':
            return math.fsum(values) / len(values)
        case 'minimum':
            return min(values)
        case 'maximum':
            return max(values)


def _text_key(text):
    """ Sort without regard to accents and case. """
    decomposed = unicodedata.normalize('NFKD', text or '')
    return ''.join(char for char in decomposed if not unicodedata.combining(char)).casefold()
