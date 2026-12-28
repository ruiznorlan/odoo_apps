# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Values that are asked for when a report is opened.

They come from the browser: each one must have the type of its parameter and, if this
has a list, be in it. Records are searched for as the user, so nobody can print the name
of one that they cannot read.
"""

import math
from datetime import UTC, date, datetime, time, timedelta

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.date_utils import end_of, start_of

from .datasource import DATE_TYPES, NUMERIC_TYPES, has_hierarchy, resolve_path
from .definition import MAX_PARAMETER_TEXT, RELATIVE_DATES, get_sql_names, parse_domain

MAX_VALUES = 1000
FIELD_TYPES = {'text': 'char', 'number': 'float', 'date': 'date', 'boolean': 'boolean', 'record': 'char'}
SQL_TYPES = {'text': 'text', 'number': 'numeric', 'date': 'date', 'boolean': 'boolean', 'record': 'integer'}
# Types of the fields that each parameter can filter
FILTERED_TYPES = {
    'text': {'char', 'text', 'selection'},
    'number': NUMERIC_TYPES,
    'date': DATE_TYPES,
    'boolean': {'boolean'},
    'record': {'many2one'},
}


def get_field_type(parameters, path):
    """ Return the type of ``name``, ``name.from`` or ``name.to`` as a field, or ``None``.

    :param dict parameters: ``{name: parameter}``
    """
    name, _dot, end = path.partition('.')
    parameter = parameters.get(name)
    if not parameter or (end and not parameter['range']):
        return None
    if parameter['multiple'] or (parameter['range'] and not end):
        return 'char'
    return FIELD_TYPES[parameter['type']]


def resolve_date(value, today):
    """ Return the date written as ``2026-01-31`` or as one of ``RELATIVE_DATES``. """
    if value not in RELATIVE_DATES:
        return date.fromisoformat(value)
    if value in ('today', 'yesterday', 'tomorrow'):
        return today + timedelta(days=('yesterday', 'today', 'tomorrow').index(value) - 1)
    moment, limit = value.rsplit('_', 1)
    is_previous = moment.startswith('previous_')
    interval = moment.removeprefix('previous_')
    if is_previous:
        today -= relativedelta(**({'months': 3} if interval == 'quarter' else {f'{interval}s': 1}))
    return start_of(today, interval) if limit == 'start' else end_of(today, interval)


class ParameterSet:
    """ The parameters of a normalized definition, with the values of one execution.

    :param dict values: ``{name: value}`` as sent by the browser. The ones that are
        missing have their initial value; an empty one has none.
    :param bool is_draft: accept required parameters without a value, and ignore the values
        that are not valid: they are going to be asked for
    :raise UserError: if one of the values is not valid
    """

    def __init__(self, env, definition, values=None, is_draft=False):
        self.env = env
        self.parameters = {parameter['name']: parameter for parameter in definition['parameters']}
        self.today = fields.Date.context_today(env.user)
        self.values = {}
        self._names = {}
        if values is not None and not isinstance(values, dict):
            raise UserError(env._("The values of the parameters are not valid."))
        for name, parameter in self.parameters.items():
            candidates = [parameter['default']]
            if values and name in values:
                candidates.insert(0, values[name])
            if is_draft:
                candidates.append(None)
            for candidate in candidates:
                try:
                    self._set_value(parameter, candidate)
                    break
                except UserError:
                    if not is_draft:
                        raise
            if parameter['required'] and not is_draft and self._is_empty(parameter):
                raise UserError(env._("Fill in “%s” to open this report.", parameter['label']))

    def _set_value(self, parameter, value):
        self.values[parameter['name']] = value = self._convert(parameter, value)
        if parameter['type'] == 'record' and value:
            self._check_records(parameter, value)

    def _fail(self, parameter):
        raise UserError(self.env._("The value of “%s” is not valid.", parameter['label']))

    def _convert(self, parameter, value):
        """ Return a value, ``(from, to)`` or a list, depending on the parameter. """
        if parameter['range']:
            if value in (None, ''):
                value = {}
            if not isinstance(value, dict):
                self._fail(parameter)
            first, last = (self._convert_one(parameter, value.get(end)) for end in ('from', 'to'))
            if first is not None and last is not None and first > last:
                raise UserError(self.env._("“%s” ends before it begins.", parameter['label']))
            return first, last
        if parameter['multiple']:
            if value in (None, ''):
                value = []
            if not isinstance(value, list) or len(value) > MAX_VALUES:
                self._fail(parameter)
            converted = [self._convert_one(parameter, item) for item in value]
            return list(dict.fromkeys(item for item in converted if item is not None))
        return self._convert_one(parameter, value)

    def _convert_one(self, parameter, value):
        if value in (None, ''):
            return None
        match parameter['type'], value:
            case 'text', str() if len(value) <= MAX_PARAMETER_TEXT and '\0' not in value:
                pass
            case 'number', int() | float() if (
                not isinstance(value, bool) and abs(value) <= 1e15 and math.isfinite(value)
            ):
                pass
            case 'boolean', bool():
                pass
            case 'record', int() if not isinstance(value, bool) and 0 < value < 2**31:
                pass
            case 'date', str():
                try:
                    value = resolve_date(value, self.today)
                except (ValueError, OverflowError):
                    self._fail(parameter)
            case _:
                self._fail(parameter)
        if parameter['options'] and value not in {
            self._convert_option(parameter, option['value']) for option in parameter['options']
        }:
            self._fail(parameter)
        return value

    def _convert_option(self, parameter, value):
        return resolve_date(value, self.today) if parameter['type'] == 'date' else value

    def _check_records(self, parameter, value):
        ids = value if parameter['multiple'] else [value]
        if parameter['model'] not in self.env:
            self._fail(parameter)
        records = self.env[parameter['model']].search(self.get_record_domain(parameter) & Domain('id', 'in', ids))
        if len(records) != len(ids):
            raise UserError(self.env._("The value of “%s” is no longer available. Choose another one.", parameter['label']))
        self._names[parameter['name']] = {record.id: record.display_name or '' for record in records}

    def get_record_domain(self, parameter):
        """ Return the domain of the records to choose from, given the parameters before this one. """
        domain = Domain(parse_domain(self.env, parameter['domain']))
        parent = self.values.get(parameter['parent'])
        if parent:
            domain &= Domain(parameter['parent_field'], 'in', parent if isinstance(parent, list) else [parent])
        return domain

    def _is_empty(self, parameter):
        value = self.values[parameter['name']]
        if parameter['range']:
            return None in value
        return value is None or value == []

    # -------------------------------------------------------------------------
    # Printing and formulas
    # -------------------------------------------------------------------------

    def get_type(self, path):
        return get_field_type(self.parameters, path)

    def read(self, path):
        """ Return the value of ``name``, ``name.from`` or ``name.to``, of the type of :meth:`get_type`. """
        name, _dot, end = path.partition('.')
        parameter, value = self.parameters[name], self.values[name]
        if end:
            return value[end == 'to']
        if parameter['range']:
            return value if value != (None, None) else None
        if parameter['multiple']:
            return value or None
        if parameter['type'] == 'record':
            return self._names[name][value] if value else None
        return value

    def format(self, path, value, source, options=None):
        """ Return a value of :meth:`read` as the text to print.

        :param Source source: how to write numbers and dates
        """
        if value is None:
            return ''
        name, _dot, end = path.partition('.')
        parameter = self.parameters[name]

        def format_one(item):
            if parameter['type'] == 'record':
                return self._names[name][item]
            for option in parameter['options']:
                if self._convert_option(parameter, option['value']) == item:
                    return option['label']
            return source.format_value(FIELD_TYPES[parameter['type']], item, options)

        if parameter['multiple']:
            return ', '.join(format_one(item) for item in value)
        if parameter['range'] and not end:
            first, last = ('' if item is None else format_one(item) for item in value)
            if not first:
                return self.env._("until %s", last)
            return self.env._("from %s", first) if not last else f"{first} – {last}"
        return value if parameter['type'] == 'record' else format_one(value)

    def get_matches(self, name):
        """ Return the values to compare with, or ``None`` if the parameter is empty: every value is right. """
        parameter, value = self.parameters[name], self.values[name]
        if parameter['range']:
            return None if value == (None, None) else value
        if value is None or value == []:
            return None
        return value if parameter['multiple'] else [value]

    # -------------------------------------------------------------------------
    # Filter
    # -------------------------------------------------------------------------

    def make_domain(self, model, rules):
        """ Return the domain of the rules. The ones of an empty parameter are ignored. """
        domain = Domain.TRUE
        for rule in rules:
            parameter = self.parameters[rule['parameter']]
            value = self.values[rule['parameter']]
            field_type = resolve_path(model, rule['field'])[-1].type
            if parameter['range']:
                first, last = value
                if first is not None:
                    domain &= self._make_condition(rule['field'], '>=', first, field_type)
                if last is not None:
                    domain &= self._make_condition(rule['field'], '<=', last, field_type)
            elif value is not None and value != []:
                if parameter['multiple'] and field_type in DATE_TYPES:
                    days = [self._make_condition(rule['field'], '=', item, field_type) for item in value]
                    domain &= Domain.OR(days) if rule['operator'] == '=' else ~Domain.OR(days)
                else:
                    domain &= self._make_condition(rule['field'], rule['operator'], value, field_type)
        return domain

    def _make_condition(self, path, operator, value, field_type):
        if field_type == 'integer':
            operator, value = _round_for_integers(operator, value)
        if isinstance(value, list) and operator in ('=', '!='):
            return Domain(path, 'in' if operator == '=' else 'not in', value)
        if field_type != 'datetime':
            return Domain(path, operator, value)
        # The day of the user, in UTC as in the database
        start = self._to_utc(value)
        if value == date.max:
            # Nothing comes after it: often written to mean “without end”
            match operator:
                case '<=':
                    return Domain(path, '!=', False)
                case '>':
                    return Domain.FALSE
                case '=':
                    return Domain(path, '>=', start)
                case '!=':
                    return Domain(path, '<', start) | Domain(path, '=', False)
            return Domain(path, operator, start)
        end = self._to_utc(value + timedelta(days=1))
        match operator:
            case '=':
                return Domain(path, '>=', start) & Domain(path, '<', end)
            case '!=':
                return Domain(path, '<', start) | Domain(path, '>=', end) | Domain(path, '=', False)
            case '>' | '<=':
                return Domain(path, '>=' if operator == '>' else '<', end)
        return Domain(path, operator, start)

    def _to_utc(self, day):
        try:
            return datetime.combine(day, time.min, tzinfo=self.env.tz).astimezone(UTC).replace(tzinfo=None)
        except OverflowError as error:
            raise UserError(self.env._("The values of the parameters are not valid.")) from error

    # -------------------------------------------------------------------------
    # SQL and browser
    # -------------------------------------------------------------------------

    def get_sql_values(self):
        """ Return the ``(name, type, value)`` of what a query can use. A list without values is empty: NULL. """
        result = []
        for name, parameter in self.parameters.items():
            value, sql_type = self.values[name], SQL_TYPES[parameter['type']]
            if parameter['range']:
                result += zip(get_sql_names(parameter), (sql_type, sql_type), value, strict=True)
            else:
                result.append((f'p_{name}', sql_type + ('[]' if parameter['multiple'] else ''), value))
        return result

    def describe(self):
        """ Return the parameters as the browser asks for them, with their value. """
        return [{
            **{
                key: parameter[key]
                for key in ('name', 'label', 'type', 'required', 'multiple', 'range', 'model', 'parent', 'parent_field')
            },
            'options': [
                {'value': self._to_json(self._convert_option(parameter, option['value'])), 'label': option['label']}
                for option in parameter['options']
            ],
            'domain': parse_domain(self.env, parameter['domain']),
            'value': self._to_json(self.values[name], parameter),
            # A date can be relative
            'initial': parameter['default'],
        } for name, parameter in self.parameters.items()]

    def _to_json(self, value, parameter=None):
        if parameter and parameter['range']:
            return {'from': self._to_json(value[0]), 'to': self._to_json(value[1])}
        if isinstance(value, list):
            return [self._to_json(item) for item in value]
        return value.isoformat() if isinstance(value, date) else value


def _round_for_integers(operator, value):
    """ Return the same condition for an integer field, where Odoo would cut the decimals off. """
    if isinstance(value, list):
        return operator, [item for item in value if item == int(item)]
    if value == int(value):
        return operator, value
    if operator in ('=', '!='):
        return operator, []
    return operator, math.ceil(value) if operator in ('>=', '<') else math.floor(value)


def check_parameters(env, definition):
    """ Check what the parameters of a normalized definition need from the database.

    :raise ValidationError: at the first one that is not right
    """
    models = {}
    for parameter in definition['parameters']:
        if parameter['type'] != 'record':
            continue
        label = parameter['label']
        model = env.get(parameter['model'])
        if model is None or model._abstract or model._transient:
            raise ValidationError(env._("Choose the records of the parameter “%s”.", label))
        models[parameter['name']] = model._name
        try:
            Domain(parse_domain(env, parameter['domain'])).validate(model)
        except (ValueError, TypeError, KeyError) as error:
            raise ValidationError(env._("The filter of the parameter “%s” is not valid.", label)) from error
        if parameter['parent']:
            field = model._fields.get(parameter['parent_field'])
            if field is None or not field.relational or field.comodel_name != models.get(parameter['parent']):
                raise ValidationError(env._("Choose how “%s” depends on the other parameter.", label))


def check_rules(model, definition):
    """ Check the fields of the rules of the filter. """
    env = model.env
    parameters = {parameter['name']: parameter for parameter in definition['parameters']}
    for rule in definition['data']['rules']:
        parameter = parameters[rule['parameter']]
        field = resolve_path(model, rule['field'])[-1]
        if (
            field.type not in FILTERED_TYPES[parameter['type']]
            or not field._description_searchable
            or (field.type == 'many2one' and field.comodel_name != parameter['model'])
            or (field.type == 'selection' and rule['operator'] == 'ilike')
        ):
            raise ValidationError(env._(
                "The parameter “%(parameter)s” cannot filter the field “%(field)s”.",
                parameter=parameter['label'], field=rule['field'],
            ))
        if rule['operator'] == 'child_of' and not has_hierarchy(env[field.comodel_name]):
            raise ValidationError(env._("“%s” is not a relation with a hierarchy.", rule['field']))
