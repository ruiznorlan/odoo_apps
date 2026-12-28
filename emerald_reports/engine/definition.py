# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Report definition: a versioned JSON document.

Every length is expressed in points (1/72 inch) from the top left corner of the
section. The definition comes from the browser, so it is never trusted:
:func:`normalize_definition` rebuilds it from the known keys only.
"""

import ast
import contextlib
import math
import re

from odoo.exceptions import ValidationError

DEFINITION_VERSION = 2

PAGE_FORMATS = {
    'letter': (612.0, 792.0),
    'legal': (612.0, 1008.0),
    'a4': (595.28, 841.89),
    'a5': (419.53, 595.28),
}
ORIENTATIONS = ('portrait', 'landscape')
MARGINS = ('margin_top', 'margin_right', 'margin_bottom', 'margin_left')
ELEMENT_TYPES = ('text', 'field', 'summary', 'special', 'line')
GROUP_SECTIONS = ('group_header', 'group_footer')
SUMMARY_SECTIONS = (*GROUP_SECTIONS, 'report_header', 'report_footer')
OPERATIONS = ('sum', 'count', 'average', 'minimum', 'maximum')
INTERVALS = ('day', 'week', 'month', 'quarter', 'year')
DIRECTIONS = ('asc', 'desc')
SPECIAL_FIELDS = (
    'page_number', 'page_count', 'page_n_of_m', 'record_number', 'record_count',
    'print_date', 'print_time', 'report_name', 'company_name', 'user_name', 'group_name',
)
ALIGNMENTS = ('left', 'center', 'right')

MAX_ELEMENTS = 500
MAX_GROUPS = 5
MAX_ORDER_FIELDS = 5
MAX_DOMAIN_LENGTH = 10000
MAX_TEXT_LENGTH = 5000
MAX_LENGTH = 2000.0  # points, larger than any supported page
MAX_FIELD_DEPTH = 6

COLOR_RE = re.compile(r'#[0-9a-fA-F]{6}')
FIELD_PATH_RE = re.compile(r'\w+(\.\w+)*', re.ASCII)
ELEMENT_ID_RE = re.compile(r'\w{1,64}', re.ASCII)


def page_size(page):
    """ Return the ``(width, height)`` of the paper, once oriented. """
    width, height = PAGE_FORMATS[page['format']]
    return (height, width) if page['orientation'] == 'landscape' else (width, height)


def section_keys(groups):
    """ Return the ``(type, group id)`` of the sections, in the order of the designer. """
    ids = [group['id'] for group in groups]
    return [
        ('report_header', None),
        ('page_header', None),
        *(('group_header', group_id) for group_id in ids),
        ('detail', None),
        *(('group_footer', group_id) for group_id in reversed(ids)),
        ('report_footer', None),
        ('page_footer', None),
    ]


def field_paths(definition):
    """ Return the distinct field paths printed by the report, in order. """
    return list(dict.fromkeys(
        element['field']
        for section in definition['sections']
        for element in section['elements']
        if element['type'] == 'field'
    ))


def summary_specs(definition):
    """ Return the distinct ``(field path, operation)`` of the summaries. """
    return list(dict.fromkeys(
        (element['field'], element['operation'])
        for section in definition['sections']
        for element in section['elements']
        if element['type'] == 'summary'
    ))


def parse_domain(env, text):
    """ Return the domain written in ``text``. Only literals: nothing is evaluated.

    :raise ValidationError: if it is not the literal of a list
    """
    domain = None
    if len(text) <= MAX_DOMAIN_LENGTH:
        with contextlib.suppress(ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            domain = ast.literal_eval(text)
    if not isinstance(domain, list):
        raise ValidationError(env._("The filter of the report is not valid."))
    return domain


def upgrade_definition(definition):
    """ Return ``definition`` in the current version of the format. """
    if isinstance(definition, dict) and definition.get('version') == 1:
        # 2: filter, order, groups and options of the sections. All of them are optional.
        definition = {**definition, 'version': 2}
    return definition


def default_definition():
    """ Return the definition of a new report: a title and the page number. """
    def section(section_type, height, *elements):
        return {'type': section_type, 'height': height, 'elements': list(elements)}

    def special(element_id, name, x, width, **style):
        return {
            'id': element_id, 'type': 'special', 'special': name,
            'x': x, 'y': 4.0, 'width': width, 'height': style.get('font_size', 9) * 1.5,
            'style': style,
        }

    return {
        'version': DEFINITION_VERSION,
        'page': {'format': 'letter', 'orientation': 'portrait', **dict.fromkeys(MARGINS, 42.52)},
        'data': {'domain': '[]', 'order': []},
        'groups': [],
        'sections': [
            section(
                'report_header', 42.52,
                special('title', 'report_name', 0.0, 526.0, font_size=16, bold=True),
            ),
            section('page_header', 22.68),
            section('detail', 17.01),
            section('report_footer', 22.68),
            section(
                'page_footer', 22.68,
                special('date', 'print_date', 0.0, 200.0, font_size=8, color='#6B7280'),
                special('page', 'page_n_of_m', 326.0, 200.0, font_size=8, color='#6B7280', align='right'),
            ),
        ],
    }


def normalize_definition(env, definition):
    """ Return a clean copy of ``definition``.

    :raise ValidationError: if it is not a valid report definition
    """
    return _Normalizer(env).normalize(definition)


class _Normalizer:
    def __init__(self, env):
        self.env = env
        self.element_ids = set()

    def normalize(self, definition):
        definition = upgrade_definition(definition)
        self._expect(definition, dict)
        if definition.get('version') != DEFINITION_VERSION:
            raise ValidationError(self.env._("This report was saved with an unsupported format version."))
        page = self._page(definition.get('page'))
        data = self._data(definition.get('data', {}))
        groups = self._groups(definition.get('groups', []))
        sections = self._expect(definition.get('sections'), list)
        keys = [(self._expect(section, dict).get('type'), section.get('group')) for section in sections]
        if keys != section_keys(groups):
            self._fail()
        if sum(len(self._expect(section.get('elements'), list)) for section in sections) > MAX_ELEMENTS:
            raise ValidationError(self.env._("A report cannot have more than %s objects.", MAX_ELEMENTS))
        return {
            'version': DEFINITION_VERSION,
            'page': page,
            'data': data,
            'groups': groups,
            'sections': [self._section(section) for section in sections],
        }

    def _fail(self):
        raise ValidationError(self.env._("The report definition is not valid."))

    def _expect(self, value, expected_type):
        if not isinstance(value, expected_type):
            self._fail()
        return value

    def _choice(self, value, choices):
        if not isinstance(value, str) or value not in choices:
            self._fail()
        return value

    def _match(self, value, regex):
        if not isinstance(value, str) or not regex.fullmatch(value):
            self._fail()
        return value

    def _number(self, value, minimum=0.0, maximum=MAX_LENGTH):
        # bool is a subclass of int
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            self._fail()
        if not math.isfinite(value) or not minimum <= value <= maximum:
            self._fail()
        return round(float(value), 2)

    def _page(self, page):
        self._expect(page, dict)
        result = {
            'format': self._choice(page.get('format'), PAGE_FORMATS),
            'orientation': self._choice(page.get('orientation'), ORIENTATIONS),
            **{margin: self._number(page.get(margin)) for margin in MARGINS},
        }
        width, height = page_size(result)
        if (
            width - result['margin_left'] - result['margin_right'] < 36
            or height - result['margin_top'] - result['margin_bottom'] < 36
        ):
            raise ValidationError(self.env._("The margins leave no room to print."))
        return result

    def _data(self, data):
        self._expect(data, dict)
        domain = self._expect(data.get('domain', '[]'), str)
        parse_domain(self.env, domain)
        order = self._expect(data.get('order', []), list)
        if len(order) > MAX_ORDER_FIELDS:
            self._fail()
        return {
            'domain': domain,
            'order': [{
                'field': self._match(self._expect(item, dict).get('field'), ELEMENT_ID_RE),
                'direction': self._choice(item.get('direction', 'asc'), DIRECTIONS),
            } for item in order],
        }

    def _groups(self, groups):
        self._expect(groups, list)
        if len(groups) > MAX_GROUPS:
            raise ValidationError(self.env._("A report cannot have more than %s groups.", MAX_GROUPS))
        result = [{
            'id': self._match(self._expect(group, dict).get('id'), ELEMENT_ID_RE),
            'field': self._path(group.get('field')),
            'interval': self._choice(group['interval'], INTERVALS) if group.get('interval') else None,
            'direction': self._choice(group.get('direction', 'asc'), DIRECTIONS),
            'keep_together': self._expect(group.get('keep_together', False), bool),
            'repeat_header': self._expect(group.get('repeat_header', False), bool),
        } for group in groups]
        if len({group['id'] for group in result}) != len(result):
            self._fail()
        return result

    def _path(self, path):
        self._match(path, FIELD_PATH_RE)
        if path.count('.') >= MAX_FIELD_DEPTH:
            self._fail()
        return path

    def _color(self, value):
        return self._match(value, COLOR_RE).upper() if value else None

    def _section(self, section):
        elements = [self._element(element, section['type']) for element in section['elements']]
        # Objects never stick out of their section
        height = max(
            [self._number(section.get('height'))]
            + [element['y'] + element['height'] for element in elements],
        )
        result = {
            'type': section['type'],
            'height': self._number(height),
            'elements': elements,
            'hidden': self._expect(section.get('hidden', False), bool),
            'background': self._color(section.get('background')),
        }
        if section['type'] in GROUP_SECTIONS:
            result['group'] = section['group']
        if section['type'] not in ('page_header', 'page_footer'):
            # The height of these two must be the same on every page
            result.update({
                'suppress_blank': self._expect(section.get('suppress_blank', False), bool),
                'new_page_before': self._expect(section.get('new_page_before', False), bool),
                'new_page_after': self._expect(section.get('new_page_after', False), bool),
            })
        if section['type'] == 'detail':
            result['alternate_background'] = self._color(section.get('alternate_background'))
        return result

    def _element(self, element, section_type):
        self._expect(element, dict)
        element_type = self._choice(element.get('type'), ELEMENT_TYPES)
        element_id = self._match(element.get('id'), ELEMENT_ID_RE)
        if element_id in self.element_ids:
            self._fail()
        self.element_ids.add(element_id)
        result = {
            'id': element_id,
            'type': element_type,
            'x': self._number(element.get('x')),
            'y': self._number(element.get('y')),
            'width': self._number(element.get('width'), minimum=0.25),
            'height': self._number(element.get('height'), minimum=0.25),
            'style': self._style(element.get('style', {})),
        }
        if element_type == 'text':
            text = self._expect(element.get('text'), str)
            if len(text) > MAX_TEXT_LENGTH:
                raise ValidationError(self.env._("A text cannot have more than %s characters.", MAX_TEXT_LENGTH))
            result['text'] = text
        elif element_type == 'field':
            result['field'] = self._path(element.get('field'))
        elif element_type == 'summary':
            if section_type not in SUMMARY_SECTIONS:
                raise ValidationError(self.env._(
                    "Summaries can only be placed in the headers and footers of the groups and of the report.",
                ))
            result['field'] = self._path(element.get('field'))
            result['operation'] = self._choice(element.get('operation'), OPERATIONS)
        elif element_type == 'special':
            result['special'] = self._choice(element.get('special'), SPECIAL_FIELDS)
            if result['special'] == 'group_name' and section_type not in GROUP_SECTIONS:
                raise ValidationError(self.env._("The group name can only be placed in the sections of a group."))
        if element_type in ('text', 'field', 'summary') and section_type not in ('page_header', 'page_footer'):
            result['can_grow'] = self._expect(element.get('can_grow', False), bool)
        return result

    def _style(self, style):
        self._expect(style, dict)
        return {
            'font_size': self._number(style.get('font_size', 10), minimum=4, maximum=96),
            'bold': self._expect(style.get('bold', False), bool),
            'italic': self._expect(style.get('italic', False), bool),
            'underline': self._expect(style.get('underline', False), bool),
            'color': self._match(style.get('color', '#000000'), COLOR_RE).upper(),
            'align': self._choice(style.get('align', 'left'), ALIGNMENTS),
        }
