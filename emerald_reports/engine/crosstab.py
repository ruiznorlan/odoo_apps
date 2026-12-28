# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Cross-tabs: a table of summaries whose rows are printed as the sections of a report.

Each row is a list of cells, elements of type ``cell`` with their content already
calculated, so the pages and the exported files treat them as any other element.
"""

from dataclasses import dataclass, field
from itertools import zip_longest

from odoo.exceptions import UserError

from .definition import pivot_groups, pivot_specs
from .fonts import LINE_HEIGHT, font_name, text_width
from .pivot import Pivot
from .text_layout import TEXT_PADDING, layout_text

MAX_CELLS = 50000
MAX_HEADER_LINES = 3
MIN_WIDTH = 30  # points, of an automatic column
MAX_WIDTH = 160
LABEL_PART = 0.4  # of the table, the most that the names of the rows take
SPACE = 8  # between two parts of a table that is wider than the page
ROW_PADDING = 3


@dataclass(slots=True)
class TableRow:
    elements: list
    height: float
    background: str | None = None


@dataclass(slots=True)
class TablePart:
    """ The columns that fit in the width of the page, with all of the rows. """
    headers: list = field(default_factory=list)
    rows: list = field(default_factory=list)


@dataclass(slots=True)
class _Line:
    """ A row of the table, before knowing its columns. """
    labels: list  # one per field of the rows
    group: object
    cells: dict
    is_total: bool = False


class TooManyCellsError(UserError):
    """ The table is too large. """


def make_crosstab(source, element, values, width):
    """ Return the :class:`TablePart` list of a cross-tab.

    :param tuple values: fields and values of the records to summarize
    :param float width: the one of the page, where the table can continue to its right end
    """
    return _Builder(source, element, values, width).build()


class _Builder:
    def __init__(self, source, element, values, width):
        self.source = source
        self.env = source.env
        self.element = element
        self.style = {**element['style'], 'background': None, 'border_width': 0}
        self.header_style = {**self.style, 'bold': True}
        rows, column = pivot_groups(element)
        self.pivot = Pivot(source, rows, column, pivot_specs(element), values, element.get('max_columns'))
        self.has_columns = bool(column)
        self.width = max(min(element['width'], width - element['x']), MIN_WIDTH)
        self.size = element['style']['font_size']
        self.number = 0

    def build(self):
        lines = self._make_lines()
        if not self.pivot.rows.ids:
            return []
        values = self.element['values']
        # Each column of the table: (number of the column, the last one is the total, position of the value)
        numbers = list(range(len(self.pivot.columns)))
        if (self.has_columns and self.element['row_totals']) or not self.has_columns:
            numbers.append(None)
        if len(lines) * len(numbers) * len(values) > MAX_CELLS:
            raise TooManyCellsError(self.env._(
                "The cross-tab has too many cells: %(rows)s rows and %(columns)s columns. Filter the records or group the dates by month.",
                rows=len(lines), columns=len(numbers) * len(values),
            ))
        texts = [[
            [self._get_content(line, number, position) for position in range(len(values))] for number in numbers
        ] for line in lines]
        label_widths = self._get_label_widths(lines)
        available = self.width - sum(label_widths)
        widths = self._get_widths(texts, numbers, available)
        parts, start = [], 0
        while start < len(numbers):
            end, used = start + 1, sum(widths[start])
            while end < len(numbers) and used + sum(widths[end]) <= available + 0.01:
                used += sum(widths[end])
                end += 1
            parts.append(self._make_part(lines, texts, numbers, label_widths, widths, start, end, is_first=not parts))
            start = end
        return parts

    def _make_lines(self):
        rows = self.element['rows']
        lines, outer = [], None
        with_totals = self.element['column_totals']

        def add(labels, group, is_total=False):
            lines.append(_Line(labels, group, self.pivot.get_cells(group) if self.has_columns else {}, is_total))
        previous = None
        for group in self.pivot.rows.all_groups[1:]:
            if len(rows) == 1:
                add([group.name], group)
            elif group.level == 0:
                if outer and with_totals:
                    add([self.env._("Total %s", outer.name), ''], outer, is_total=True)
                outer = group
            else:
                add([outer.name if outer is not previous else '', group.name], group)
                previous = outer
        if outer and with_totals:
            add([self.env._("Total %s", outer.name), ''], outer, is_total=True)
        if with_totals:
            add([self.env._("Total"), *([''] * (len(rows) - 1))], self.pivot.root, is_total=True)
        return lines

    def _get_content(self, line, number, position):
        value = self.element['values'][position]
        spec = path, operation = value['field'], value['operation']
        summary = line.group.summaries[spec] if number is None else line.cells.get((number, spec), [])
        field_type = self.source.get_type(path)
        if operation == 'count':
            field_type = 'integer'
        elif operation == 'average' and field_type == 'integer':
            field_type = 'float'
        return {
            'texts': [self.source.format_summary(path, operation, item, value['format']) for item in summary],
            'values': summary, 'type': field_type, 'is_number': True,
        }

    # Widths

    def _measure(self, text, style):
        return text_width(text, font_name(style['bold'], style['italic']), self.size)

    def _get_label_widths(self, lines):
        count = len(self.element['rows'])
        if self.element['label_width']:
            width = min(self.element['label_width'], self.width * (LABEL_PART * 2) / count)
            return [width] * count
        limit = self.width * LABEL_PART / count
        return [min(max(
            self._measure(self.element['rows'][level]['label'], self.header_style),
            # The names of the totals can take the next column
            max((self._measure(line.labels[level], self.style) for line in lines if not line.is_total or count == 1), default=0),
            MIN_WIDTH,
        ) + 2 * TEXT_PADDING + 4, limit) for level in range(count)]

    def _get_widths(self, texts, numbers, available):
        """ Return the width of each value of each column. """
        count = len(self.element['values'])
        limit = available / count
        if self.element['column_width']:
            return [[min(self.element['column_width'], limit)] * count for _number in numbers]
        result = []
        for index, number in enumerate(numbers):
            widths = []
            for position, value in enumerate(self.element['values']):
                style = self.header_style if number is None or self.element['column_totals'] else self.style
                widest = max((
                    self._measure(text, style) for line in texts for text in line[index][position]['texts']
                ), default=0)
                if count > 1 or number is None:
                    words = (self._get_value_label(value) if count > 1 or not self.has_columns else self.env._("Total")).split()
                    widest = max(widest, *(self._measure(word, self.header_style) for word in words), 0)
                widths.append(max(widest, MIN_WIDTH - 2 * TEXT_PADDING))
            if number is not None:
                # The longest word of the name, that can take several lines
                name = max((self._measure(word, self.header_style) for word in self.pivot.columns[number].name.split()), default=0)
                extra = min(name, MAX_WIDTH) - sum(widths) - 2 * TEXT_PADDING * (count - 1)
                widths = [width + max(extra, 0) / count for width in widths]
            result.append([min(width + 2 * TEXT_PADDING + 4, MAX_WIDTH, limit) for width in widths])
        return result

    def _get_value_label(self, value):
        return value['label'] or value['field']

    # Rows

    def _make_cell(self, x, width, content, style, height=0):
        self.number += 1
        if isinstance(content, str):
            content = {'texts': [content] if content else []}
        padded = not style['background']
        return {
            'id': f'cell_{self.number}', 'type': 'cell', 'y': 0, 'height': height,
            # The background fills the cell, and its text has its own margin
            'x': round(self.element['x'] + x + (TEXT_PADDING if padded else 0), 2),
            'width': round(max(width - (2 * TEXT_PADDING if padded else 0), 1), 2),
            'style': style, 'content': content,
        }

    def _finish_row(self, cells, total_width, background=None):
        """ Give all of the cells the height of the tallest one. """
        lines = 1
        for cell in cells:
            content = cell['content']
            count = len(content['texts'])
            if not content.get('is_number') and count:
                box = {**cell, 'height': self.size * LINE_HEIGHT * MAX_HEADER_LINES}
                count = len(layout_text(content['texts'][0], box))
            lines = max(lines, count)
        height = round(lines * self.size * LINE_HEIGHT + ROW_PADDING, 2)
        for cell in cells:
            cell['height'] = height
        if border := self.element['style']['border_width']:
            self.number += 1
            cells.append({
                'id': f'cell_{self.number}', 'type': 'line', 'x': self.element['x'], 'y': round(height - border, 2),
                'width': round(total_width, 2), 'height': border,
                'style': {**self.style, 'color': self.element['style']['border_color']},
            })
        return TableRow(cells, height, background)

    def _make_part(self, lines, texts, numbers, label_widths, widths, start, end, is_first):
        part = TablePart()
        labels_width = sum(label_widths)
        total = labels_width + sum(sum(items) for items in widths[start:end])
        if not is_first:
            part.headers.append(TableRow([], SPACE))
        self._add_headers(part, numbers, label_widths, widths, start, end, total)
        for line, contents in zip(lines, texts, strict=True):
            style = {**self.style, 'bold': self.style['bold'] or line.is_total}
            cells, x = [], 0
            for level, (label, width) in enumerate(zip(line.labels, label_widths, strict=True)):
                if line.is_total and level == 0:
                    cells.append(self._make_cell(x, labels_width, label, {**style, 'align': 'left'}))
                elif not line.is_total and label:
                    cells.append(self._make_cell(x, width, label, {**style, 'align': 'left'}))
                x += width
            for index in range(start, end):
                bold = {**style, 'bold': style['bold'] or (numbers[index] is None and self.has_columns), 'align': 'right'}
                for position, width in enumerate(widths[index]):
                    cell = self._make_cell(x, width, contents[index][position], bold)
                    cell['format'] = self.element['values'][position]['format']
                    cells.append(cell)
                    x += width
            part.rows.append(self._finish_row(cells, total))
        return part

    def _add_headers(self, part, numbers, label_widths, widths, start, end, total):
        style = {**self.header_style, 'background': self.element['header_background']}
        count = len(self.element['values'])
        has_two = self.has_columns and count > 1
        titles = [row['label'] for row in self.element['rows']]
        if self.has_columns:
            cells, x = [], 0
            for label, width in zip_longest([] if has_two else titles, label_widths, fillvalue=''):
                cells.append(self._make_cell(x, width, label, {**style, 'align': 'left'}))
                x += width
            for index in range(start, end):
                name = self.env._("Total") if numbers[index] is None else self.pivot.columns[numbers[index]].name
                width = sum(widths[index])
                cells.append(self._make_cell(x, width, name, {**style, 'align': 'center' if count > 1 else 'right'}))
                x += width
            part.headers.append(self._finish_row(cells, total))
        if has_two or not self.has_columns:
            cells, x = [], 0
            for label, width in zip(titles, label_widths, strict=True):
                cells.append(self._make_cell(x, width, label, {**style, 'align': 'left'}))
                x += width
            for index in range(start, end):
                for value, width in zip(self.element['values'], widths[index], strict=True):
                    cells.append(self._make_cell(x, width, self._get_value_label(value), {**style, 'align': 'right'}))
                    x += width
            part.headers.append(self._finish_row(cells, total))


def chart_as_crosstab(element, label, value_label, max_columns):
    """ Return the cross-tab with the data of a chart, for the files that cannot have the drawing. """
    options = {'label': ''}
    return {
        **element, 'type': 'crosstab', 'max_columns': max_columns,
        'rows': [{**element['category'], 'label': label}],
        'column': {**element['series'], **options} if element['series'] else None,
        'values': [{**element['value'], 'label': value_label, 'format': element['format']}],
        'row_totals': False, 'column_totals': False, 'label_width': None, 'column_width': None, 'header_background': None,
    }
