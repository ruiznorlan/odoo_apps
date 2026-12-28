# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Report definition: a versioned JSON document.

Every length is expressed in points (1/72 inch) from the top left corner of the
section. The definition comes from the browser, so it is never trusted:
:func:`normalize_definition` rebuilds it from the known keys only.
"""

import ast
import contextlib
import copy
import re
from datetime import date
from functools import partial

from odoo.exceptions import ValidationError
from odoo.tools.misc import get_lang

from .formats import DATE_FORMATS, DEFAULT_FORMAT, MAX_DECIMALS, NEGATIVE_FORMATS
from .formulas import MAX_FORMULA_LENGTH
from .references import escape_names, escape_text, parse_references

DEFINITION_VERSION = 5

PAGE_FORMATS = {
    'letter': (612.0, 792.0),
    'legal': (612.0, 1008.0),
    'a4': (595.28, 841.89),
    'a5': (419.53, 595.28),
}
ORIENTATIONS = ('portrait', 'landscape')
MARGINS = ('margin_top', 'margin_right', 'margin_bottom', 'margin_left')
ELEMENT_TYPES = ('text', 'field', 'summary', 'special', 'line', 'box', 'image', 'barcode', 'chart', 'crosstab', 'subreport')
# They summarize the records of their section on their own
PIVOT_TYPES = ('chart', 'crosstab')
BARCODE_SYMBOLOGIES = ('qr', 'code128', 'code39', 'ean13', 'ean8', 'upca', 'itf')
CHART_KINDS = ('bar', 'horizontal_bar', 'line', 'area', 'pie')
CHART_COLOR = '#257DE0'
IMAGE_SOURCES = ('file', 'field', 'company_logo')
GROUP_SECTIONS = ('group_header', 'group_footer')
SUMMARY_SECTIONS = (*GROUP_SECTIONS, 'report_header', 'report_footer')
OPERATIONS = ('sum', 'count', 'average', 'minimum', 'maximum')
INTERVALS = ('day', 'week', 'month', 'quarter', 'year')
DIRECTIONS = ('asc', 'desc')
# Without meaning outside of a page
PAGE_SPECIALS = {'page_number', 'page_count', 'page_n_of_m'}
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
MAX_PARAMETERS = 30
MAX_OPTIONS = 200
MAX_PARAMETER_TEXT = 1000
MAX_RULES = 30
MAX_RUNNING_TOTALS = 30
MAX_GROUPS_SHOWN = 10000
MAX_TABLE_ROWS = 2  # fields in the rows of a cross-tab
MAX_TABLE_VALUES = 3
MAX_LABEL_LENGTH = 200
MAX_LINKS = 5
MAX_ALERTS = 10
MAX_LANGUAGES = 100
MAX_COLUMNS = 10  # of the detail
MIN_COLUMN_WIDTH = 20

PARAMETER_TYPES = ('text', 'number', 'date', 'boolean', 'record')
RULE_OPERATORS = ('=', '!=', '<', '<=', '>', '>=', 'ilike', 'child_of')
RELATIVE_DATES = (
    'today', 'yesterday', 'tomorrow',
    *(
        f'{previous}{interval}_{limit}'
        for interval in ('week', 'month', 'quarter', 'year') for previous in ('', 'previous_') for limit in ('start', 'end')
    ),
)

ELEMENT_CONDITIONS = ('hidden', 'color', 'background', 'border_color', 'bold', 'italic', 'underline')
SECTION_CONDITIONS = ('hidden', 'background', 'new_page_before', 'new_page_after')

COLOR_RE = re.compile(r'#[0-9a-fA-F]{6}')
FIELD_PATH_RE = re.compile(r'\w+(\.\w+)*', re.ASCII)
ELEMENT_ID_RE = re.compile(r'\w{1,64}', re.ASCII)
FORMULA_NAME_RE = re.compile(r'[A-Za-z]\w{0,63}', re.ASCII)
# What is printed as a field, by its first character
NAME_RES = {
    '@': FORMULA_NAME_RE,
    '#': FORMULA_NAME_RE,
    '?': re.compile(r'[A-Za-z]\w{0,63}(\.(from|to))?', re.ASCII),
}
PREFIXES = tuple(NAME_RES)
RECORD_TARGET = ':record_id'  # of the query of a subreport
LANGUAGE_RE = re.compile(r'[a-z]{2,3}(_[A-Za-z0-9]{1,20}){0,2}(@[A-Za-z]{1,20})?', re.ASCII)
MODEL_NAME_RE = re.compile(r'[a-z0-9_]+(\.[a-z0-9_]+)*', re.ASCII)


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
    texts = [alert['message'] for alert in definition['alerts']]
    for section in definition['sections']:
        for element in section['elements']:
            if element['type'] == 'field':
                paths.append(element['field'])
            elif element['type'] == 'subreport':
                paths.extend(link['value'] for link in element['links'])
            if 'text' in element:
                texts.append(element['text'])
    paths += [name for text in texts for is_special, name in parse_references(text) if not is_special]
    return list(dict.fromkeys(paths))


def subreport_elements(definition):
    """ Return the objects that print, or open, another report. """
    return [
        element for section in definition['sections'] for element in section['elements'] if element['type'] == 'subreport'
    ]


def detail_width(definition):
    """ Return the width of each column of the detail. """
    page = definition['page']
    width = page_size(page)[0] - page['margin_left'] - page['margin_right']
    return round((width - page['column_gap'] * (page['columns'] - 1)) / page['columns'], 2)


def pivot_elements(definition):
    """ Return the charts and the cross-tabs. """
    return [
        element for section in definition['sections'] for element in section['elements'] if element['type'] in PIVOT_TYPES
    ]


def pivot_groups(element):
    """ Return what a chart or a cross-tab groups by: the rows and the column, that can be ``None``.

    They are as the groups of a report, for :class:`Grouping`.
    """
    rows, column = ([element['category']], element['series']) if element['type'] == 'chart' else (element['rows'], element['column'])
    options = {'sort': None, 'limit': None, 'others': False, 'hierarchical': False}
    return [{**options, **row} for row in rows], {**options, **column} if column else None


def pivot_specs(element):
    """ Return the ``(field path, operation)`` of the values of a chart or a cross-tab. """
    values = [element['value']] if element['type'] == 'chart' else element['values']
    return list(dict.fromkeys((value['field'], value['operation']) for value in values))


def pivot_paths(definition):
    """ Return the distinct fields of the charts and the cross-tabs. """
    paths = []
    for element in pivot_elements(definition):
        rows, column = pivot_groups(element)
        paths += [group['field'] for group in (*rows, *([column] if column else []))]
        paths += [path for path, _operation in pivot_specs(element)]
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
    """ Return the distinct ``(field path, operation)`` of the summaries, and of the ones that sort the groups. """
    return list(dict.fromkeys([
        *(
            (element['field'], element['operation'])
            for section in definition['sections']
            for element in section['elements']
            if element['type'] == 'summary'
        ),
        *((group['sort']['field'], group['sort']['operation']) for group in definition['groups'] if group['sort']),
    ]))


def get_sql_names(parameter):
    """ Return the names of a parameter in a query, without the colon. """
    name = f"p_{parameter['name']}"
    return [f'{name}_from', f'{name}_to'] if parameter['range'] else [name]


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
            definition['sections'] = [_replace_texts(section, partial(escape_names, prefixes='@')) for section in definition['sections']]
    if isinstance(definition, dict) and definition.get('version') == 4:
        # 5: parameters, rules, running totals and more options of the groups, all of them optional
        definition = {**definition, 'version': 5}
        if isinstance(definition.get('sections'), list):
            definition['sections'] = [_replace_texts(section, partial(escape_names, prefixes='#?')) for section in definition['sections']]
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


def iter_texts(definition):
    """ Yield ``(container, key, max_length)`` of each text of a normalized definition that can be translated. """
    for parameter in definition['parameters']:
        yield parameter, 'label', MAX_PARAMETER_TEXT
        for option in parameter['options']:
            yield option, 'label', MAX_PARAMETER_TEXT
    for alert in definition['alerts']:
        yield alert, 'name', MAX_PARAMETER_TEXT
        yield alert, 'message', MAX_PARAMETER_TEXT
    for section in definition['sections']:
        for element in section['elements']:
            match element['type']:
                case 'text' | 'subreport':
                    yield element, 'text', MAX_TEXT_LENGTH
                case 'chart':
                    yield element, 'title', MAX_LABEL_LENGTH
                case 'crosstab':
                    for item in [*element['rows'], *element['values']]:
                        yield item, 'label', MAX_LABEL_LENGTH


def get_language(code):
    """ Return the language of a code as ``es_CR`` or ``sr@latin``, without its country. """
    return re.split(r'[_@]', code)[0]


def translate_definition(definition, lang):
    """ Return a normalized definition with its texts in a language, if it has their translations.

    Without the ones of the country of the language, those of another country are used,
    unless the report itself is written in that language.
    """
    translations = definition['translations']
    if lang not in translations:
        language = get_language(lang)
        lang = None if language == get_language(definition['lang']) else next(
            (code for code in translations if get_language(code) == language), None,
        )
    if not (texts := translations.get(lang)):
        return definition
    definition = copy.deepcopy(definition)
    for item, key, _max_length in iter_texts(definition):
        item[key] = texts.get(item[key], item[key])
    return definition


def normalize_definition(env, definition):
    """ Return a clean copy of ``definition``.

    :raise ValidationError: if it is not a valid report definition
    """
    return _Normalizer(env).normalize(definition)


class _Normalizer:
    def __init__(self, env):
        self.env = env
        self.element_ids = set()
        self.group_ids = []

    def normalize(self, definition):
        definition = upgrade_definition(definition)
        self._expect(definition, dict)
        if definition.get('version') != DEFINITION_VERSION:
            raise ValidationError(self.env._("This report was saved with an unsupported format version."))
        page = self._page(definition.get('page'))
        parameters = self._parameters(definition.get('parameters', []))
        data = self._data(definition.get('data', {}), parameters)
        formulas = self._formulas(definition.get('formulas', []))
        groups = self._groups(definition.get('groups', []))
        self.group_ids = [group['id'] for group in groups]
        running_totals = self._running_totals(definition.get('running_totals', []))
        sections = self._expect(definition.get('sections'), list)
        keys = [(self._expect(section, dict).get('type'), section.get('group')) for section in sections]
        if keys != section_keys(groups):
            self._fail()
        if sum(len(self._expect(section.get('elements'), list)) for section in sections) > MAX_ELEMENTS:
            raise ValidationError(self.env._("A report cannot have more than %s objects.", MAX_ELEMENTS))
        if page['columns'] > 1 and any(
            element.get('type') == 'subreport' and not element.get('on_demand')
            for section in sections if section['type'] == 'detail' for element in section['elements'] if isinstance(element, dict)
        ):
            raise ValidationError(self.env._("A detail with several columns cannot contain subreports."))
        result = {
            'version': DEFINITION_VERSION,
            'page': page,
            'parameters': parameters,
            'data': data,
            'formulas': formulas,
            'running_totals': running_totals,
            'groups': groups,
            'alerts': self._alerts(definition.get('alerts', [])),
            'sections': [self._section(section) for section in sections],
        }
        # The one in which its texts are written
        result['lang'] = self._match(definition.get('lang') or get_lang(self.env).code, LANGUAGE_RE)
        result['translations'] = self._translations(definition.get('translations', {}), result)
        return result

    def _translations(self, translations, definition):
        """ Return ``{language: {text: translation}}``, only of the texts that the report has. """
        if len(self._expect(translations, dict)) > MAX_LANGUAGES:
            self._fail()
        max_lengths = {}
        for item, key, max_length in iter_texts(definition):
            max_lengths[item[key]] = min(max_length, max_lengths.get(item[key], max_length))
        result = {}
        for lang, texts in sorted(translations.items()):
            self._match(lang, LANGUAGE_RE)
            clean = {}
            for text, translation in self._expect(texts, dict).items():
                if text not in max_lengths or not self._expect(translation, str).strip():
                    continue
                if len(translation) > max_lengths[text]:
                    raise ValidationError(self.env._("The translation of “%s” is too long.", text))
                # The ones of the original are already checked
                if not set(parse_references(translation)) <= set(parse_references(text)):
                    raise ValidationError(self.env._("The translation of “%s” uses a field that the original text does not have.", text))
                clean[text] = translation
            if clean:
                result[lang] = clean
        return result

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
        # The detail goes several times across the page
        columns = page.get('columns', 1)
        if type(columns) is not int or not 1 <= columns <= MAX_COLUMNS:
            self._fail()
        result.update({'columns': columns, 'column_gap': self._number(page.get('column_gap', 0))})
        if columns > 1 and detail_width({'page': result}) < MIN_COLUMN_WIDTH:
            raise ValidationError(self.env._("The columns of the detail are too narrow."))
        return result

    def _data(self, data, parameters):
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
            'rules': self._rules(data.get('rules', []), parameters),
        }

    def _rules(self, rules, parameters):
        """ Return the conditions of the filter that depend on a parameter. """
        if len(self._expect(rules, list)) > MAX_RULES:
            self._fail()
        parameters = {parameter['name']: parameter for parameter in parameters}
        result = []
        for rule in rules:
            parameter = parameters[self._choice(self._expect(rule, dict).get('parameter'), parameters)]
            operators = ['=']
            if not parameter['range']:
                operators.append('!=')
                if parameter['type'] == 'record':
                    operators.append('child_of')
                elif not parameter['multiple'] and parameter['type'] in ('number', 'date'):
                    operators += ['<', '<=', '>', '>=']
                elif not parameter['multiple'] and parameter['type'] == 'text':
                    operators.append('ilike')
            result.append({
                'field': self._path(rule.get('field')),
                'operator': self._choice(rule.get('operator', '='), operators),
                'parameter': rule['parameter'],
            })
        return result

    def _label(self, value):
        if not (value := self._expect(value, str).strip()) or len(value) > MAX_PARAMETER_TEXT:
            self._fail()
        return value

    def _parameters(self, parameters):
        if len(self._expect(parameters, list)) > MAX_PARAMETERS:
            raise ValidationError(self.env._("A report cannot have more than %s parameters.", MAX_PARAMETERS))
        result = []
        for parameter in parameters:
            result.append(self._parameter(self._expect(parameter, dict), result))
        names = [name for parameter in result for name in get_sql_names(parameter)]
        if len({parameter['name'] for parameter in result}) != len(result) or len(set(names)) != len(names):
            raise ValidationError(self.env._("Two parameters have the same name."))
        return result

    def _parameter(self, parameter, previous):
        """ Return a clean parameter.

        :param list previous: the ones before it, that it can depend on
        """
        parameter_type = self._choice(parameter.get('type'), PARAMETER_TYPES)
        name = self._match(parameter.get('name'), FORMULA_NAME_RE)
        options = self._expect(parameter.get('options', []), list)
        if len(options) > MAX_OPTIONS or (options and parameter_type in ('boolean', 'record')):
            self._fail()
        result = {
            'name': name,
            'label': self._label(parameter.get('label') or name),
            'type': parameter_type,
            'required': self._expect(parameter.get('required', False), bool),
            'multiple': self._expect(parameter.get('multiple', False), bool) and parameter_type != 'boolean',
            'range': self._expect(parameter.get('range', False), bool) and parameter_type in ('number', 'date'),
            'options': [{
                'value': self._parameter_value(parameter_type, self._expect(option, dict).get('value')),
                'label': self._label(option.get('label') or str(option.get('value'))),
            } for option in options],
            'model': '', 'domain': '[]', 'parent': '', 'parent_field': '',
        }
        if result['range'] and (result['multiple'] or options):
            raise ValidationError(self.env._("The parameter “%s” cannot be a range and also a list.", result['label']))
        if parameter_type == 'record':
            domain = self._expect(parameter.get('domain') or '[]', str)
            parse_domain(self.env, domain)
            result.update({'model': self._match(parameter.get('model'), MODEL_NAME_RE), 'domain': domain})
            if parameter.get('parent'):
                parents = [item['name'] for item in previous if item['type'] == 'record']
                if parameter['parent'] not in parents:
                    raise ValidationError(self.env._(
                        "“%s” must go after the parameter that it depends on.", result['label'],
                    ))
                result.update({
                    'parent': parameter['parent'], 'parent_field': self._match(parameter.get('parent_field'), ELEMENT_ID_RE),
                })
        default = parameter.get('default')
        if result['range']:
            default = self._expect({} if default is None else default, dict)
            result['default'] = {
                end: self._parameter_value(parameter_type, default.get(end), can_be_empty=True) for end in ('from', 'to')
            }
        elif result['multiple']:
            default = self._expect([] if default is None else default, list)
            if len(default) > MAX_OPTIONS:
                self._fail()
            result['default'] = [self._parameter_value(parameter_type, item) for item in default]
        else:
            result['default'] = self._parameter_value(parameter_type, default, can_be_empty=True)
        return result

    def _parameter_value(self, parameter_type, value, can_be_empty=False):
        if value in (None, ''):
            if not can_be_empty:
                self._fail()
            return None
        match parameter_type:
            case 'text':
                if len(self._expect(value, str)) > MAX_PARAMETER_TEXT:
                    self._fail()
            case 'boolean':
                self._expect(value, bool)
            case 'number':
                # Also false for NaN
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) <= 1e15:
                    self._fail()
            case 'record':
                if type(value) is not int or not 0 < value < 2**31:
                    self._fail()
            case 'date':
                if self._expect(value, str) not in RELATIVE_DATES:
                    try:
                        value = date.fromisoformat(value).isoformat()
                    except ValueError:
                        self._fail()
        return value

    def _running_totals(self, running_totals):
        if len(self._expect(running_totals, list)) > MAX_RUNNING_TOTALS:
            raise ValidationError(self.env._("A report cannot have more than %s running totals.", MAX_RUNNING_TOTALS))
        result = [{
            'name': self._match(self._expect(total, dict).get('name'), FORMULA_NAME_RE),
            'field': self._path(total.get('field'), '@'),
            'operation': self._choice(total.get('operation'), OPERATIONS),
            # Group where it starts again, none if it never does
            'reset': self._choice(total['reset'], self.group_ids) if total.get('reset') else None,
            'condition': self._formula(total.get('condition') or ''),
        } for total in running_totals]
        if len({total['name'] for total in result}) != len(result):
            raise ValidationError(self.env._("Two running totals have the same name."))
        return result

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

    def _alerts(self, alerts):
        """ Return what is told to whoever opens the report, if a record meets a condition. """
        if len(self._expect(alerts, list)) > MAX_ALERTS:
            raise ValidationError(self.env._("A report cannot have more than %s alerts.", MAX_ALERTS))
        result = []
        for alert in alerts:
            result.append({
                'name': self._label(self._expect(alert, dict).get('name')),
                'condition': self._formula(alert.get('condition')),
                'message': self._label(alert.get('message')),
            })
            for is_special, name in parse_references(result[-1]['message']):
                if not is_special:
                    self._path(name, PREFIXES)
                elif self._special(name, 'detail') in PAGE_SPECIALS:
                    raise ValidationError(self.env._("The message of an alert cannot have the number of the page."))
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
            'field': self._path(group.get('field'), '@'),
            'interval': self._choice(group['interval'], INTERVALS) if group.get('interval') else None,
            'direction': self._choice(group.get('direction', 'asc'), DIRECTIONS),
            'keep_together': self._expect(group.get('keep_together', False), bool),
            'repeat_header': self._expect(group.get('repeat_header', False), bool),
            # Summary that sorts the groups, instead of their name
            'sort': {
                'field': self._path(self._expect(group['sort'], dict).get('field'), '@'),
                'operation': self._choice(group['sort'].get('operation'), OPERATIONS),
            } if group.get('sort') else None,
            'limit': self._limit(group.get('limit')),
            'others': self._expect(group.get('others', False), bool),
            'hierarchical': self._expect(group.get('hierarchical', False), bool),
        } for group in groups]
        if any(group['hierarchical'] and group['limit'] for group in result):
            raise ValidationError(self.env._("A hierarchical group must show all of its values."))
        if len({group['id'] for group in result}) != len(result):
            self._fail()
        return result

    def _limit(self, value):
        if value is not None and (type(value) is not int or not 0 < value <= MAX_GROUPS_SHOWN):
            self._fail()
        return value

    def _path(self, path, prefixes=''):
        """ Return the path of a field, or a name with one of the prefixes. """
        if isinstance(path, str) and path and path[0] in prefixes:
            self._match(path[1:], NAME_RES[path[0]])
            return path
        self._match(path, FIELD_PATH_RE)
        if path.count('.') >= MAX_FIELD_DEPTH:
            self._fail()
        return path

    def _color(self, value):
        return self._match(value, COLOR_RE).upper() if value else None

    def _section(self, section):
        elements = [self._element(element, section['type'], section.get('group')) for element in section['elements']]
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

    def _element(self, element, section_type, group_id=None):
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
        if element_type == 'subreport':
            result.update(self._subreport(element, section_type))
        if element_type in ('text', 'barcode', 'subreport'):
            text = self._expect(element.get('text', '' if element_type == 'subreport' else None), str)
            if len(text) > MAX_TEXT_LENGTH:
                raise ValidationError(self.env._("A text cannot have more than %s characters.", MAX_TEXT_LENGTH))
            result['text'] = text
            for is_special, name in parse_references(text):
                if is_special:
                    self._special(name, section_type)
                else:
                    self._path(name, PREFIXES)
        elif element_type == 'field':
            result['field'] = self._path(element.get('field'), PREFIXES)
        elif element_type == 'summary':
            if section_type not in SUMMARY_SECTIONS:
                raise ValidationError(self.env._(
                    "Summaries can only be placed in the headers and footers of the groups and of the report.",
                ))
            result['field'] = self._path(element.get('field'), '@')
            result['operation'] = self._choice(element.get('operation'), OPERATIONS)
            if percent_of := element.get('percent_of'):
                result['percent_of'] = self._percent_of(percent_of, result['operation'], group_id)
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
        elif element_type in PIVOT_TYPES:
            if section_type not in SUMMARY_SECTIONS:
                raise ValidationError(self.env._(
                    "Charts and cross-tabs can only be placed in the headers and footers of the groups and of the report.",
                ))
            result.update(self._chart(element) if element_type == 'chart' else self._crosstab(element))
        if element_type == 'barcode':
            result['symbology'] = self._choice(element.get('symbology', 'code128'), BARCODE_SYMBOLOGIES)
            result['show_text'] = self._expect(element.get('show_text', True), bool)
        if element_type in ('field', 'summary') or result.get('special') == 'print_date':
            result['format'] = self._format(element.get('format', {}))
        if element_type in ('text', 'field', 'summary') and section_type not in ('page_header', 'page_footer'):
            result['can_grow'] = self._expect(element.get('can_grow', False), bool)
        return result

    def _subreport(self, element, section_type):
        if section_type in ('page_header', 'page_footer'):
            raise ValidationError(self.env._("A subreport cannot be placed in the header nor the footer of the page."))
        report_id = element.get('report_id')
        if report_id is not None and (type(report_id) is not int or not 0 < report_id < 2**31):
            self._fail()
        links = self._expect(element.get('links', []), list)
        if len(links) > MAX_LINKS:
            self._fail()
        result = {
            'report_id': report_id,
            'links': [{
                # A field or a parameter of the subreport, or the document of its query
                'target': self._link_target(self._expect(link, dict).get('target')),
                'value': self._path(link.get('value'), '@'),
            } for link in links],
            # Only its text is printed. It is opened with a click
            'on_demand': self._expect(element.get('on_demand', False), bool),
        }
        if len({link['target'] for link in result['links']}) != len(links):
            raise ValidationError(self.env._("A field of a subreport can only be linked once."))
        return result

    def _link_target(self, target):
        return target if target == RECORD_TARGET else self._path(target, '?')

    def _dimension(self, dimension):
        """ Return what a chart or a cross-tab groups by. """
        return {
            'field': self._path(self._expect(dimension, dict).get('field'), '@'),
            'interval': self._choice(dimension['interval'], INTERVALS) if dimension.get('interval') else None,
            'direction': self._choice(dimension.get('direction', 'asc'), DIRECTIONS),
        }

    def _title(self, value):
        if len(self._expect(value, str)) > MAX_LABEL_LENGTH:
            raise ValidationError(self.env._("A title cannot have more than %s characters.", MAX_LABEL_LENGTH))
        return value.strip()

    def _chart(self, element):
        value = self._expect(element.get('value'), dict)
        kind = self._choice(element.get('kind', 'bar'), CHART_KINDS)
        category = self._dimension(element.get('category'))
        return {
            'kind': kind,
            'category': {
                **category,
                # By the value, instead of the name
                'sort': {
                    'field': self._path(value.get('field'), '@'),
                    'operation': self._choice(value.get('operation'), OPERATIONS),
                } if element['category'].get('sort') else None,
                'limit': self._limit(element['category'].get('limit')),
                'others': self._expect(element['category'].get('others', False), bool),
            },
            'series': self._dimension(element['series']) if element.get('series') and kind != 'pie' else None,
            'value': {
                'field': self._path(value.get('field'), '@'),
                'operation': self._choice(value.get('operation'), OPERATIONS),
            },
            'title': self._title(element.get('title', '')),
            'stacked': self._expect(element.get('stacked', False), bool),
            'legend': self._expect(element.get('legend', True), bool),
            'show_values': self._expect(element.get('show_values', False), bool),
            # The one of the only series
            'chart_color': self._match(element.get('chart_color', CHART_COLOR), COLOR_RE).upper(),
            'format': self._format(element.get('format', {})),
        }

    def _crosstab(self, element):
        rows, values = self._expect(element.get('rows'), list), self._expect(element.get('values'), list)
        if not 0 < len(rows) <= MAX_TABLE_ROWS or not 0 < len(values) <= MAX_TABLE_VALUES:
            self._fail()
        return {
            'rows': [{**self._dimension(row), 'label': self._title(row.get('label', ''))} for row in rows],
            'column': self._dimension(element['column']) if element.get('column') else None,
            'values': [{
                'field': self._path(self._expect(value, dict).get('field'), '@'),
                'operation': self._choice(value.get('operation'), OPERATIONS),
                'label': self._title(value.get('label', '')),
                'format': self._format(value.get('format', {})),
            } for value in values],
            'row_totals': self._expect(element.get('row_totals', True), bool),
            'column_totals': self._expect(element.get('column_totals', True), bool),
            # Automatic by default
            **{
                name: None if element.get(name) is None else self._number(element[name], minimum=10)
                for name in ('label_width', 'column_width')
            },
            'header_background': self._color(element.get('header_background')),
        }

    def _percent_of(self, value, operation, group_id):
        """ Return what is the 100 % of a summary: ``report``, or the id of a group that contains its own. """
        containers = self.group_ids[:self.group_ids.index(group_id)] if group_id else []
        if operation not in ('sum', 'count') or (value != 'report' and value not in containers):
            raise ValidationError(self.env._("A percentage needs a sum or a count, and a group that contains the one of its section."))
        return value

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
