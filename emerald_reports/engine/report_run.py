# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Second pass: read the values and compose the pages.

A composed page is a list of items with absolute positions, in points from the
top left corner of the paper:

* ``{'type': 'text', 'x', 'y', 'text', 'font_size', 'bold', 'italic', 'color'}``,
  where ``y`` is the baseline;
* ``{'type': 'rect', 'x', 'y', 'width', 'height', 'color'}``.

The preview and the PDF draw this same list.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tools.misc import format_date, format_time, formatLang

from .datasource import DataSource
from .definition import field_paths, page_size
from .pagination import paginate
from .text_layout import layout_text

RECORDS_PER_BATCH = 1000
MAX_OBJECTS_PER_PAGE = 20000


class ReportRun:
    """ One execution of a report, for the user and the companies of ``env``. """

    def __init__(self, env, name, model_name, definition, max_records):
        self.env = env
        self.name = name
        self.definition = definition
        self.sections = {section['type']: section for section in definition['sections']}
        self.source = DataSource(env, model_name, field_paths(definition))
        self.ids = self.source.search_ids(limit=max_records + 1)
        if len(self.ids) > max_records:
            raise UserError(env._(
                "This report has more than %s records, the limit set by the administrator.",
                formatLang(env, max_records, digits=0),
            ))
        page = definition['page']
        self.page_width, self.page_height = page_size(page)
        self.plans = paginate(
            env,
            {section_type: section['height'] for section_type, section in self.sections.items()},
            self.page_height - page['margin_top'] - page['margin_bottom'],
            len(self.ids),
        )
        records_per_page = max(plan.end - plan.start for plan in self.plans)
        if records_per_page * len(self.sections['detail']['elements']) > MAX_OBJECTS_PER_PAGE:
            raise UserError(env._("There are too many objects on each page. Make the details section taller."))
        self._text_layouts = {}
        now = fields.Datetime.now()
        self._specials = {
            'page_count': self._integer(len(self.plans)),
            'record_count': self._integer(len(self.ids)),
            'print_date': format_date(env, fields.Datetime.context_timestamp(env.user, now).date()),
            'print_time': format_time(env, now, time_format='short'),
            'report_name': name,
            'company_name': env.company.name,
            'user_name': env.user.name,
        }

    @property
    def page_count(self):
        return len(self.plans)

    @property
    def record_count(self):
        return len(self.ids)

    def compose_page(self, number):
        """ Return the items of one page, reading only its records. """
        plan = self.plans[number - 1]
        return self._compose([plan])[0]

    def iter_pages(self):
        """ Yield the items of every page, reading the records in batches. """
        batch = []
        for plan in self.plans:
            batch.append(plan)
            if plan.end - batch[0].start >= RECORDS_PER_BATCH:
                yield from self._compose(batch)
                batch = []
                # Do not keep the whole report in memory
                self.env.invalidate_all()
        if batch:
            yield from self._compose(batch)

    def _integer(self, value):
        return formatLang(self.env, value, digits=0)

    def _compose(self, plans):
        indexes = sorted({
            index
            for plan in plans
            for index in (*self._edge_indexes(plan), *range(plan.start, plan.end))
            if index < self.record_count
        })
        positions = {index: position for position, index in enumerate(indexes)}
        records = self.source.load([self.ids[index] for index in indexes])

        def record_at(index):
            position = positions.get(index, len(records))
            return records[position:position + 1], index + 1

        return [self._compose_page(plan, record_at) for plan in plans]

    def _edge_indexes(self, plan):
        """ Return the records shown by the headers and by the footers of a page. """
        last = max(self.record_count - 1, 0)
        if not self.sections['detail']['height']:
            return 0, last
        return min(plan.start, last), max(plan.end - 1, 0)

    def _compose_page(self, plan, record_at):
        page = self.definition['page']
        items = []
        top = page['margin_top']

        def add(section_type, index):
            nonlocal top
            section = self.sections[section_type]
            self._compose_section(items, section, top, plan, *record_at(index))
            top += section['height']

        first_index, last_index = self._edge_indexes(plan)
        if plan.has_report_header:
            add('report_header', 0)
        add('page_header', first_index)
        for index in range(plan.start, plan.end):
            add('detail', index)
        if plan.has_report_footer:
            add('report_footer', last_index)
        top = self.page_height - page['margin_bottom'] - self.sections['page_footer']['height']
        add('page_footer', last_index)
        return items

    def _compose_section(self, items, section, top, plan, record, record_number):
        left = self.definition['page']['margin_left']
        for element in section['elements']:
            x, y, style = left + element['x'], top + element['y'], element['style']
            if element['type'] == 'line':
                items.append({
                    'type': 'rect',
                    'x': round(x, 2), 'y': round(y, 2),
                    'width': element['width'], 'height': element['height'],
                    'color': style['color'],
                })
                continue
            text, is_number = self._element_text(element, plan, record, record_number)
            if element['type'] == 'text':
                # Always the same: a long text is not measured again for each record
                if element['id'] not in self._text_layouts:
                    self._text_layouts[element['id']] = layout_text(text, element)
                lines = self._text_layouts[element['id']]
            else:
                lines = layout_text(text, element, is_number=is_number)
            for line in lines:
                items.append({
                    'type': 'text',
                    'x': round(x + line['x'], 2), 'y': round(y + line['y'], 2),
                    'text': line['text'],
                    'font_size': style['font_size'],
                    'bold': style['bold'], 'italic': style['italic'],
                    'color': style['color'],
                })
                if style['underline']:
                    items.append({
                        'type': 'rect',
                        'x': round(x + line['x'], 2),
                        'y': round(y + line['y'] + style['font_size'] * 0.1, 2),
                        'width': line['width'],
                        'height': round(max(style['font_size'] * 0.06, 0.4), 2),
                        'color': style['color'],
                    })

    def _element_text(self, element, plan, record, record_number):
        """ Return the text of the element and whether it is a number. """
        if element['type'] == 'text':
            return element['text'], False
        if element['type'] == 'field':
            path = element['field']
            return (self.source.format(record, path) if record else ''), self.source.is_numeric(path)
        match element['special']:
            case 'page_number':
                return self._integer(plan.number), True
            case 'page_n_of_m':
                return self.env._(
                    "Page %(number)s of %(total)s",
                    number=self._integer(plan.number), total=self._specials['page_count'],
                ), False
            case 'record_number':
                return (self._integer(record_number) if record else ''), True
            case 'page_count' | 'record_count' as name:
                return self._specials[name], True
            case name:
                return self._specials[name], False
