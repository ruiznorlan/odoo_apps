# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Report definition: a versioned JSON document.

Every length is expressed in points (1/72 inch) from the top left corner of the
section. The definition comes from the browser, so it is never trusted:
:func:`normalize_definition` rebuilds it from the known keys only.
"""

import ast
import contextlib
import re

from odoo.exceptions import ValidationError

from .formats import DATE_FORMATS, DEFAULT_FORMAT, MAX_DECIMALS, NEGATIVE_FORMATS
from .formulas import MAX_FORMULA_LENGTH
from .references import escape_formulas, escape_text, parse_references

DEFINITION_VERSION = 4

PAGE_FORMATS = {
    'letter': (612.0, 792.0),
    'legal': (612.0, 1008.0),
    'a4': (595.28, 841.89),
    'a5': (419.53, 595.28),
}
ORIENTATIONS = ('portrait', 'landscape')
MARGINS = ('margin_top', 'margin_right', 'margin_bottom', 'margin_left')
ELEMENT_TYPES = ('text', 'field', 'summary', 'special', 'line', 'box', 'image')
IMAGE_SOURCES = ('file', 'field', 'company_logo')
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
MAX_BORDER = 10
MAX_FORMULAS = 100

ELEMENT_CONDITIONS = ('hidden', 'color', 'background', 'border_color', 'bold', 'italic', 'underline')
SECTION_CONDITIONS = ('hidden', 'background', 'new_page_before', 'new_page_after')

COLOR_RE = re.compile(r'#[0-9a-fA-F]{6}')
FIELD_PATH_RE = re.compile(r'\w+(\.\w+)*', re.ASCII)
ELEMENT_ID_RE = re.compile(r'\w{1,64}', re.ASCII)
FORMULA_NAME_RE = re.compile(r'[A-Za-z]\w{0,63}', re.ASCII)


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
    """ Return the distinct field paths printed as text, in order. """
    paths = []
    for section in definition['sections']:
        for element in section['elements']:
            if element['type'] == 'field':
                paths.append(element['field'])
            elif element['type'] == 'text':
                paths.extend(name for is_special, name in parse_references(element['text']) if not is_special)
    return list(dict.fromkeys(paths))


def image_paths(definition):
    """ Return the distinct field paths printed as images, in order. """
    return list(dict.fromkeys(
        element['field']
        for section in definition['sections']
        for element in section['elements']
        if element['type'] == 'image' and element['source'] == 'field'
    ))


def attachment_ids(definition):
    """ Return the ids of the uploaded images. """
    return list(dict.fromkeys(
        element['attachment_id']
        for section in definition['sections']
        for element in section['elements']
        if element['type'] == 'image' and element.get('attachment_id')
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
    if isinstance(definition, dict) and definition.get('version') in (1, 2):
        # 2: filter, order, groups and options of the sections. All of them are optional.
        # 3: the braces of a text enclose a field
        definition = {**definition, 'version': 3}
        if isinstance(definition.get('sections'), list):
            definition['sections'] = [_replace_texts(section, escape_text) for section in definition['sections']]
    if isinstance(definition, dict) and definition.get('version') == 3:
        # 4: formulas and conditions, both optional. {@name} becomes a reference
        definition = {**definition, 'version': 4}
        if isinstance(definition.get('sections'), list):
            definition['sections'] = [_replace_texts(section, escape_formulas) for section in definition['sections']]
    return definition


def _replace_texts(section, function):
    if not isinstance(section, dict) or not isinstance(section.get('elements'), list):
        return section
    return {**section, 'elements': [
        {**element, 'text': function(element['text'])}
        if isinstance(element, dict) and element.get('type') == 'text' and isinstance(element.get('text'), str)
        else element
        for element in section['elements']
    ]}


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
        formulas = self._formulas(definition.get('formulas', []))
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
            'formulas': formulas,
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
        # Also false for NaN
        if not minimum <= value <= maximum:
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

    def _formulas(self, formulas):
        if len(self._expect(formulas, list)) > MAX_FORMULAS:
            raise ValidationError(self.env._("A report cannot have more than %s formulas.", MAX_FORMULAS))
        result = [{
            'name': self._match(self._expect(formula, dict).get('name'), FORMULA_NAME_RE),
            'text': self._formula(formula.get('text')),
        } for formula in formulas]
        if len({formula['name'] for formula in result}) != len(result):
            raise ValidationError(self.env._("Two formulas have the same name."))
        return result

    def _formula(self, text):
        if len(self._expect(text, str)) > MAX_FORMULA_LENGTH:
            raise ValidationError(self.env._("The formula is too long."))
        return text

    def _conditions(self, conditions, names):
        """ Return the formulas that change the properties of an object or a section. """
        self._expect(conditions, dict)
        return {
            self._choice(name, names): self._formula(text)
            for name, text in sorted(conditions.items()) if text
        }

    def _groups(self, groups):
        self._expect(groups, list)
        if len(groups) > MAX_GROUPS:
            raise ValidationError(self.env._("A report cannot have more than %s groups.", MAX_GROUPS))
        result = [{
            'id': self._match(self._expect(group, dict).get('id'), ELEMENT_ID_RE),
            'field': self._path(group.get('field'), can_be_formula=True),
            'interval': self._choice(group['interval'], INTERVALS) if group.get('interval') else None,
            'direction': self._choice(group.get('direction', 'asc'), DIRECTIONS),
            'keep_together': self._expect(group.get('keep_together', False), bool),
            'repeat_header': self._expect(group.get('repeat_header', False), bool),
        } for group in groups]
        if len({group['id'] for group in result}) != len(result):
            self._fail()
        return result

    def _path(self, path, can_be_formula=False):
        if can_be_formula and isinstance(path, str) and path.startswith('@'):
            self._match(path[1:], FORMULA_NAME_RE)
            return path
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
        if conditions := self._conditions(section.get('conditions', {}), SECTION_CONDITIONS):
            result['conditions'] = conditions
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
        if conditions := self._conditions(element.get('conditions', {}), ELEMENT_CONDITIONS):
            result['conditions'] = conditions
        if element_type == 'text':
            text = self._expect(element.get('text'), str)
            if len(text) > MAX_TEXT_LENGTH:
                raise ValidationError(self.env._("A text cannot have more than %s characters.", MAX_TEXT_LENGTH))
            result['text'] = text
            for is_special, name in parse_references(text):
                if is_special:
                    self._special(name, section_type)
                else:
                    self._path(name, can_be_formula=True)
        elif element_type == 'field':
            result['field'] = self._path(element.get('field'), can_be_formula=True)
        elif element_type == 'summary':
            if section_type not in SUMMARY_SECTIONS:
                raise ValidationError(self.env._(
                    "Summaries can only be placed in the headers and footers of the groups and of the report.",
                ))
            result['field'] = self._path(element.get('field'), can_be_formula=True)
            result['operation'] = self._choice(element.get('operation'), OPERATIONS)
        elif element_type == 'special':
            result['special'] = self._special(element.get('special'), section_type)
        elif element_type == 'image':
            result['source'] = self._choice(element.get('source'), IMAGE_SOURCES)
            if result['source'] == 'field':
                result['field'] = self._path(element.get('field'))
            elif result['source'] == 'file':
                attachment_id = element.get('attachment_id')
                if attachment_id is not None and (type(attachment_id) is not int or not 0 < attachment_id < 2**31):
                    self._fail()
                result['attachment_id'] = attachment_id
        if element_type in ('field', 'summary') or result.get('special') == 'print_date':
            result['format'] = self._format(element.get('format', {}))
        if element_type in ('text', 'field', 'summary') and section_type not in ('page_header', 'page_footer'):
            result['can_grow'] = self._expect(element.get('can_grow', False), bool)
        return result

    def _special(self, name, section_type):
        if not isinstance(name, str) or name not in SPECIAL_FIELDS:
            raise ValidationError(self.env._("There is no special field called “%s”.", name))
        if name == 'group_name' and section_type not in GROUP_SECTIONS:
            raise ValidationError(self.env._("The group name can only be placed in the sections of a group."))
        return name

    def _format(self, options):
        """ Return the options that are not the default ones. """
        self._expect(options, dict)
        options = {**DEFAULT_FORMAT, **options}
        decimals = options['decimals']
        if decimals is not None and (type(decimals) is not int or not 0 <= decimals <= MAX_DECIMALS):
            self._fail()
        result = {
            'decimals': decimals,
            'negative': self._choice(options['negative'], NEGATIVE_FORMATS),
            'date': self._choice(options['date'], DATE_FORMATS) if options['date'] else None,
            **{
                name: self._expect(options[name], bool)
                for name in ('thousands', 'symbol', 'negative_red', 'zero_blank', 'time')
            },
        }
        return {name: value for name, value in result.items() if value != DEFAULT_FORMAT[name]}

    def _style(self, style):
        self._expect(style, dict)
        return {
            'font_size': self._number(style.get('font_size', 10), minimum=4, maximum=96),
            'bold': self._expect(style.get('bold', False), bool),
            'italic': self._expect(style.get('italic', False), bool),
            'underline': self._expect(style.get('underline', False), bool),
            'color': self._match(style.get('color', '#000000'), COLOR_RE).upper(),
            'align': self._choice(style.get('align', 'left'), ALIGNMENTS),
            'background': self._color(style.get('background')),
            'border_width': self._number(style.get('border_width', 0), maximum=MAX_BORDER),
            'border_color': self._match(style.get('border_color', '#000000'), COLOR_RE).upper(),
        }
