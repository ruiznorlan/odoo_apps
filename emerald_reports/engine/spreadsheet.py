# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Excel and CSV files. The numbers and dates are written as such, not as text.

A text is never written as a formula, even if it looks like one.
"""

import csv
import io
import re
from datetime import datetime

from odoo import fields
from odoo.exceptions import UserError
from odoo.tools.misc import get_lang

from .formats import DEFAULT_FORMAT, NEGATIVE_COLOR
from .rows import Grid, Table

MAX_ROWS = 1048576
MAX_CELL_LENGTH = 32767
MAX_OUTLINE_LEVEL = 7
MAX_WIDTH = 60  # characters of a column of data
POINTS_PER_CHARACTER = 5.3
PAPER_SIZES = {'letter': 1, 'legal': 5, 'a4': 9, 'a5': 11}
ALIGNMENTS = {'left': 'left', 'center': 'center', 'right': 'right'}
DATE_CODES = {
    '%d': 'dd', '%-d': 'd', '%m': 'mm', '%-m': 'm', '%Y': 'yyyy', '%y': 'yy', '%b': 'mmm', '%B': 'mmmm', '%a': 'ddd', '%A': 'dddd',
}
DATE_FORMATS = {
    'medium': 'd mmm yyyy', 'long': 'd mmmm yyyy', 'full': 'dddd d mmmm yyyy',
    'month_year': 'mmmm yyyy', 'year': 'yyyy', 'iso': 'yyyy-mm-dd',
}
FORMULA_STARTS = ('=', '+', '-', '@', '\t', '\r')


class ValueWriter:
    """ Turns the values of a report into the ones of a spreadsheet, with their number format. """

    def __init__(self, env):
        self.env = env
        self.lang = get_lang(env)
        self.date_format = re.sub(r'%-?\w', lambda match: DATE_CODES.get(match[0], ''), self.lang.date_format)
        self.decimals_re = re.compile(rf'\d{re.escape(self.lang.decimal_point)}(\d+)')
        self._currencies = {}

    def get_currency(self, currency_id):
        if currency_id not in self._currencies:
            self._currencies[currency_id] = self.env['res.currency'].browse(currency_id or ()).exists()
        return self._currencies[currency_id]

    def convert(self, value, value_type, text, options=None):
        """ Return ``(value, number format)``. The format is empty if the value is a text.

        :param str text: how the value is printed
        """
        options = {**DEFAULT_FORMAT, **(options or {})}
        currency = None
        if value_type == 'monetary' and value is not None:
            value, currency_id = value
            currency = self.get_currency(currency_id)
        if value is None or value is False:
            return text, ''
        match value_type:
            case 'integer' | 'float' | 'monetary' | 'percentage':
                if value_type == 'percentage':
                    value /= 100
                return value, self._make_number_format(text, options, currency, value_type == 'percentage')
            case 'date' | 'datetime':
                date_format = DATE_FORMATS.get(options['date'], self.date_format)
                if value_type == 'datetime' and isinstance(value, datetime):
                    value = fields.Datetime.context_timestamp(self.env.user, value).replace(tzinfo=None)
                    if options['time']:
                        date_format += ' hh:mm'
                if value.year < 1900:
                    return text, ''  # Excel does not have them
                return value, date_format
        return text, ''

    def _make_number_format(self, text, options, currency, is_percentage):
        """ As the number is printed. """
        decimals = self.decimals_re.search(text)
        number = ('#,##0' if options['thousands'] else '0') + (f'.{"0" * len(decimals[1])}' if decimals else '')
        if is_percentage:
            number += '%' if options['symbol'] else ''
        elif options['symbol'] and currency and currency.symbol:
            symbol = '"{}"'.format(currency.symbol.replace('"', ''))
            number = f'{number} {symbol}' if currency.position == 'after' else f'{symbol} {number}'
        negative = f'({number})' if options['negative'] == 'parentheses' else f'-{number}'
        if options['zero_blank']:
            return f'{number};{negative};'
        return number if negative == f'-{number}' else f'{number};{negative}'


def render_xlsx(run):
    """ Return an Excel file with the sections of the report, their totals and their look. """
    return _write_workbook(run, _write_sections)


def render_xlsx_data(run, labels=None):
    """ Return an Excel file with a row per record. """
    return _write_workbook(run, lambda *args: _write_table(*args, Table(run, labels)))


def _write_workbook(run, write):
    import xlsxwriter  # noqa: PLC0415 it is slow to load
    output = io.BytesIO()
    # Each row is written to a temporary file once finished
    workbook = xlsxwriter.Workbook(output, {'constant_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})
    workbook.set_properties({'title': run.name, 'author': run.env.company.name, 'comments': "Emerald Reports"})
    name = re.sub(r"[\[\]:*?/\\\x00-\x1f]", ' ', run.name).strip()[:31].strip("' ")
    # A name that Excel keeps for itself
    sheet = workbook.add_worksheet(name if name and name.lower() != 'history' else None)
    if get_lang(run.env).direction == 'rtl':
        sheet.right_to_left()
    write(run, _Styles(workbook), sheet)
    workbook.close()
    return output.getvalue()


class _Styles:
    """ The formats of a workbook, each one created once. """

    def __init__(self, workbook):
        self.workbook = workbook
        self._formats = {}

    def get(self, **values):
        key = tuple(sorted(values.items()))
        if key not in self._formats:
            self._formats[key] = self.workbook.add_format({'font_name': 'Arial', 'valign': 'top', **values})
        return self._formats[key]


def _check_rows(env, row):
    if row >= MAX_ROWS:
        raise UserError(env._("This report has more rows than an Excel file can have. Filter it."))


def _write(sheet, row, column, value, number_format, style):
    if not number_format:
        sheet.write_string(row, column, str(value)[:MAX_CELL_LENGTH], style)
    elif hasattr(value, 'year'):
        sheet.write_datetime(row, column, value, style)
    else:
        sheet.write_number(row, column, value, style)


def _write_sections(run, styles, sheet):
    page = run.definition['page']
    writer = ValueWriter(run.env)
    grid = Grid(run)
    for column, width in enumerate(grid.widths):
        sheet.set_column(column, column, max(width / POINTS_PER_CHARACTER, 1))
    if page['orientation'] == 'landscape':
        sheet.set_landscape()
    sheet.set_paper(PAPER_SIZES[page['format']])
    sheet.set_margins(*(page[f'margin_{side}'] / 72 for side in ('left', 'right', 'top', 'bottom')))
    sheet.fit_to_pages(1, 0)
    sheet.outline_settings(True, False, False, False)
    number = 0
    header_start = None
    for section in run.iter_sections():
        for row in grid.make_rows(section):
            _check_rows(run.env, number)
            # The amounts in several currencies take several rows
            count = max((len(cell.content.values) for cell in row.cells), default=1) or 1
            for line in range(count):
                options = {'level': min(section.level, MAX_OUTLINE_LEVEL)} if section.level else {}
                if section.type == 'page_header':
                    header_start = number if header_start is None else header_start
                    sheet.repeat_rows(header_start, number)
                size = max((cell.element['style']['font_size'] for cell in row.cells), default=0)
                height = max(row.height, size * 1.3) if count == 1 else size * 1.3
                if any(cell.element.get('can_grow') or '\n' in cell.content.texts[0] for cell in row.cells if cell.content.texts):
                    height = None  # the one of its content
                sheet.set_row(number, height, None, options)
                _write_line(sheet, styles, writer, grid, row, number, line, count)
                number += 1


def _write_line(sheet, styles, writer, grid, row, number, line, count):
    background = {'bg_color': row.section.background} if row.section.background else {}
    borders = {}
    for first, last, color, is_above in row.lines:
        if line == (0 if is_above else count - 1):
            side = 'top' if is_above else 'bottom'
            for column in range(first, last + 1):
                borders.setdefault(column, {}).update({side: 1, f'{side}_color': color})
    cells = {}
    for cell in row.cells:
        column = cell.column
        while column in cells:
            column += 1
        cells[column] = cell
    for column in sorted({*cells, *borders, *(range(len(grid.starts)) if background else ())}):
        look = {**background, **borders.get(column, {})}
        cell = cells.get(column)
        texts = cell.content.texts if cell else ()
        if line >= len(texts) or not texts[line]:
            if look:
                sheet.write_blank(number, column, None, styles.get(**look))
            continue
        style, content = cell.element['style'], cell.content
        value, number_format = texts[line], ''
        if line < len(content.values):
            value, number_format = writer.convert(content.values[line], content.type, texts[line], cell.element.get('format'))
        look.update({
            'font_size': style['font_size'], 'font_color': style['color'], 'align': ALIGNMENTS[style['align']],
        })
        for name in ('bold', 'italic', 'underline'):
            if style[name]:
                look[name] = True
        if style['background']:
            look['bg_color'] = style['background']
        if style['border_width']:
            look.update(border=1 if style['border_width'] < 1.5 else 2, border_color=style['border_color'])
        if number_format:
            look['num_format'] = number_format
            if (cell.element.get('format') or {}).get('negative_red') and not hasattr(value, 'year') and value < 0:
                look['font_color'] = NEGATIVE_COLOR
        elif cell.element.get('can_grow') or '\n' in texts[line]:
            look['text_wrap'] = True
        _write(sheet, number, column, value, number_format, styles.get(**look))


def _iter_table(table, writer):
    """ Yield the rows of a table as lists of ``(value, number format)``. An amount takes two columns. """
    for contents in table:
        values = []
        for column, content in zip(table.columns, contents, strict=True):
            options = (column.element or {}).get('format')
            if len(content.values) == 1:
                [value] = content.values
                values.append(writer.convert(value, content.type, content.texts[0], options))
            else:
                values.append((' + '.join(text for text in content.texts if text), ''))
            if column.type == 'monetary':
                currency_id = content.values[0][1] if len(content.values) == 1 and content.values[0] else None
                values.append((writer.get_currency(currency_id).name or '', ''))
        yield values


def _get_headers(env, table):
    headers = []
    for column in table.columns:
        headers.append(column.label)
        if column.type == 'monetary':
            headers.append(env._("%s (currency)", column.label))
    return headers


def _write_table(run, styles, sheet, table):
    writer = ValueWriter(run.env)
    headers = _get_headers(run.env, table)
    header_style = styles.get(bold=True, bottom=1)
    # Before the rows: once written they are not in memory
    for column, header in enumerate(headers):
        sheet.set_column(column, column, min(max(len(header) + 3, 14), MAX_WIDTH))
        sheet.write_string(0, column, header, header_style)
    sheet.freeze_panes(1, 0)
    sheet.autofilter(0, 0, run.record_count, len(headers) - 1)
    for number, values in enumerate(_iter_table(table, writer), start=1):
        _check_rows(run.env, number)
        for column, (value, number_format) in enumerate(values):
            if number_format or value:
                _write(sheet, number, column, value, number_format, styles.get(**({'num_format': number_format} if number_format else {})))


def render_csv(run, labels=None):
    """ Return a CSV file with a row per record: numbers with a decimal point and ISO dates. """
    table = Table(run, labels)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([_protect(header) for header in _get_headers(run.env, table)])
    for values in _iter_table(table, ValueWriter(run.env)):
        writer.writerow([value if number_format else _protect(value) for value, number_format in values])
    # With its mark, so that Excel reads the accents
    return output.getvalue().encode('utf-8-sig')


def _protect(text):
    """ Return a text that a spreadsheet does not run as a formula. """
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text
