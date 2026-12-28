# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Report definition: a versioned JSON document.

Every length is expressed in points (1/72 inch) from the top left corner of the
section. The definition comes from the browser, so it is never trusted:
:func:`normalize_definition` rebuilds it from the known keys only.
"""

import math
import re

from odoo.exceptions import ValidationError

DEFINITION_VERSION = 1

PAGE_FORMATS = {
    'letter': (612.0, 792.0),
    'legal': (612.0, 1008.0),
    'a4': (595.28, 841.89),
    'a5': (419.53, 595.28),
}
ORIENTATIONS = ('portrait', 'landscape')
MARGINS = ('margin_top', 'margin_right', 'margin_bottom', 'margin_left')
# In printing order
SECTION_TYPES = ('report_header', 'page_header', 'detail', 'report_footer', 'page_footer')
ELEMENT_TYPES = ('text', 'field', 'special', 'line')
SPECIAL_FIELDS = (
    'page_number', 'page_count', 'page_n_of_m', 'record_number', 'record_count',
    'print_date', 'print_time', 'report_name', 'company_name', 'user_name',
)
ALIGNMENTS = ('left', 'center', 'right')

MAX_ELEMENTS = 500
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


def field_paths(definition):
    """ Return the distinct field paths used by the report, in order. """
    return list(dict.fromkeys(
        element['field']
        for section in definition['sections']
        for element in section['elements']
        if element['type'] == 'field'
    ))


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
        self._expect(definition, dict)
        if definition.get('version') != DEFINITION_VERSION:
            raise ValidationError(self.env._("This report was saved with an unsupported format version."))
        page = self._page(definition.get('page'))
        sections = self._expect(definition.get('sections'), list)
        if [self._expect(section, dict).get('type') for section in sections] != list(SECTION_TYPES):
            self._fail()
        if sum(len(self._expect(section.get('elements'), list)) for section in sections) > MAX_ELEMENTS:
            raise ValidationError(self.env._("A report cannot have more than %s objects.", MAX_ELEMENTS))
        return {
            'version': DEFINITION_VERSION,
            'page': page,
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

    def _section(self, section):
        elements = [self._element(element) for element in section['elements']]
        # Objects never stick out of their section
        height = max(
            [self._number(section.get('height'))]
            + [element['y'] + element['height'] for element in elements],
        )
        return {'type': section['type'], 'height': self._number(height), 'elements': elements}

    def _element(self, element):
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
            path = self._match(element.get('field'), FIELD_PATH_RE)
            if path.count('.') >= MAX_FIELD_DEPTH:
                self._fail()
            result['field'] = path
        elif element_type == 'special':
            result['special'] = self._choice(element.get('special'), SPECIAL_FIELDS)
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
