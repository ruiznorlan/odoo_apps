# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Records summarized by rows and columns, for the charts and the cross-tabs.

The rows and the columns are groups as the ones of the report, so the names, the order,
the operations and the currencies are the same.
"""

from dataclasses import dataclass, field

from .grouping import OTHERS, Grouping


@dataclass(slots=True)
class PivotColumn:
    name: str
    positions: list  # of its records
    summaries: dict = field(default_factory=dict)
    key: object = None


class Pivot:
    """ The summaries of some records.

    :param list rows: groups, from the outer to the inner one
    :param dict column: group, if there are columns
    :param list specs: ``(field, operation)`` to summarize
    :param tuple values: fields and the values of each record, in the order of the report
    :param int max_columns: the ones with the lowest amounts are joined in “Others”
    """

    def __init__(self, source, rows, column, specs, values, max_columns=None):
        paths, records = values
        self.specs = specs
        self._records = records
        self._positions = {path: position for position, path in enumerate(paths)}
        self.rows = Grouping(source, rows, specs, list(range(len(records))), values=values)
        self.root = self.rows.root
        self.columns = []
        self._column_numbers = {}
        if column:
            ids = self.rows.ids
            grouping = Grouping(source, [column], specs, ids, values=(paths, [records[position] for position in ids]))
            self.columns = [
                PivotColumn(group.name, grouping.ids[group.start:group.end], group.summaries, group.key)
                for group in grouping.all_groups[1:]
            ]
            if max_columns and len(self.columns) > max_columns:
                self._join_columns(source, max_columns)
            for number, item in enumerate(self.columns):
                self._column_numbers.update(dict.fromkeys(item.positions, number))

    def _join_columns(self, source, max_columns):
        def get_amount(column):
            values = column.summaries[self.specs[0]]
            amount = values[0] if values else 0
            return abs(amount[0] if isinstance(amount, tuple) else amount)
        kept = {id(column) for column in sorted(self.columns, key=get_amount, reverse=True)[:max_columns - 1]}
        positions = [position for column in self.columns if id(column) not in kept for position in column.positions]
        others = PivotColumn(source.env._("Others"), positions, key=OTHERS)
        others.summaries = {spec: self._calculate(spec, positions) for spec in self.specs}
        self.columns = [*(column for column in self.columns if id(column) in kept), others]

    def _calculate(self, spec, positions):
        path, operation = spec
        column = self._positions[path]
        return self.rows.calculate(path, operation, [self._records[position][column] for position in positions])

    def get_cells(self, group):
        """ Return ``{(number of the column, spec): values}`` of the records of a row. """
        positions = {}
        for position in self.rows.ids[group.start:group.end]:
            positions.setdefault(self._column_numbers[position], []).append(position)
        return {
            (number, spec): self._calculate(spec, items) for number, items in positions.items() for spec in self.specs
        }

    def get_leaves(self):
        """ Return the innermost groups of the rows. """
        last = len(self.rows.groups) - 1
        return [group for group in self.rows.all_groups if group.level == last]

    @staticmethod
    def find_currencies(source, specs, values):
        """ Return how many currencies the amounts that are not zero have. """
        paths, records = values
        columns = [
            paths.index(path) for path, operation in specs if operation != 'count' and source.get_type(path) == 'monetary'
        ]
        return len({record[column][1] for column in columns for record in records if record[column] and record[column][0]})
