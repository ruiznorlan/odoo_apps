# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""The content of a report without its pages, for the formats that are not printed.

There are two forms: the sections as rows of a grid, that keeps the look of the report,
and a table with a row per record.
"""

import re
from dataclasses import dataclass, field

from odoo.exceptions import UserError

from .datasource import resolve_path
from .references import is_field, parse_references

TOLERANCE = 8  # points between two elements of the same column
CONTROL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


@dataclass(slots=True)
class Cell:
    column: int  # where it is written
    first: int  # columns that it takes
    last: int
    element: dict
    content: object  # Content


@dataclass(slots=True)
class Row:
    section: object  # PrintedSection
    height: float
    cells: list = field(default_factory=list)
    lines: list = field(default_factory=list)  # (first column, last column, color, is above) of the horizontal ones


class Grid:
    """ Columns made from the horizontal position of the elements of a report. """

    def __init__(self, run):
        elements = [
            element for section in run.definition['sections']
            # A formula can show what is hidden
            if section['type'] != 'page_footer' and (not section['hidden'] or 'hidden' in section.get('conditions', {}))
            for element in section['elements'] if element['type'] in ('text', 'field', 'summary', 'special', 'barcode')
        ]
        elements += run.get_table_cells()
        self.starts = []
        for x in sorted(element['x'] for element in elements):
            if not self.starts or x - self.starts[-1] > TOLERANCE:
                self.starts.append(x)
        self.starts = self.starts or [0]
        right = max((element['x'] + element['width'] for element in elements), default=run.content_width)
        ends = [*self.starts[1:], max(min(right, run.content_width), self.starts[-1] + TOLERANCE)]
        self.widths = [end - start for start, end in zip(self.starts, ends, strict=True)]

    def get_columns(self, element):
        """ Return the first and the last column that an element takes. """
        right = element['x'] + element['width'] - TOLERANCE
        first = max((index for index, start in enumerate(self.starts) if start <= element['x'] + 0.01), default=0)
        return first, max((index for index, start in enumerate(self.starts) if start < right and index >= first), default=first)

    def make_rows(self, section):
        """ Return the rows of a :class:`PrintedSection`. """
        rows, bottom, lines = [], 0, []
        tops = []
        for element, content in sorted(section.contents, key=lambda item: (item[0]['y'], item[0]['x'])):
            if content is None:
                if element['type'] == 'line' and element['width'] > element['height']:
                    lines.append(element)
                continue
            if not rows or element['y'] + element['height'] / 2 > bottom:
                rows.append(Row(section, 0))
                tops.append(element['y'])
                bottom = element['y'] + element['height']
            first, last = self.get_columns(element)
            column = last if element['style']['align'] == 'right' else first
            rows[-1].cells.append(Cell(column, first, last, element, content))
        for line in lines:
            above = [index for index, top in enumerate(tops) if top <= line['y']]
            if rows:
                rows[above[-1] if above else 0].lines.append((*self.get_columns(line), line['style']['color'], not above))
        limits = [0, *tops[1:], section.height]
        for row, start, end in zip(rows, limits, limits[1:], strict=False):
            row.height = max(end - start, 0)
        return rows or [Row(section, section.height)]


@dataclass(slots=True)
class Column:
    label: str
    type: str
    read: object  # function that returns the Content of ``(index, record)``
    element: dict | None = None


class Table:
    """ A row per record, with its groups and the elements of the detail that change.

    :param dict labels: ``{path: label}`` of the fields that are not of a model
    """

    def __init__(self, run, labels=None):
        self.run = run
        self.labels = labels or {}
        self.columns = [
            *(self._make_group_column(level, group) for level, group in enumerate(run.groups)),
            *(self._make_column(element) for element in self._get_elements()),
        ]
        if len(self.columns) == len(run.groups):
            raise UserError(run.env._("The detail section has no fields to export. Use a format with the design of the report."))

    def __iter__(self):
        for index, record in self.run.iter_records():
            yield [column.read(index, record) for column in self.columns]

    def _get_elements(self):
        elements = [
            element for element in self.run.sections['detail', None]['elements']
            if element['type'] == 'field' or (element['type'] in ('text', 'barcode') and parse_references(element['text']))
        ]
        return sorted(elements, key=lambda element: (element['x'], element['y']))

    def _make_column(self, element):
        run = self.run

        def read(index, record):
            return run.get_content(element, record, index, run.grouping.root)
        field_type = 'char'
        if element['type'] == 'field':
            path = element['field']
            field_type = run.get_running_type(path) if path.startswith('#') else run.source.get_type(path)
        return Column(self._get_title(element) or self._get_label(element), field_type, read, element)

    def _make_group_column(self, level, group):
        def read(index, _record):
            # The innermost one, if they are hierarchical
            name = next(item.name for item in reversed(self.run.grouping.groups_by_record[index]) if item.level == level)
            return self.run.make_text(name)
        return Column(self._get_field_label(group['field']), 'char', read)

    def _get_title(self, element):
        """ Return the text that the designer has written above a column. """
        for section in reversed(self.run.definition['sections']):
            if section['type'] not in ('page_header', 'group_header') or section['hidden']:
                continue
            for title in sorted(section['elements'], key=lambda item: -item['y']):
                if title['type'] == 'text' and title['text'].strip() and not parse_references(title['text']) and (
                    abs(title['x'] - element['x']) < TOLERANCE
                    or abs(title['x'] + title['width'] - element['x'] - element['width']) < TOLERANCE
                ):
                    return title['text'].strip().replace('{{', '{').replace('}}', '}')
        return ''

    def _get_label(self, element):
        if element['type'] == 'field':
            return self._get_field_label(element['field'])
        return ', '.join(self._get_field_label(name) for is_special, name in parse_references(element['text']) if not is_special)

    def _get_field_label(self, path):
        if path.startswith('?'):
            return self.run.parameters.parameters[path[1:].partition('.')[0]]['label']
        if not is_field(path):
            return path[1:].replace('_', ' ').capitalize()
        if path in self.labels:
            return self.labels[path]
        if self.run.model_name in self.run.env:
            field = resolve_path(self.run.env[self.run.model_name], path)[-1]
            return field._description_string(self.run.env)
        return path


def clean_text(text):
    """ Return a text without the characters that XML does not allow. """
    return CONTROL_RE.sub('', text)
