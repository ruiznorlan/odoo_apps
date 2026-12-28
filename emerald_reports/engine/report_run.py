# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Execution of a report: read, group, paginate and compose.

A composed page is a list of items with absolute positions, in points from the
top left corner of the paper:

* ``{'type': 'text', 'x', 'y', 'width', 'text', 'font_size', 'bold', 'italic', 'color'}``,
  where ``y`` is the baseline;
* ``{'type': 'rect', 'x', 'y', 'width', 'height', 'color'}``;
* ``{'type': 'path', 'path', 'color'}``, straight lines as in SVG, filled unless they have
  a ``stroke_width``;
* ``{'type': 'image', 'x', 'y', 'width', 'height', 'image'}``, the key of one of
  the images of the run.

The preview and the PDF draw this same list. In the preview, the texts can also have a
``link``: ``{'record': id}`` or ``{'group': its position in the list of groups}``.
"""

import copy
import re
import unicodedata
from dataclasses import dataclass, field
from functools import partial
from itertools import accumulate, pairwise, zip_longest

from odoo import fields
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools.misc import format_time

from .barcode import LABELS, BarcodeError, draw_barcode, get_text_baseline
from .chart import MAX_SERIES, ChartError, draw_chart, draw_message, make_chart_data
from .crosstab import TooManyCellsError, chart_as_crosstab, make_crosstab
from .datasource import DataSource, resolve_path
from .definition import (
    COLOR_RE,
    GROUP_SECTIONS,
    PAGE_SPECIALS,
    detail_width,
    field_paths,
    image_paths,
    page_size,
    pivot_elements,
    pivot_groups,
    pivot_paths,
    pivot_specs,
    summary_specs,
)
from .fonts import font_name, text_width
from .formats import NEGATIVE_COLOR, format_day
from .formula_source import FormulaContext, FormulaSet, FormulaSource
from .grouping import Grouping, get_running_paths, read_values
from .images import make_image
from .pagination import EPSILON, Block, Paginator, section_kind
from .parameters import ParameterSet
from .pivot import Pivot
from .references import fill_text, is_field, parse_references
from .subreport import Subreport
from .text_layout import get_growth, get_padding, layout_text
from .vector import move_items

RECORDS_PER_BATCH = 1000
MAX_OBJECTS_PER_PAGE = 20000
MAX_TOTAL_CELLS = 200000  # of all the cross-tabs
MAX_SUBREPORT_BLOCKS = 200000
MAX_SUBREPORT_SECONDS = 120  # reading their records
INDENT = 12  # points, of the names of a hierarchical group
SHAPES = ('line', 'box', 'image', 'chart')
LINKED_SECTIONS = ('detail', 'table', *GROUP_SECTIONS, 'report_header', 'report_footer')
UNKNOWN = '000'  # page numbers during the pagination, to measure the texts that contain them
# That a condition can return, besides the ones as #0F5C66
COLORS = {
    'black': '#000000', 'white': '#FFFFFF', 'gray': '#808080', 'silver': '#C0C0C0', 'red': '#C00000',
    'orange': '#E67E00', 'yellow': '#FFF2A8', 'green': '#1E7B34', 'blue': '#1F5FBF', 'purple': '#6F42C1',
    'maroon': '#800000', 'navy': '#000080', 'teal': '#008080', 'pink': '#F8D7DA',
}


@dataclass(slots=True)
class PlacedElement:
    """ An element of a printed section. """
    element: dict
    shift: float  # how much it moves down because of the ones above
    height: float
    lines: list = field(default_factory=list)
    value: str = ''  # of a bar code


@dataclass(slots=True)
class Content:
    """ What an element prints: one text for each value, that is, for each currency. """
    texts: list
    values: list = ()  # as Source.read returns them; none if it is only text
    type: str = 'char'  # of the values: the one of a field, or “percentage”
    is_number: bool = False


@dataclass(slots=True)
class PrintedSection:
    """ A section without its place in the pages. """
    type: str
    height: float
    background: str | None
    level: int  # how many groups contain it
    contents: list  # (element with its final style, Content or None if it is a shape)


class ReportRun:
    """ One execution of a report, for the user and the companies of ``env``.

    :param list ids: records to print, all of them by default
    :param Source source: where to read the values, the records of the model by default
    :param ParameterSet parameters: values of this execution, the initial ones by default
    :param Domain domain: more conditions for the records
    :param list link_paths: more fields to read
    :param ReportRun parent: report that prints this one, which has no pages of its own then
    :param open_subreport: see :class:`Subreport`
    :param str user_name: who prints it, when it is not the user of ``env``
    :param image_owner: report as superuser, to print its own uploaded images whoever the user is
    """

    def __init__(self, env, name, model_name, definition, max_records, ids=None, source=None, image_owner=None, parameters=None,
                 domain=None, link_paths=(), parent=None, open_subreport=None, user_name=None):
        self.env = env
        self.image_owner = image_owner
        self.name = name
        self.model_name = model_name
        self.definition = definition
        self.sections = {
            (section['type'], section.get('group')): section for section in definition['sections']
        }
        self.groups = definition['groups']
        self.paths = field_paths(definition)
        self.parameters = parameters or ParameterSet(env, definition)
        self.image_paths = image_paths(definition)
        specs = summary_specs(definition)
        if not source and model_name not in env:
            raise UserError(env._("The data model of this report is not available."))
        self.formulas = FormulaSet(
            env, definition, source.get_type if source else lambda path: resolve_path(env[model_name], path)[-1].type,
        )
        specs = list(dict.fromkeys(specs + self.formulas.get_totals(self.paths)))
        running_totals = self.formulas.get_running_totals(self.paths)
        source = source or DataSource(env, model_name, self.formulas.get_fields(
            [*self.paths, *(group['field'] for group in self.groups), *(path for path, _operation in specs),
             *(path for total in running_totals for path in get_running_paths(total)), *pivot_paths(definition), *link_paths],
        ), self.image_paths)
        source.check_definition(definition)
        self.is_query = not isinstance(source, DataSource)
        self.source = FormulaSource(source, self.formulas, name, self.parameters)
        if user_name or parent:
            self.source.specials['user_name'] = user_name or parent.source.specials['user_name']
        # With its record, group and totals
        self._conditions = self.formulas.conditions

        rules = definition['data']['rules']
        conditions = [domain] if domain is not None else []
        if rules:
            conditions.append(self.parameters.make_domain(env[model_name], rules))
        self.max_records = max_records
        ids = self.source.search_ids(
            definition['data'], limit=max_records + 1, ids=ids, domain=Domain.AND(conditions) if conditions else None,
        )
        if len(ids) > max_records:
            raise UserError(env._(
                "This report has more than %s records, the limit set by the administrator.",
                self.source.format_integer(max_records),
            ))
        self.ids = ids
        self._specs = specs
        self._running_totals = running_totals
        page = definition['page']
        self.page_width, self.page_height = page_size(page)
        self.content_width = round(self.page_width - page['margin_left'] - page['margin_right'], 2)
        self.body_height = (
            self.page_height - page['margin_top'] - page['margin_bottom']
            - self._fixed_height('page_header') - self._fixed_height('page_footer')
        )
        self._text_layouts = {}
        self._fixed_images = {}
        self.has_links = False  # of the records
        self.is_interactive = False  # the subreports on demand can be opened
        self._subreports = {}
        self._open_subreport = open_subreport
        self._subreport_records = 0
        self._subreport_seconds = 0
        self.pages = []
        self.parent = parent
        if parent:
            # Without grouping: see restrict
            self.source.clock = parent.source.clock
            self.body_height = parent.body_height
            return
        self._start(ids)
        self.pages = self._paginate()
        self._set_page_count(len(self.pages))
        self._check_size()

    def _start(self, ids):
        """ Group the records to print. """
        self.grouping = Grouping(self.source, self.groups, self._specs, ids, self._running_totals)
        self.ids = self.grouping.ids
        self._pivot_values = None
        self._charts = {}
        self._chart_tables = {}
        self._cell_count = 0
        self._subreport_size = 0  # printed sections
        self._group_numbers = {id(group): number for number, group in enumerate(self.grouping.all_groups)}
        self.images = {}  # the ones of the last composed pages, by key
        self._specials = self._get_specials()

    def _set_page_count(self, count):
        self._specials['page_count'] = self.source.format_integer(count)
        for run in {id(block.run): block.run for page in self.pages for block in page.blocks if block.run}.values():
            run._specials['page_count'] = self._specials['page_count']

    def restrict(self, ids):
        """ Return the execution of a subreport for some of its records. """
        run = copy.copy(self)
        run._start(ids)
        return run

    def preload(self):
        """ Read at once the values of all the records, for the executions with some of them. """
        for start in range(0, len(self.ids), RECORDS_PER_BATCH):
            self.source.load(self.ids[start:start + RECORDS_PER_BATCH], [
                *self.paths, *(group['field'] for group in self.groups), *(path for path, _operation in self._specs),
                *(path for total in self._running_totals for path in get_running_paths(total)), *pivot_paths(self.definition),
            ])

    @property
    def page_count(self):
        return len(self.pages)

    @property
    def record_count(self):
        return len(self.ids)

    def get_outline(self, limit):
        """ Return the first groups of the report, each one with the page where it begins. """
        outline = []
        pages = {}
        for page in self.pages:
            for block in page.blocks:
                if not block.is_repeated and section_kind(block.section) not in ('report_header', 'report_footer') and self.record_count:
                    for group in self.grouping.groups_by_record[block.record]:
                        pages.setdefault(id(group), page.number)
        for group in self.grouping.all_groups[1:]:
            if len(outline) == limit:
                break
            if id(group) in pages:
                outline.append({'name': group.name, 'depth': group.position, 'page': pages[id(group)]})
        return outline

    def find_text(self, text, limit):
        """ Return the ``{'page', 'item'}`` of the printed lines that contain a text, whatever its case and accents. """
        text = _fold(text)
        matches = []
        for number, items in enumerate(self.iter_pages(), start=1):
            for position, item in enumerate(items):
                if item['type'] == 'text' and text in _fold(item['text']):
                    matches.append({'page': number, 'item': position})
                    if len(matches) == limit:
                        return matches
        return matches

    def get_group_ids(self, number):
        """ Return the name and the records of a group, by its number in the links of :meth:`compose_page`. """
        if not 0 <= number < len(self.grouping.all_groups):
            return '', []
        group = self.grouping.all_groups[number]
        return group.name or '', self.ids[group.start:group.end]

    def compose_page(self, number):
        """ Return the items of one page, reading only its records. """
        return self._compose([self.pages[number - 1]])[0]

    def iter_pages(self):
        """ Yield the items of every page, reading the records in batches. """
        batch, size = [], 0
        for page in self.pages:
            batch.append(page)
            size += len(page.blocks)
            if size >= RECORDS_PER_BATCH:
                yield from self._compose(batch)
                batch, size = [], 0
                # Do not keep the whole report in memory
                self.env.invalidate_all()
        if batch:
            yield from self._compose(batch)

    def iter_sections(self):
        """ Yield a :class:`PrintedSection` for each one of the report, in order and without pages.

        The page header is printed once, below the one of the report. The page footer is not.
        """
        items = self._get_export_items()
        page_header = self.sections['page_header', None]
        position = sum(section_kind(block.section) == 'report_header' for block, _run, _inner in items)
        if not page_header['hidden'] and page_header['height']:
            header = Block(page_header, page_header['height'], 0, self.grouping.root)
            items.insert(position, (header, self, header))
        for start in range(0, len(items), RECORDS_PER_BATCH):
            batch = items[start:start + RECORDS_PER_BATCH]
            record_at = _load_records((run, inner.record) for _block, run, inner in batch)
            for block, run, inner in batch:
                record = record_at(run, inner.record)
                section = inner.section
                if section['type'] == 'page_header' and 'conditions' in section:
                    section = run._apply_section_conditions(section, record, inner.record, inner.group)
                    if section['hidden']:
                        continue
                printed = run._make_printed_section(section, inner, record)
                if block.run:
                    printed.level = self._get_level(block)
                    printed.contents = [
                        ({**element, 'x': element['x'] + block.left}, content) for element, content in printed.contents
                    ]
                yield printed
            self.env.invalidate_all()

    def _get_export_items(self):
        """ Return the printed blocks, with the data of the charts below them.

        Each one is ``(block, run, block of that run)``: they only differ in the subreports.
        """
        items = []
        for block in (block for page in self.pages for block in page.blocks if block.height and not block.is_repeated):
            run, inner = block.run or self, block.inner or block
            items += [(block, run, item) for item in (inner, *run._get_chart_tables(inner))]
        return items

    def _get_level(self, block):
        """ Return how many groups contain a block. """
        kind = section_kind(block.section)
        if kind in GROUP_SECTIONS:
            return block.group.position + (block.run is not None)
        return len(self.grouping.groups_by_record[block.record]) if kind == 'detail' and self.record_count else 0

    def _make_printed_section(self, section, block, record):
        contents = []
        for element in section['elements']:
            if _depends_on_page(element):
                continue
            if 'conditions' in element:
                element = self._apply_conditions(element, record, block.record, block.group)  # noqa: PLW2901
                if element is None:
                    continue
            contents.append((
                element, None if element['type'] in SHAPES else self.get_content(element, record, block.record, block.group),
            ))
        return PrintedSection(section['type'], block.height, _get_background(section, block.record), self._get_level(block), contents)

    def iter_records(self):
        """ Yield ``(index, record)`` in the order of the report, reading them in batches. """
        for start in range(0, self.record_count, RECORDS_PER_BATCH):
            indexes = range(start, min(start + RECORDS_PER_BATCH, self.record_count))
            records = self._load(indexes)
            for position, index in enumerate(indexes):
                yield index, records[position:position + 1]
            self.env.invalidate_all()

    def _get_specials(self):
        env = self.env
        now = fields.Datetime.now()
        self._today = fields.Datetime.context_timestamp(env.user, now).date()
        return {
            'page_count': UNKNOWN,
            'record_count': self.source.format_integer(len(self.ids)),
            'print_time': format_time(env, now, time_format='short'),
            **self.source.specials,
        }

    def _check_size(self):
        objects = max(sum(max(1, len(block.section['elements'])) for block in page.blocks) for page in self.pages)
        if objects > MAX_OBJECTS_PER_PAGE:
            raise UserError(self.env._("There are too many objects on each page. Make the sections taller."))

    # -------------------------------------------------------------------------
    # Pagination
    # -------------------------------------------------------------------------

    def _fixed_height(self, section_type):
        section = self.sections[section_type, None]
        return 0 if section['hidden'] else section['height']

    def _paginate(self):
        if self.body_height < 0:
            raise UserError(self.env._("The sections are taller than the page. Reduce their height or the margins."))
        blocks = self._make_blocks()
        if self.definition['page']['columns'] > 1:
            self._arrange_columns(blocks)
        paginator = self._make_paginator()
        heights = list(accumulate((block.advance for block in blocks), initial=0))
        last_blocks = self._get_last_blocks(blocks)
        for index, block in enumerate(blocks):
            available = self.body_height - sum(
                header.height for header in paginator.get_repeated_headers(block)
            )
            paginator.add(block, self._get_needed_height(blocks, index, heights, last_blocks, available))
        return paginator.pages

    def _make_paginator(self):
        return Paginator(self.env, self.body_height, {level for level, group in enumerate(self.groups) if group['repeat_header']})

    def _get_needed_height(self, blocks, index, heights, last_blocks, available):
        """ Room needed to print a block: a group header is never left alone at the end of a page.

        :param heights: added up heights of the blocks before each one
        :param last_blocks: index of the last block of each group, by ``id``
        :param float available: height that the group has on a new page
        """
        def get_options(index):
            """ Return the possible heights, the best one first. """
            block = blocks[index]
            if block.section['type'] != 'group_header':
                return [max(block.height, block.needed)]
            last = last_blocks[id(block.group)]
            options = [block.height + option for option in get_options(index + 1)] if index < last else [block.height]
            if self.groups[block.group.level]['keep_together']:
                options.insert(0, heights[last + 1] - heights[index])
            return options

        if blocks[index].section['type'] != 'group_header':
            return blocks[index].needed
        options = get_options(index)
        if index and blocks[index - 1].section['type'] == 'group_header':
            # The outer header has already made room for this one. Moving it would leave that one alone
            return options[-1]
        return next((height for height in options if height <= available + EPSILON), options[-1])

    def _arrange_columns(self, blocks):
        """ Place the details that follow each other in rows. All the ones of a row are as tall as the tallest. """
        columns = self.definition['page']['columns']
        rows, previous = [], None
        for block in blocks:
            if block.section['type'] == 'detail':
                if (
                    previous and len(rows[-1]) < columns
                    and not block.section['new_page_before'] and not previous.section['new_page_after']
                ):
                    rows[-1].append(block)
                else:
                    rows.append([block])
                previous = block
            else:
                previous = None
        width = detail_width(self.definition) + self.definition['page']['column_gap']
        for row in rows:
            height = max(block.height for block in row)
            for column, block in enumerate(row):
                block.column, block.left, block.height = column, column * width, height

    def _get_last_blocks(self, blocks):
        """ Return the index of the last block of each group, by ``id``. """
        result = {}
        for index, block in enumerate(blocks):
            section_type = section_kind(block.section)
            if section_type in ('report_header', 'report_footer'):
                continue
            groups = self.grouping.groups_by_record[block.record]
            if section_type != 'detail':
                groups = groups[:block.group.position + 1]
            for group in groups:
                result[id(group)] = index
        return result

    def _make_blocks(self):
        """ Return every section to print, in order, except those of the page. """
        blocks = []
        root = self.grouping.root
        last = max(self.record_count - 1, 0)
        # Sections whose height, or whether they are printed, depends on their content
        flexible = {
            key for key, section in self.sections.items()
            if section.get('suppress_blank') or any(map(_is_flow, section['elements']))
            or (key[0] not in ('page_header', 'page_footer') and any(map(can_grow, section['elements'])))
        }
        reads_records = any(
            element['type'] == 'field' or parse_references(element.get('text', ''))
            or element.get('conditions')
            for key in flexible for element in self.sections[key]['elements']
        ) or any('conditions' in section for section in self.sections.values())
        # To know whether they are empty
        blank_images = image_paths({'sections': [
            section for section in self.sections.values() if section.get('suppress_blank')
        ]})
        reads_records = reads_records or bool(blank_images)
        records, first = self._load([0], blank_images), 0

        def add(section_type, group_id, index, group):
            section = self.sections[section_type, group_id]
            if 'conditions' in section:
                section = self._apply_section_conditions(section, records[index - first:index - first + 1], index, group)
            if section['hidden'] or not section['height']:
                return
            record = records[index - first:index - first + 1]
            if any(map(_is_flow, section['elements'])):
                blocks.extend(self._split_section(section, record, index, group))
                return
            height = section['height']
            if (section_type, group_id) in flexible:
                layout, height = self._layout_section(section, record, index, group)
                if section['suppress_blank'] and not any(
                    placed.lines or placed.value or self._has_drawing(placed.element, record) for placed in layout
                ):
                    return
            blocks.append(Block(section, height, index, group))

        add('report_header', None, 0, root)
        previous = []
        for index, current in enumerate(self.grouping.groups_by_record):
            if reads_records and index % RECORDS_PER_BATCH == 0:
                # The footers show the previous record
                first = max(index - 1, 0)
                records = self._load(range(first, index + RECORDS_PER_BATCH), blank_images)
            for group in reversed(previous):
                if group.end == index:
                    add('group_footer', self.groups[group.level]['id'], index - 1, group)
            for group in current:
                if group.start == index:
                    add('group_header', self.groups[group.level]['id'], index, group)
            add('detail', None, index, root)
            previous = current
        if not reads_records:
            first = last
            records = self._load([last], blank_images)
        for group in reversed(previous):
            add('group_footer', self.groups[group.level]['id'], last, group)
        add('report_footer', None, last, root)
        return blocks

    # -------------------------------------------------------------------------
    # Charts and cross-tabs
    # -------------------------------------------------------------------------

    def _get_pivot_values(self, group):
        """ Return the fields of the charts and the cross-tabs, and their values in the records of a group. """
        if self._pivot_values is None:
            paths = pivot_paths(self.definition)
            group_paths = {
                item['field'] for element in pivot_elements(self.definition)
                for rows, column in [pivot_groups(element)] for item in (*rows, column) if item
            }
            self._pivot_values = paths, read_values(self.source, self.ids, paths, group_paths)
        paths, rows = self._pivot_values
        return paths, rows[group.start:group.end]

    def _split_section(self, section, record, index, group):
        """ Return the blocks of a section with cross-tabs or subreports: each one of their rows can go on another page.

        A table takes the whole width: the elements beside it are printed above.
        """
        tables = sorted((element for element in section['elements'] if _is_flow(element)), key=lambda element: element['y'])
        others = [element for element in section['elements'] if not _is_flow(element)]
        blocks = []
        offset = 0

        def add_part(elements, height):
            part = {
                # Only the first one is the header that can be repeated
                **section, 'type': 'table' if blocks else section['type'], 'part_of': section['type'],
                'elements': [{**element, 'y': max(round(element['y'] - offset, 2), 0)} for element in elements],
            }
            part['height'] = round(max([height, *(element['y'] + element['height'] for element in part['elements'])]), 2)
            if not part['height']:
                return
            layout, total = self._layout_section(part, record, index, group)
            if part['suppress_blank'] and not any(
                placed.lines or placed.value or self._has_drawing(placed.element, record) for placed in layout
            ):
                return
            blocks.append(Block(part, total, index, group))

        for table in tables:
            end = table['y'] + table['height']
            above = [element for element in others if element['y'] < end - 0.01]
            others = [element for element in others if element['y'] >= end - 0.01]
            add_part(above, table['y'] - offset)
            offset = end
            if 'conditions' in table:
                table = self._apply_conditions(table, record, index, group)  # noqa: PLW2901
            if table and table['type'] == 'subreport':
                blocks.extend(self._make_subreport_blocks(section, table, index, group))
            elif table and group.end > group.start:
                blocks.extend(self._make_table_blocks(section, table, index, group))
        add_part(others, section['height'] - offset)
        if section['type'] == 'group_header' and blocks and blocks[0].section['type'] == 'table':
            # The group begins with a header, even if it is empty: it keeps the group together
            blocks.insert(0, Block({**section, 'height': 0, 'elements': []}, 0, index, group))
        for position, block in enumerate(blocks):
            block.section['new_page_before'] = section.get('new_page_before', False) and position == 0
            block.section['new_page_after'] = section.get('new_page_after', False) and position == len(blocks) - 1
        return blocks

    def _make_table_blocks(self, section, table, index, group, is_chart=False):
        result = []
        for part in make_crosstab(self.source, table, self._get_pivot_values(group), self.content_width):
            blocks, headers = [], ()
            report = self.parent or self
            report._cell_count += sum(len(row.elements) for row in part.rows)
            if report._cell_count > MAX_TOTAL_CELLS:
                raise UserError(self.env._("The cross-tabs of this report have too many cells. Filter the records."))
            for row in (*part.headers, *part.rows):
                is_header = len(headers) < len(part.headers)
                block = Block({
                    'type': 'table', 'part_of': section_kind(section), 'height': row.height, 'elements': row.elements, 'hidden': False,
                    'background': section['background'], 'is_chart': is_chart,
                    **({'group': section['group']} if 'group' in section else {}),
                }, row.height, index, group, headers=() if is_header else headers)
                blocks.append(block)
                if is_header:
                    headers += (block,)
            if len(part.rows) > 1:
                # Nor the totals at the beginning of the next one
                blocks[-2].needed = blocks[-2].height + blocks[-1].height
            if headers:
                # The first ones are not left alone at the end of a page
                first = blocks[len(headers)] if part.rows else None
                headers[0].needed = sum(header.height for header in headers) + (max(first.height, first.needed) if first else 0)
                if not headers[0].section['elements']:
                    # The space between two parts is not repeated
                    for block in blocks:
                        if block.headers == headers:
                            block.headers = headers[1:]
            result += blocks
        return result

    # -------------------------------------------------------------------------
    # Subreports
    # -------------------------------------------------------------------------

    def _get_subreport(self, element):
        if element['id'] not in self._subreports:
            self._subreports[element['id']] = Subreport(self, element, partial(self._open_subreport, parent=self))
        return self._subreports[element['id']]

    def get_subreport_options(self, element_id, index):
        """ Return what is needed to open a subreport on demand: its id, and :meth:`Subreport.get_options`. """
        element = next((
            element for section in self.definition['sections'] for element in section['elements']
            if element['type'] == 'subreport' and element['id'] == element_id and element['report_id']
        ), None)
        if element is None or not (0 <= index < self.record_count or not element['links']):
            raise UserError(self.env._("There is no subreport to open."))
        return element['report_id'], *self._get_subreport(element).get_options(index)

    def add_execution(self, run, seconds):
        """ Take into account an execution of a subreport: all of them are in memory at the same time. """
        self._subreport_records += len(run.ids)
        self._subreport_seconds += seconds
        if self._subreport_records > self.max_records:
            raise UserError(self.env._(
                "The subreports of this report have more than %s records, the limit set by the administrator.",
                self.source.format_integer(self.max_records),
            ))
        if self._subreport_seconds > MAX_SUBREPORT_SECONDS:
            raise UserError(self.env._("The subreports of this report take too long. Link them by a field, or filter the records."))

    def _make_subreport_blocks(self, section, element, index, group):
        run = self._get_subreport(element).get_run(index) if element['report_id'] else None
        if run is None:
            return []
        blocks, title, wrappers = [], (), {}
        paginator = run._make_paginator()
        body = run.get_body()
        self._subreport_size += len(body)
        if self._subreport_size > MAX_SUBREPORT_BLOCKS:
            raise UserError(self.env._("The subreports of this report are too long. Filter the records, or link them."))
        for inner in body:
            # What it would repeat on its own pages
            headers = () if inner.section['type'] == 'page_header' else (*title, *(
                wrappers[id(header)] for header in (*paginator.get_repeated_headers(inner), *inner.headers)
            ))
            paginator.track(inner)
            block = Block({
                'type': 'table', 'part_of': section['type'], 'height': inner.height, 'elements': inner.section['elements'],
                'hidden': False, 'background': None, **({'group': section['group']} if 'group' in section else {}),
            }, inner.height, index, group, needed=inner.needed, headers=headers, run=run, inner=inner, left=element['x'])
            wrappers[id(inner)] = block
            blocks.append(block)
            if inner.section['type'] == 'page_header':
                title = (block,)
        for block, following in reversed(list(pairwise(blocks))):
            if section_kind(block.inner.section) in ('report_header', 'page_header', 'group_header'):
                # Not alone at the end of a page
                block.needed = max(block.needed, block.height + max(following.height, following.needed))
        return blocks

    def get_body(self):
        """ Return the blocks of a subreport. Its page header, that has the titles of the columns, goes once at the beginning. """
        blocks = self._make_blocks()
        header = self.sections['page_header', None]
        if 'conditions' in header:
            header = self._apply_section_conditions(header, self._load([0]), 0, self.grouping.root)
        if not header['hidden'] and header['height']:
            position = sum(section_kind(block.section) == 'report_header' for block in blocks)
            blocks.insert(position, Block(header, header['height'], 0, self.grouping.root))
        return blocks

    # -------------------------------------------------------------------------
    # Alerts
    # -------------------------------------------------------------------------

    def get_alerts(self, limit=1000):
        """ Return the alerts with some record that meets their condition.

        Each one has the ``message`` of the first of them, how many they are (``count``) and the first ``ids``.
        """
        alerts = {}
        if not self.definition['alerts'] or not self.record_count:
            return []
        for index, record in self.iter_records():
            context = FormulaContext(self.source, record, self, index, self.grouping.root)
            for number, alert in enumerate(self.definition['alerts']):
                if not context.evaluate(self._conditions['alert', number]['alert']):
                    continue
                if number not in alerts:
                    message = self.get_content({'type': 'text', 'text': alert['message']}, record, index, self.grouping.root).texts[0]
                    alerts[number] = {'name': alert['name'], 'message': message, 'count': 0, 'ids': []}
                alerts[number]['count'] += 1
                if len(alerts[number]['ids']) < limit:
                    alerts[number]['ids'].append(self.ids[index])
        return [alerts[number] for number in sorted(alerts)]

    def _get_chart_tables(self, block):
        """ Return the blocks with the data of the charts of a section, for the files without the drawing. """
        if id(block) in self._chart_tables:
            return self._chart_tables[id(block)]
        result = self._chart_tables[id(block)] = []
        for element in block.section['elements']:
            if element['type'] != 'chart' or block.is_repeated or block.group.end == block.group.start:
                continue
            if 'conditions' in element and self._apply_conditions(element, self._load([block.record]), block.record, block.group) is None:
                continue
            category = element['category']
            table = chart_as_crosstab(
                element, element['title'] or self._get_label(category['field']), self._get_label(element['value']['field']), MAX_SERIES,
            )
            if Pivot.find_currencies(self.source, pivot_specs(element), self._get_pivot_values(block.group)) > 1:
                # The table can have them, but not be sorted by them
                table['rows'][0].update(sort=None, limit=None)
            try:
                result += self._make_table_blocks(block.section, table, block.record, block.group, is_chart=True)
            except TooManyCellsError as error:
                # The report has no table: it is not a reason to stop it
                message = {**element, 'type': 'cell', 'content': {'texts': [str(error)]}}
                result.append(Block({
                    'type': 'table', 'part_of': section_kind(block.section), 'height': element['height'], 'elements': [message],
                    'hidden': False, 'background': None, 'is_chart': True,
                }, element['height'], block.record, block.group))
        return result

    def get_table_cells(self):
        """ Return the cells of the cross-tabs and of the data of the charts, one per position. """
        cells = [
            {**element, 'x': element['x'] + block.left} if block.run else element for block, _run, item in self._get_export_items()
            if item.section['type'] == 'table' or block.run
            for element in item.section['elements'] if element['type'] == 'cell' or (block.run and element['type'] not in SHAPES)
        ]
        return list({(element['x'], element['width']): element for element in cells}.values())

    def _get_label(self, path):
        if not is_field(path) or self.model_name not in self.env:
            return path.lstrip('@').replace('_', ' ').capitalize()
        return resolve_path(self.env[self.model_name], path)[-1]._description_string(self.env)

    def _draw_chart(self, element, group):
        """ Return the items of a chart, from the corner of its box. """
        key = element['id'], id(group)
        if key not in self._charts:
            size = element['width'], element['height']
            try:
                data = make_chart_data(self.source, element, self._get_pivot_values(group))
                self._charts[key] = draw_chart(self.env, element, data, *size)
            except ChartError as error:
                self._charts[key] = draw_message(str(error), element, *size)
        return self._charts[key]

    def _draw_barcode(self, placed):
        """ Return the items of a bar code, from the corner of its box. A wrong value does not stop the report. """
        element, style = placed.element, placed.element['style']
        size = style['font_size'] if element['show_text'] and element['symbology'] != 'qr' else 0
        try:
            items, value = draw_barcode(element['symbology'], placed.value, element['width'], element['height'], style['color'], size)
        except BarcodeError:
            return draw_message(self.env._(
                "“%(value)s” is not valid as %(code)s, or does not fit.", value=placed.value[:40], code=LABELS[element['symbology']],
            ), element, element['width'], element['height'])
        if size:
            width = text_width(value, font_name(style['bold'], style['italic']), size)
            items.append({
                'type': 'text', 'x': max((element['width'] - width) / 2, 0), 'y': get_text_baseline(element['height'], size),
                'width': round(width, 2), 'text': value, 'font_size': size, 'bold': style['bold'], 'italic': style['italic'],
                'color': style['color'],
            })
        return items

    # -------------------------------------------------------------------------
    # Composition
    # -------------------------------------------------------------------------

    def _load(self, indexes, paths=()):
        """ Return the records at ``indexes``, or an empty recordset if there are none. """
        return self.source.load(
            [self.ids[index] for index in indexes if index < self.record_count], [*self.paths, *paths],
        )

    def _compose(self, pages):
        self.images = {}
        items = [(self, 0)]
        for page in pages:
            for block in page.blocks:
                items.append((self, block.record))
                if block.run:
                    block.run.images = self.images
                    items.append((block.run, block.inner.record))
        record_at = _load_records(items, with_images=True)
        return [self._compose_page(page, record_at) for page in pages]

    def _compose_page(self, page, record_at):
        margins = self.definition['page']
        items = []
        top = margins['margin_top']
        root = self.grouping.root
        # The page header shows the first record of the page and the footer the last one
        body = [
            block for block in page.blocks if section_kind(block.section) != 'report_header' and not block.is_repeated
        ] or page.blocks
        first = body[0].record if body and page.number > 1 else 0
        last = body[-1].record if body else 0

        def add(section, height, index, group, run=self, left=0):
            nonlocal top
            record = record_at(run, index)
            if 'conditions' in section and section['type'] in ('page_header', 'page_footer'):
                # The other ones were calculated with their block. These two keep their height
                if section['hidden']:
                    return
                section = run._apply_section_conditions(section, record, index, group)
                if section['hidden']:
                    top += height
                    return
            if section['hidden']:
                return
            layout, _height = run._layout_section(section, record, index, group, page)
            width = min(run.content_width, self.content_width - left) if run is not self or left else self.content_width
            if section['type'] == 'detail' and run.definition['page']['columns'] > 1:
                width = detail_width(run.definition)
            run._add_items(items, section, height, top, layout, index, record, group, margins['margin_left'] + left, width)
            top += height

        def add_block(block):
            nonlocal top
            if block.column:
                top -= block.height
            inner = block.inner or block
            add(inner.section, inner.height, inner.record, inner.group, block.run or self, block.left)

        blocks = list(page.blocks)
        while page.number == 1 and blocks and section_kind(blocks[0].section) == 'report_header':
            add_block(blocks.pop(0))
        page_header = self.sections['page_header', None]
        add(page_header, page_header['height'], first, root)
        for block in blocks:
            add_block(block)
        page_footer = self.sections['page_footer', None]
        top = self.page_height - margins['margin_bottom'] - page_footer['height']
        add(page_footer, page_footer['height'], last, root)
        return items

    def _layout_section(self, section, record, index, group, page=None):
        """ Lay out the texts of a section.

        :param page: page that is being composed, unknown during the pagination
        :return: a :class:`PlacedElement` for each element, and the height of the
            section. An element moves down when one above it grows.
        """
        result = {}
        growths = []  # (bottom of the element in the design, displacement of what is below it)
        indent = min(group.depth * INDENT, self.content_width / 2) if section_kind(section) in GROUP_SECTIONS and section['type'] != 'table' else 0
        for element in sorted(section['elements'], key=lambda element: element['y']):
            if indent and _prints_group_name(element):
                # Only the name, so that the amounts stay in their column
                width = max(element['width'] - indent, 1)
                element = {**element, 'x': element['x'] + element['width'] - width, 'width': width}  # noqa: PLW2901
            shift = max((extra for bottom, extra in growths if bottom <= element['y'] + 0.01), default=0)
            if 'conditions' in element:
                element = self._apply_conditions(element, record, index, group)  # noqa: PLW2901
                if element is None:
                    continue
            lines = self._layout_element(section, element, record, index, group, page, shift)
            growth = get_growth(lines, element) if can_grow(element) else 0
            placed = result[element['id']] = PlacedElement(element, shift, element['height'] + growth, lines)
            if element['type'] == 'barcode':
                placed.value = self.get_content(element, record, index, group, page).texts[0].strip()
            if shift or growth:
                growths.append((element['y'] + element['height'], shift + growth))
        for placed in result.values():
            if placed.element['type'] == 'box':
                # It grows with what it contains
                top, bottom = placed.element['y'], placed.element['y'] + placed.element['height']
                placed.height += max(
                    (extra - placed.shift for end, extra in growths if top < end <= bottom + 0.01), default=0,
                )
        height = round(section['height'] + max((extra for _bottom, extra in growths), default=0), 2)
        # In the order of the design, that tells which ones are in front
        return [result[element['id']] for element in section['elements'] if element['id'] in result], height

    def _evaluate_conditions(self, key, record, index, group):
        """ Yield the properties that change for a record, with their value. """
        context = FormulaContext(self.source, record, self, index, group)
        for name, formula in self._conditions[key].items():
            value = context.evaluate(formula)
            if formula.type == 'text':
                value = COLORS.get((value or '').lower(), value or '').upper()
                if COLOR_RE.fullmatch(value):
                    yield name, value
            elif value is not None:
                yield name, value

    def _apply_conditions(self, element, record, index, group):
        """ Return an element with the style of a record, or ``None`` if it is hidden. """
        values = dict(self._evaluate_conditions(('element', element['id']), record, index, group))
        if values.pop('hidden', False):
            return None
        return {**element, 'style': {**element['style'], **values}}

    def _apply_section_conditions(self, section, record, index, group):
        key = 'section', section['type'], section.get('group')
        return {**section, **dict(self._evaluate_conditions(key, record, index, group))}

    def _read(self, record, path, index, group):
        if not is_field(path):
            return FormulaContext(self.source, record, self, index, group).read(path)
        return self.source.read(record, path) if record else None

    def get_running_total(self, name, index):
        """ Return the values of a running total, one per currency, once the record at ``index`` is added. """
        values = self.grouping.running_totals[name]
        return values[index] if index < len(values) else []

    def _get_percentages(self, element, group, index):
        """ Return the values of a summary as percentages of the ones of the report or of an outer group. """
        spec = element['field'], element['operation']
        container = self.grouping.root
        if element['percent_of'] != 'report' and self.record_count:
            # The outermost one, if they are hierarchical
            container = next(
                item for item in self.grouping.groups_by_record[index]
                if self.groups[item.level]['id'] == element['percent_of']
            )
        result = []
        for value in group.summaries[spec]:
            amount, currency = value if isinstance(value, tuple) else (value, None)
            total = next((
                other[0] if isinstance(other, tuple) else other for other in container.summaries[spec]
                if not isinstance(other, tuple) or other[1] == currency
            ), 0)
            if total:
                result.append(amount / total * 100)
        return result

    def _layout_element(self, section, element, record, index, group, page, shift):
        if element['type'] in (*SHAPES, 'barcode'):
            return []
        max_height = 0
        if can_grow(element):
            # The objects above have already taken part of the page
            max_height = self.body_height - (section['height'] - element['height']) - shift
        if element['type'] == 'text' and not parse_references(element['text']):
            # Always the same: a long text is not measured again for each record
            style = element['style']
            key = element['id'], shift, style['bold'], style['italic'], get_padding(style)
            if key not in self._text_layouts:
                self._text_layouts[key] = layout_text(fill_text(element['text'], None), element, max_height=max_height)
            return self._text_layouts[key]
        content = self.get_content(element, record, index, group, page)
        # One line per currency
        printed = [
            (text, _get_color(element, value, text) if content.is_number else None)
            for text, value in zip_longest(content.texts, content.values) if text
        ]
        return layout_text(
            '\n'.join(text for text, _color in printed), element, content.is_number, max_height,
            [color for _text, color in printed],
        )

    def get_content(self, element, record, index, group, page=None):
        """ Return the :class:`Content` of an element that is not a shape, for the record at ``index``.

        :param page: page that is being composed, unknown during the pagination
        """
        source = self.source
        match element['type']:
            case 'cell':
                return Content(**element['content'])
            case 'text' | 'barcode' | 'subreport':
                is_code = element['type'] == 'barcode'
                # A reader must find the number as it is
                options = {'thousands': False, 'symbol': False} if is_code else None

                def get_value(is_special, name):
                    if is_special:
                        text, is_number = self._get_special(name, record, index, group, page)
                        return re.sub(r'\D', '', text) if is_code and is_number else text
                    if name.startswith('#'):
                        return ' + '.join(source.format(name, value, options) for value in self.get_running_total(name[1:], index))
                    return source.format(name, self._read(record, name, index, group), options) if record or not is_field(name) else ''
                return Content([fill_text(element['text'], get_value)])
            case 'field' if element['field'].startswith('#'):
                path = element['field']
                values = self.get_running_total(path[1:], index)
                return Content(
                    [source.format(path, value, element['format']) for value in values], values,
                    self.get_running_type(path), is_number=True,
                )
            case 'field':
                path = element['field']
                value = self._read(record, path, index, group)
                return Content(
                    [source.format(path, value, element['format'])], [value], source.get_type(path), source.is_numeric(path),
                )
            case 'summary' if element.get('percent_of'):
                values = self._get_percentages(element, group, index)
                return Content(
                    [source.format_percentage(value, element['format']) for value in values], values, 'percentage', is_number=True,
                )
            case 'summary':
                path, operation = element['field'], element['operation']
                values = group.summaries[path, operation]
                return Content(
                    [source.format_summary(path, operation, value, element['format']) for value in values], values,
                    self._get_summary_type(path, operation), is_number=True,
                )
        text, is_number = self._get_special(element['special'], record, index, group, page, element.get('format'))
        values = {'record_number': [index + 1], 'record_count': [self.record_count]}.get(element['special'], [])
        return Content([text], values if self.record_count else [], 'integer' if values else 'char', is_number)

    def make_text(self, text):
        return Content([text])

    def get_running_type(self, path):
        total = self.formulas.running_totals[path[1:]]
        return self._get_summary_type(total['field'], total['operation'])

    def _get_summary_type(self, path, operation):
        """ Return the type of what :meth:`Source.format_summary` prints. """
        field_type = self.source.get_type(path)
        if operation == 'count':
            return 'integer'
        return 'float' if operation == 'average' and field_type == 'integer' else field_type

    def _get_special(self, name, record, index, group, page, options=None):
        """ Return the text of a special field and whether it is a number. """
        match name:
            case 'page_number':
                return (self.source.format_integer(page.number) if page else UNKNOWN), True
            case 'page_n_of_m':
                return self.env._(
                    "Page %(number)s of %(total)s",
                    number=self.source.format_integer(page.number) if page else UNKNOWN,
                    total=self._specials['page_count'],
                ), False
            case 'record_number':
                return (self.source.format_integer(index + 1) if self.record_count else ''), True
            case 'print_date':
                return format_day(self.env, self._today, options), False
            case 'group_name':
                return group.name, False
            case 'page_count' | 'record_count':
                return self._specials[name], True
        return self._specials[name], False

    def _has_drawing(self, element, record):
        if element['type'] == 'chart':
            return self.record_count > 0
        if element['type'] != 'image':
            return False
        return element['source'] != 'field' or bool(record and self.source.read(record, element['field']))

    def _get_image(self, element, record):
        """ Return the image to print in an element, or ``None``. """
        size = element['width'], element['height']
        if element['source'] == 'field':
            return make_image(self.source.read(record, element['field']), *size) if record else None
        if element['id'] not in self._fixed_images:
            if element['source'] == 'company_logo':
                content = self.env.company.logo
            else:
                owner = self.image_owner
                attachment = (self.env if owner is None else owner.env)['ir.attachment'].browse(element['attachment_id'] or ()).exists()
                # The definition could have been stored before the check of its attachments, or have
                # the image of a report that its designer cannot read
                is_valid = attachment.res_model == 'emerald.report' and (owner is None or attachment.res_id == owner.id)
                content = attachment.raw if is_valid else None
            self._fixed_images[element['id']] = make_image(content, *size)
        return self._fixed_images[element['id']]

    def _get_link(self, element, index, group):
        """ Return what can be opened from an element: its record, or the ones that it summarizes. """
        if element['type'] == 'subreport':
            return {'subreport': element['id'], 'index': index} if self.is_interactive and element['report_id'] else None
        if self.parent:
            # Its groups are not those of the page
            is_record = element['type'] == 'field' and group is self.grouping.root and self.parent.is_interactive and self.model_name in self.env
            return {'record': self.ids[index], 'model': self.model_name} if is_record and not self.is_query and self.record_count else None
        if not self.has_links or not self.record_count:
            return None
        if element['type'] == 'summary':
            return {'group': self._group_numbers[id(group)]}
        return {'record': self.ids[index]} if element['type'] == 'field' and group is self.grouping.root else None

    def _add_items(self, items, section, height, top, layout, index, record, group, left, section_width):
        def add_rect(x, y, width, height, color):
            items.append({
                'type': 'rect', 'x': round(x, 2), 'y': round(y, 2),
                'width': round(width, 2), 'height': round(height, 2), 'color': color,
            })

        background = _get_background(section, index)
        if background and height:
            add_rect(left, top, section_width, height, background)
        for placed in layout:
            element, style = placed.element, placed.element['style']
            x, y, width = left + element['x'], top + element['y'] + placed.shift, element['width']
            if element['type'] == 'line':
                add_rect(x, y, width, placed.height, style['color'])
                continue
            if style['background']:
                add_rect(x, y, width, placed.height, style['background'])
            if element['type'] == 'image' and (image := self._get_image(element, record)):
                self.images[image.key] = image
                image_width, image_height = image.fit(width, placed.height)
                free = {'left': 0, 'center': 0.5, 'right': 1}[style['align']]
                items.append({
                    'type': 'image',
                    'x': round(x + (width - image_width) * free, 2),
                    'y': round(y + (placed.height - image_height) / 2, 2),
                    'width': round(image_width, 2), 'height': round(image_height, 2),
                    'image': image.key,
                })
            if border := min(style['border_width'], width / 2, placed.height / 2):
                color = style['border_color']
                add_rect(x, y, width, border, color)
                add_rect(x, y + placed.height - border, width, border, color)
                add_rect(x, y + border, border, placed.height - 2 * border, color)
                add_rect(x + width - border, y + border, border, placed.height - 2 * border, color)
            drawing = ()
            if element['type'] == 'chart':
                drawing = self._draw_chart(element, group)
            elif element['type'] == 'barcode' and placed.value:
                drawing = self._draw_barcode(placed)
            items.extend(move_items(drawing, x, y))
            link = self._get_link(element, index, group) if section['type'] in LINKED_SECTIONS else None
            for line in placed.lines:
                color = line.get('color', style['color'])
                items.append({
                    'type': 'text',
                    'x': round(x + line['x'], 2), 'y': round(y + line['y'], 2), 'width': line['width'],
                    'text': line['text'],
                    'font_size': style['font_size'],
                    'bold': style['bold'], 'italic': style['italic'],
                    'color': color,
                    **({'link': link} if link else {}),
                })
                if style['underline']:
                    add_rect(
                        x + line['x'], y + line['y'] + style['font_size'] * 0.1,
                        line['width'], max(style['font_size'] * 0.06, 0.4), color,
                    )


def _get_color(element, value, text):
    """ Return the color of a negative number, if it has its own.

    :param str text: the printed number, that may have been rounded to zero
    """
    if not (element.get('format') or {}).get('negative_red'):
        return None
    amount = value[0] if isinstance(value, tuple) else value
    is_negative = isinstance(amount, (int, float)) and amount < 0 and re.search(r'[1-9]', text)
    return NEGATIVE_COLOR if is_negative else None


def _fold(text):
    """ Return a text to compare, without case nor accents. """
    return ''.join(
        character for character in unicodedata.normalize('NFKD', text) if not unicodedata.combining(character)
    ).casefold()


def _get_background(section, index):
    if section.get('alternate_background') and index % 2:
        return section['alternate_background']
    return section['background']


def _depends_on_page(element):
    return element.get('special') in PAGE_SPECIALS or any(
        is_special and name in PAGE_SPECIALS for is_special, name in parse_references(element.get('text', ''))
    )


def _prints_group_name(element):
    return element.get('special') == 'group_name' or (
        element['type'] == 'text' and (True, 'group_name') in parse_references(element['text'])
    )


def _is_flow(element):
    """ Whether an element is printed as rows that can go on several pages. """
    return element['type'] == 'crosstab' or (element['type'] == 'subreport' and not element['on_demand'])


def _load_records(items, with_images=False):
    """ Read at once the records of several executions.

    :param items: ``(run, index of the record)``
    :return: function that returns one of them, empty if there are none
    """
    runs, ids = {}, {}
    for run, index in items:
        # The ones of a subreport share its source
        key = id(run.source)
        runs[key] = run
        if index < run.record_count:
            ids.setdefault(key, {})[run.ids[index]] = True
    loaded = {}
    for key, run in runs.items():
        found = list(ids.get(key, ()))
        records = run.source.load(found, [*run.paths, *(run.image_paths if with_images else ())])
        loaded[key] = records, {record_id: position for position, record_id in enumerate(found)}

    def record_at(run, index):
        records, positions = loaded[id(run.source)]
        position = positions[run.ids[index]] if index < run.record_count else len(positions)
        return records[position:position + 1]
    return record_at


def can_grow(element):
    # Hiding one of the currencies of a summary would show a wrong total
    return element['type'] == 'summary' or element.get('field', '').startswith('#') or element.get('can_grow', False)
