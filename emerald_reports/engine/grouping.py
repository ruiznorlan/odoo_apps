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
from odoo.exceptions import UserError
from odoo.tools.date_utils import start_of, weeknumber
from odoo.tools.misc import babel_locale_parse, format_date, get_lang

from .datasource import DATE_TYPES, NUMERIC_TYPES

OTHERS = object()  # identity of the group with the ones that are not shown
MAX_KEY_LENGTH = 500  # characters that tell two groups apart


@dataclass(slots=True)
class Group:
    """ Consecutive records that share a value. The root contains all of them. """
    level: int  # -1 for the root
    name: str
    start: int
    end: int = 0
    summaries: dict = field(default_factory=dict)
    position: int = -1  # among the groups of its records, that can be several of the same level
    depth: int = 0  # how many groups of the same level contain it
    key: object = None  # value that its records share, once grouped by interval


class Grouping:
    """ Sorted ids, groups of each record and summaries of each group.

    :param list specs: ``(field, operation)`` to summarize, also the ones that sort the groups
    :param list running_totals: the ones of the definition that have to be calculated
    :param tuple values: fields and the values of each record, if they have already been read
    """

    def __init__(self, source, groups, specs, ids, running_totals=(), values=None):
        self.source = source
        self.groups = groups
        self.first_week_day = int(get_lang(source.env).week_start) - 1  # 0 is Monday
        paths = list(dict.fromkeys([
            *(group['field'] for group in groups), *(path for path, _operation in specs),
            *(path for total in running_totals for path in get_running_paths(total)),
        ]))
        if values:
            paths, rows = values
        else:
            rows = read_values(source, ids, paths, {group['field'] for group in groups}) if paths else []
        self._columns = {path: position for position, path in enumerate(paths)}
        self._rows = rows

        self._keys = keys = []
        for group in groups:
            column = self._columns[group['field']]
            keys.append([self._make_key(group, row[column]) for row in rows])
        # For each hierarchical group, the ancestors of each value and itself: {level: {id: [id]}}
        self._branches = {}
        self._names = {}
        # Inside of each group, the records keep the order of the search
        positions = self._sort(list(range(len(ids))), 0)

        self.ids = [ids[position] for position in positions]
        self.root = Group(-1, '', 0, len(positions))
        # For each record, its group at every level
        self.groups_by_record = []
        self._build_groups(positions, keys)
        rows = [rows[position] for position in positions] if rows else []
        self._summarize(specs, rows)
        self.running_totals = {total['name']: self._accumulate(total, rows) for total in running_totals}
        # They are no longer needed
        del self._rows, self._keys

    def _build_groups(self, positions, keys):
        self.all_groups = [self.root]
        current = []
        previous = None
        for index, position in enumerate(positions):
            identities = []
            for level, group_keys in enumerate(keys):
                identity = group_keys[position][0]
                identities += [(level, item) for item in self._branches.get(level, {}).get(identity, (identity,))]
            if identities != previous:
                same = 0
                if previous is not None:
                    while same < min(len(identities), len(previous)) and identities[same] == previous[same]:
                        same += 1
                for group in current[same:]:
                    group.end = index
                current = current[:same]
                for level, identity in identities[same:]:
                    current.append(Group(
                        level, self._names.get((level, identity)) or self.make_name(self.groups[level], keys[level][position][2]),
                        index, position=len(current),
                        depth=current[-1].depth + 1 if current and current[-1].level == level else 0, key=identity,
                    ))
                self.all_groups.extend(current[same:])
                previous = identities
            self.groups_by_record.append(current)
        for group in current:
            group.end = len(positions)

    # -------------------------------------------------------------------------
    # Order of the groups
    # -------------------------------------------------------------------------

    def _sort(self, positions, level):
        """ Return the records of a group sorted by the groups that it contains, from ``level`` on.

        The ones of the groups that are not shown are left out.
        """
        if level == len(self.groups) or not positions:
            return positions
        group, keys = self.groups[level], self._keys[level]
        buckets = {}
        for position in positions:
            buckets.setdefault(keys[position][0], []).append(position)
        if group['hierarchical']:
            buckets = self._sort_hierarchy(buckets, level)
        else:
            identities = self._sort_identities(buckets, level)
            if group['limit'] and len(identities) > group['limit']:
                hidden = identities[group['limit']:]
                identities = identities[:group['limit']]
                if group['others']:
                    # In the order of the search, to be sorted again by the next groups
                    buckets[OTHERS] = sorted(position for identity in hidden for position in buckets[identity])
                    for position in buckets[OTHERS]:
                        keys[position] = OTHERS, None, None
                    self._names[level, OTHERS] = self.source.env._("Others")
                    identities.append(OTHERS)
            buckets = {identity: buckets[identity] for identity in identities}
        return [position for bucket in buckets.values() for position in self._sort(bucket, level + 1)]

    def _sort_identities(self, buckets, level, names=None):
        """ Return the keys of ``buckets`` in the order of the group. Without a value, always at the end.

        :param dict names: text to sort by, instead of the keys of the records
        """
        group, keys = self.groups[level], self._keys[level]
        is_reversed = group['direction'] == 'desc'
        filled = [identity for identity in buckets if identity is not None]
        empty = [identity for identity in buckets if identity is None]

        def get_name(identity):
            return names[identity] if names else keys[buckets[identity][0]][1]
        if not group['sort']:
            return sorted(filled, key=get_name, reverse=is_reversed) + empty
        # The ones with the same amount, by name
        identities = sorted(filled, key=get_name) + empty
        path, operation = group['sort']['field'], group['sort']['operation']
        column = self._columns[path]
        amounts = {}
        currencies = set()
        for identity in identities:
            values = self.calculate(path, operation, [self._rows[position][column] for position in buckets[identity]])
            if self.source.get_type(path) == 'monetary' and operation != 'count':
                # Zero is the same in all of them
                values = [value for value in values if value[0]] or values[:1]
                currencies.update(currency for amount, currency in values if amount)
                if len(currencies) > 1:
                    raise UserError(self.source.env._(
                        "The groups cannot be sorted by amounts in several currencies. Group by currency first, or filter one of them.",
                    ))
                values = [amount for amount, _currency in values]
            amounts[identity] = values[0] if values else None
        return [
            *sorted((item for item in identities if amounts[item] is not None), key=amounts.get, reverse=is_reversed),
            *(item for item in identities if amounts[item] is None),
        ]

    def _sort_hierarchy(self, buckets, level):
        """ Return the buckets with each value followed by the ones that depend on it. """
        ids = [identity for identity in buckets if identity is not None]
        parents = self.source.get_hierarchy(self.groups[level]['field'], ids)
        _break_cycles(parents)
        branches = self._branches.setdefault(level, {})
        children = {}
        for identity in parents:
            branch = []
            current = identity
            while current:
                branch.insert(0, current)
                current = parents[current][0]
            branches[identity] = branch
            children.setdefault(branch[-2] if len(branch) > 1 else None, []).append(identity)
            self._names[level, identity] = parents[identity][1]
        # The amounts of a value include the ones of its descendants
        totals = {identity: list(buckets.get(identity, ())) for identity in parents}
        for identity in ids:
            for ancestor in branches[identity][:-1]:
                totals[ancestor] += buckets[identity]
        names = {identity: (_text_key(name), identity) for identity, (_parent, name) in parents.items()}
        result = {}
        pending = [None]
        while pending:
            identity = pending.pop()
            if identity in buckets and identity is not None:
                result[identity] = buckets[identity]
            nested = {child: totals[child] for child in children.get(identity, ())}
            pending += reversed(self._sort_identities(nested, level, names))
        if None in buckets:
            result[None] = buckets[None]
        return result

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

    def make_name(self, group, value):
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

    def _summarize(self, specs, rows):
        for path, operation in specs:
            column = [row[self._columns[path]] for row in rows]
            for group in self.all_groups:
                group.summaries[path, operation] = self.calculate(path, operation, column[group.start:group.end])

    def _accumulate(self, total, rows):
        """ Return the values of a running total at each record: one per currency, as in :meth:`calculate`. """
        path, operation = total['field'], total['operation']
        field_type = self.source.get_type(path)
        column = self._columns[path]
        condition = self._columns[get_running_paths(total)[-1]] if total['condition'] else None
        level = next((level for level, group in enumerate(self.groups) if group['id'] == total['reset']), None)
        result, current = [], None
        states = {}  # {currency: [accumulated, how many]}
        values = self._make_running_values(operation, field_type, states)
        for index, row in enumerate(rows):
            if level is not None:
                # The innermost one, if they are hierarchical
                group = next(group for group in reversed(self.groups_by_record[index]) if group.level == level)
                if group is not current:
                    current, states = group, {}
                    values = self._make_running_values(operation, field_type, states)
            value = row[column]
            if (condition is None or row[condition]) and not (
                value is None or (value is False and field_type != 'boolean')
                or (operation == 'count' and _is_empty(value, field_type))
            ):
                amount, currency = value if field_type == 'monetary' and operation != 'count' else (value, None)
                if state := states.get(currency):
                    state[0] = _add(operation, state[0], amount)
                    state[1] += 1
                else:
                    states[currency] = [1 if operation == 'count' else amount, 1]
                values = self._make_running_values(operation, field_type, states)
            result.append(values)
        return result

    def _make_running_values(self, operation, field_type, states):
        if field_type != 'monetary' or operation == 'count':
            if not states:
                return [0] if operation in ('count', 'sum') else []
            accumulated, count = states[None]
            return [accumulated / count if operation == 'average' else accumulated]
        # A zero without currency adds nothing
        return [
            (accumulated / count if operation == 'average' else accumulated, currency)
            for currency, (accumulated, count) in sorted(states.items()) if currency or accumulated or len(states) == 1
        ]

    def calculate(self, path, operation, values):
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


def read_values(source, ids, paths, group_paths):
    """ Return the values of each record. The long texts are cut, as all of them are kept in memory.

    :param group_paths: the ones that tell the groups apart
    """
    texts = [
        (position, MAX_KEY_LENGTH if path in group_paths else 1)
        for position, path in enumerate(paths) if source.get_type(path) in ('char', 'text')
    ]
    rows = []
    for row in source.iter_values(ids, paths):
        if texts:
            row = list(row)  # noqa: PLW2901
            for position, length in texts:
                # To count them, it is enough to know that there is one
                row[position] = (row[position] or '')[:length]
        rows.append(row)
    return rows


def _is_empty(value, field_type):
    """ Return whether there is no value. Zero and the boolean ``False`` are values. """
    if value is None:
        return True
    return not value and field_type not in NUMERIC_TYPES | {'boolean'}


def get_running_paths(total):
    """ Return the fields that a running total needs: its own one and its condition. """
    return [total['field'], *([f"@#{total['name']}"] if total['condition'] else [])]


def _add(operation, accumulated, value):
    match operation:
        case 'count':
            return accumulated + 1
        case 'minimum':
            return min(accumulated, value)
        case 'maximum':
            return max(accumulated, value)
    return accumulated + value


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


def _break_cycles(parents):
    """ Leave without parent the first value of each cycle. Otherwise no root would lead to its records.

    :param dict parents: ``{id: (id of the parent or None, name)}``, modified in place
    """
    for identity in sorted(parents):
        seen = {identity}
        current = parents[identity][0]
        while current and current not in seen:
            seen.add(current)
            current = parents[current][0]
        if current == identity:
            parents[identity] = None, parents[identity][1]
