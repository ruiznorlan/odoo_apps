# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Language of the formulas.

A formula is an expression: it has no variables, no loops and no side effects. It is
parsed here, never by Python, and only calls the functions listed at the end. Parsing it
also checks the types, so that most mistakes are found before printing.

Values are the ones of the reports. A monetary value is ``(amount, currency id)`` and
keeps its currency when it is added up or multiplied: different currencies are never
mixed, the result is empty. An empty text is ``''``; anything else without value is
``None``, and gives ``None`` in the operations that use it.
"""

import calendar
import math
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import partial

from dateutil.relativedelta import relativedelta
from num2words import num2words

from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_round
from odoo.tools.misc import format_date, get_lang

MAX_FORMULA_LENGTH = 5000
MAX_DEPTH = 60
MAX_TEXT_LENGTH = 20000
MAX_ARGUMENTS = 50

TOKEN_RE = re.compile(r"""
    (?P<space>\s+|//[^\n]*)
  | (?P<number>\d+(?:\.\d+)?)
  | (?P<text>"(?:[^"]|"")*"|'(?:[^']|'')*')
  | (?P<reference>\{[^{}\n]*\})
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<symbol><>|<=|>=|[-+*/^&=<>(),:\[\]])
""", re.VERBOSE)
KEYWORDS = {'and', 'or', 'not', 'mod', 'in', 'if', 'then', 'else', 'select', 'case', 'default', 'true', 'false', 'null'}
TOTALS = {'sum': 'sum', 'average': 'average', 'count': 'count', 'minimum': 'minimum', 'maximum': 'maximum'}
NUMERIC = ('number', 'money')
DATES = {'date', 'datetime'}
INTERVALS = ('day', 'week', 'month', 'quarter', 'year')

# Types of the fields, as seen by the formulas, and of the formulas as fields
TYPES_BY_FIELD = {
    'integer': 'number', 'float': 'number', 'monetary': 'money', 'date': 'date', 'datetime': 'datetime',
    'boolean': 'boolean', 'char': 'text', 'text': 'text', 'selection': 'text', 'many2one': 'text',
}
FIELD_TYPES = {
    'number': 'float', 'money': 'monetary', 'date': 'date', 'datetime': 'datetime',
    'boolean': 'boolean', 'text': 'char', 'null': 'char',
}


class FormulaError(ValidationError):
    """ A mistake in a formula, with its position in the text. """

    def __init__(self, message, position=0):
        super().__init__(message)
        self.position = position


@dataclass(slots=True)
class Node:
    """ Part of a formula: its type and the function that calculates it. """
    type: str
    run: object
    depth: int = 1
    position: int = 0
    reference: str = ''  # when it is only a field
    constant: object = None  # when it is only a text


@dataclass(slots=True)
class Formula:
    node: Node
    references: set = field(default_factory=set)  # names of fields, and of other formulas with @
    specials: set = field(default_factory=set)
    totals: set = field(default_factory=set)  # (operation, field, field of the group or '')

    @property
    def type(self):
        return self.node.type

    @property
    def field_type(self):
        return FIELD_TYPES[self.node.type]


def parse_formula(env, text, get_type, special_types=None, parameters=None):
    """ Return the :class:`Formula` written in ``text``.

    :param get_type: function that returns the type of a field, or raises ValidationError
    :param dict special_types: type of each special field, by name
    :param dict parameters: parameters of the report, by name
    :raise FormulaError: at the first mistake
    """
    return _Parser(env, text, get_type, special_types or {}, parameters or {}).parse()


class _Parser:
    def __init__(self, env, text, get_type, special_types, parameters):
        self.env = env
        self.get_type = get_type
        self.special_types = special_types
        self.parameters = parameters
        self.formula = Formula(None)
        self.depth = 0
        if len(text) > MAX_FORMULA_LENGTH:
            raise FormulaError(env._("The formula is too long."), MAX_FORMULA_LENGTH)
        self.tokens = list(self._read_tokens(text))
        self.index = 0

    # -------------------------------------------------------------------------
    # Tokens
    # -------------------------------------------------------------------------

    def _read_tokens(self, text):
        position = 0
        while position < len(text):
            match = TOKEN_RE.match(text, position)
            if not match:
                if text[position] in '"\'':
                    raise FormulaError(self.env._("This text is never closed."), position)
                if text[position] == '{':
                    raise FormulaError(self.env._("This field is never closed."), position)
                raise FormulaError(self.env._("“%s” is not expected here.", text[position]), position)
            kind, value = match.lastgroup, match[0]
            if kind == 'name' and value.lower() in KEYWORDS:
                kind, value = 'keyword', value.lower()
            if kind != 'space':
                yield kind, value, position
            position = match.end()
        yield 'end', '', len(text)

    @property
    def position(self):
        return self.tokens[self.index][2]

    def next(self):
        token = self.tokens[self.index]
        if token[0] != 'end':
            self.index += 1
        return token

    def accept(self, *values):
        """ Move over the next token if it is one of the given symbols or keywords. """
        kind, value, _position = self.tokens[self.index]
        if kind in ('symbol', 'keyword') and value in values:
            self.index += 1
            return value
        return None

    def expect(self, value):
        if not self.accept(value):
            raise FormulaError(self.env._("“%s” is expected here.", value.capitalize()), self.position)

    # -------------------------------------------------------------------------
    # Grammar, from the operators that bind less to the ones that bind more
    # -------------------------------------------------------------------------

    def parse(self):
        if self.tokens[0][0] == 'end':
            raise FormulaError(self.env._("The formula is empty."))
        self.formula.node = self.parse_expression()
        kind, value, position = self.tokens[self.index]
        if kind != 'end':
            raise FormulaError(self.env._("“%s” is not expected here.", value), position)
        return self.formula

    def parse_expression(self):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError(self.env._("The formula has too many levels."), self.position)
        node = self.parse_or()
        self.depth -= 1
        return node

    def make(self, node_type, run, position, *children, **values):
        depth = 1 + max((child.depth for child in children), default=0)
        if depth > MAX_DEPTH * 3:
            raise FormulaError(self.env._("The formula has too many levels."), position)
        return Node(node_type, run, depth, position, **values)

    def parse_or(self):
        left = self.parse_and()
        while (position := self.position, self.accept('or'))[1]:
            left = self._make_logic(position, left, self.parse_and(), is_and=False)
        return left

    def parse_and(self):
        left = self.parse_not()
        while (position := self.position, self.accept('and'))[1]:
            left = self._make_logic(position, left, self.parse_not(), is_and=True)
        return left

    def _make_logic(self, position, left, right, is_and):
        self.check(left, 'boolean')
        self.check(right, 'boolean')
        return self.make('boolean', partial(_combine, [left.run, right.run], not is_and), position, left, right)

    def parse_not(self):
        position, count = self.position, 0
        while self.accept('not'):
            count += 1
        node = self.parse_comparison()
        if not count:
            return node
        self.check(node, 'boolean')
        run = node.run
        if count % 2 == 0:
            return node

        def negate(context):
            value = run(context)
            return None if value is None else not value
        return self.make('boolean', negate, position, node)

    def parse_comparison(self):
        left = self.parse_concatenation()
        position = self.position
        if self.accept('in'):
            return self._parse_in(left, position)
        operator = self.accept('=', '<>', '<', '<=', '>', '>=')
        if not operator:
            return left
        return self._make_comparison(operator, left, self.parse_concatenation(), position)

    def _parse_in(self, left, position):
        kind, value, _position = self.tokens[self.index]
        if kind == 'reference' and value[1:-1].strip()[1:] in self.parameters:
            self.index += 1
            return self._make_match(left, self.parameters[value[1:-1].strip()[1:]], position)
        self.expect('[')
        items = [self.parse_concatenation()]
        while self.accept(','):
            items.append(self.parse_concatenation())
        self.expect(']')
        subject, share = self._share(left)
        comparisons = [self._make_comparison('=', subject, item, item.position).run for item in items]
        return self.make('boolean', share(partial(_combine, comparisons, True)), position, left, *items)

    def _share(self, node):
        """ Calculate a value once although it is compared several times: inside of each other, they would multiply.

        :return: the node to compare, and a function that wraps what compares it
        """
        key = object()

        def share(run):
            def calculate(context):
                context.shared[key] = node.run(context)
                return run(context)
            return calculate
        return replace(node, run=lambda context: context.shared[key]), share

    def _make_match(self, left, parameter, position):
        """ Compare with any of the values of a parameter, or with its range. An empty one admits everything. """
        name, value_type = parameter['name'], parameter['type']
        if value_type == 'record':
            if not left.reference or self.get_type(left.reference) != 'many2one':
                raise FormulaError(self.env._("A field that is a relation is expected before a parameter of records."), left.position)
            reference = left.reference
            return self.make('boolean', lambda context: _match_record(context, name, reference), position, left)
        self.check(left, value_type, *{'number': ('money',), 'date': ('datetime',)}.get(value_type, ()))
        return self.make('boolean', partial(_match, left.run, name, parameter['range']), position, left)

    def _make_comparison(self, operator, left, right, position):
        self.unify(left, right)
        if operator not in ('=', '<>') and 'boolean' in (left.type, right.type):
            raise FormulaError(self.env._("Only = and <> can compare these values."), position)
        return self.make('boolean', partial(_compare, operator, left.run, right.run), position, left, right)

    def parse_concatenation(self):
        left = self.parse_sum()
        while (position := self.position, self.accept('&'))[1]:
            right = self.parse_sum()
            first, second = _to_text(left), _to_text(right)
            left = self.make(
                'text', lambda context, first=first, second=second: _limit(first(context) + second(context)),
                position, left, right,
            )
        return left

    def parse_sum(self):
        left = self.parse_product()
        while (position := self.position, operator := self.accept('+', '-'))[1]:
            right = self.parse_product()
            left = self._make_sum(operator, left, right, position)
        return left

    def _make_sum(self, operator, left, right, position):
        types = {left.type, right.type} - {'null'}
        if operator == '+' and types == {'text'}:
            first, second = _to_text(left), _to_text(right)
            return self.make('text', lambda context: _limit(first(context) + second(context)), position, left, right)
        if left.type in DATES and right.type in ('number', 'null'):
            sign = 1 if operator == '+' else -1
            return self.make(left.type, partial(_add_days, left.run, right.run, sign), position, left, right)
        if operator == '-' and types and types <= DATES:
            return self.make('number', partial(_subtract_dates, left.run, right.run), position, left, right)
        self.check(left, *NUMERIC)
        self.check(right, *NUMERIC)
        if 'money' in types:
            return self.make('money', partial(_add_money, left.run, right.run, operator), position, left, right)
        return self.make('number', partial(_calculate, operator, left.run, right.run), position, left, right)

    def parse_product(self):
        left = self.parse_negative()
        while (position := self.position, operator := self.accept('*', '/', 'mod'))[1]:
            right = self.parse_negative()
            self.check(left, *NUMERIC)
            self.check(right, *NUMERIC)
            types = left.type, right.type
            if types == ('money', 'money') and operator == '/':
                left = self.make('number', partial(_divide_money, left.run, right.run), position, left, right)
            elif 'money' not in types:
                left = self.make('number', partial(_calculate, operator, left.run, right.run), position, left, right)
            elif operator == '*' and types != ('money', 'money'):
                amount, factor = (left, right) if left.type == 'money' else (right, left)
                left = self.make('money', partial(_scale_money, operator, amount.run, factor.run), position, left, right)
            elif operator == '/' and left.type == 'money':
                left = self.make('money', partial(_scale_money, operator, left.run, right.run), position, left, right)
            else:
                raise FormulaError(self.env._("These two amounts cannot be operated. Use Amount() to get a number."), position)
        return left

    def parse_negative(self):
        position, is_negative, has_sign = self.position, False, False
        while operator := self.accept('-', '+'):
            has_sign = True
            is_negative ^= operator == '-'
        node = self.parse_power()
        if has_sign:
            self.check(node, *NUMERIC)
        if not is_negative:
            return node
        run = node.run

        def negate(context):
            value = run(context)
            if value is None:
                return None
            return (-value[0], value[1]) if isinstance(value, tuple) else -value
        return self.make(node.type, negate, position, node)

    def parse_power(self):
        left = self.parse_value()
        position = self.position
        if not self.accept('^'):
            return left
        # To the right: 2 ^ 3 ^ 2 is 2 ^ 9
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError(self.env._("The formula has too many levels."), position)
        right = self.parse_negative()
        self.depth -= 1
        self.check(left, 'number')
        self.check(right, 'number')
        return self.make('number', partial(_calculate, '^', left.run, right.run), position, left, right)

    # -------------------------------------------------------------------------
    # Values
    # -------------------------------------------------------------------------

    def parse_value(self):
        kind, value, position = self.next()
        match kind, value:
            case 'number', _:
                number = math.inf if len(value) > 50 else float(value) if '.' in value else int(value)
                if number > 1e15:
                    raise FormulaError(self.env._("This number is too large."), position)
                return self.make('number', lambda context: number, position)
            case 'text', _:
                content = value[1:-1].replace(value[0] * 2, value[0])
                return self.make('text', lambda context: content, position, constant=content)
            case 'keyword', 'true' | 'false':
                return self.make('boolean', lambda context: value == 'true', position)
            case 'keyword', 'null':
                return self.make('null', lambda context: None, position)
            case 'symbol', '(':
                node = self.parse_expression()
                self.expect(')')
                return node
            case 'keyword', 'if':
                return self._parse_if(position)
            case 'keyword', 'select':
                return self._parse_select(position)
            case 'reference', _:
                return self._make_reference(value[1:-1].strip(), position)
            case 'name', _:
                return self._parse_function(value, position)
            case 'end', _:
                raise FormulaError(self.env._("The formula is incomplete."), position)
        raise FormulaError(self.env._("“%s” is not expected here.", value), position)

    def _parse_if(self, position):
        # If(condition, a, b) or If condition Then a Else b
        is_function = False
        if self.tokens[self.index][1] == '(':
            is_function = self._closes_with_comma()
        if is_function:
            self.expect('(')
        condition = self.parse_expression()
        self.expect(',' if is_function else 'then')
        first = self.parse_expression()
        second = None
        if self.accept(',' if is_function else 'else'):
            second = self.parse_expression()
        if is_function:
            self.expect(')')
        self.check(condition, 'boolean')
        if second is None:
            second = self.make('null', lambda context: None, position)
        return self._make_choice(position, [(condition.run, first)], second, condition)

    def _closes_with_comma(self):
        """ Whether the parenthesis that starts here has several arguments. """
        level = 0
        for kind, value, _position in self.tokens[self.index:]:
            if kind == 'symbol':
                if value in '([':
                    level += 1
                elif value in ')]':
                    level -= 1
                    if not level:
                        return False
                elif value == ',' and level == 1:
                    return True
        return False

    def _parse_select(self, position):
        expression = self.parse_expression()
        subject, share = self._share(expression)
        cases, default = [], None
        while self.accept('case'):
            values = [self.parse_concatenation()]
            while self.accept(','):
                values.append(self.parse_concatenation())
            self.expect(':')
            comparisons = [self._make_comparison('=', subject, value, value.position).run for value in values]
            cases.append((
                lambda context, comparisons=comparisons: any(compare(context) for compare in comparisons),
                self.parse_expression(),
            ))
            if len(cases) > MAX_ARGUMENTS:
                raise FormulaError(self.env._("The formula has too many levels."), self.position)
        if not cases:
            raise FormulaError(self.env._("“%s” is expected here.", "Case"), self.position)
        if self.accept('default'):
            self.expect(':')
            default = self.parse_expression()
        if default is None:
            default = self.make('null', lambda context: None, position)
        choice = self._make_choice(position, cases, default, expression)
        return replace(choice, run=share(choice.run))

    def _make_choice(self, position, cases, default, *others):
        """ Return the value of the first condition that is met. """
        nodes = [node for _condition, node in cases] + [default]
        node_type = self.unify(*nodes)
        runs = [(condition, _convert(node, node_type)) for condition, node in cases]
        otherwise = _convert(default, node_type)

        def choose(context):
            for condition, run in runs:
                if condition(context):
                    return run(context)
            return otherwise(context)
        return self.make(node_type, choose, position, *nodes, *others)

    def _make_reference(self, name, position):
        if name.startswith(':'):
            name = name[1:]
            if name not in self.special_types:
                raise FormulaError(self.env._("The special field “%s” cannot be used in a formula.", name), position)
            self.formula.specials.add(name)
            return self.make(self.special_types[name], lambda context: context.get_special(name), position)
        try:
            field_type = self.get_type(name)
        except ValidationError as error:
            raise FormulaError(error.args[0], position) from error
        if field_type not in TYPES_BY_FIELD:
            raise FormulaError(self.env._("The field “%s” cannot be used in a formula.", name), position)
        self.formula.references.add(name)
        return self.make(
            TYPES_BY_FIELD[field_type], lambda context: context.get_value(name), position, reference=name,
        )

    def _parse_function(self, name, position):
        key = name.lower()
        if key not in FUNCTIONS and key not in TOTALS:
            raise FormulaError(self.env._("There is no function called “%s”.", name), position)
        arguments = []
        if self.accept('('):
            if not self.accept(')'):
                arguments.append(self.parse_expression())
                while self.accept(','):
                    arguments.append(self.parse_expression())
                    if len(arguments) > MAX_ARGUMENTS:
                        raise FormulaError(self.env._("The function has too many values."), position)
                self.expect(')')
        if key in TOTALS:
            return self._make_total(TOTALS[key], arguments, position)
        minimum, maximum, build = FUNCTIONS[key]
        if not minimum <= len(arguments) <= maximum:
            raise FormulaError(self.env._("The function “%s” does not have the right number of values.", name), position)
        return build(self, arguments, position)

    def _make_total(self, operation, arguments, position):
        if not 1 <= len(arguments) <= 2 or not all(argument.reference for argument in arguments):
            raise FormulaError(self.env._("A total needs a field and, optionally, the field of the group."), position)
        subject = arguments[0]
        if operation in ('sum', 'average'):
            self.check(subject, *NUMERIC)
        elif operation in ('minimum', 'maximum'):
            self.check(subject, *NUMERIC, *DATES)
        spec = operation, subject.reference, arguments[1].reference if len(arguments) > 1 else ''
        self.formula.totals.add(spec)
        node_type = 'number' if operation == 'count' else subject.type
        return self.make(node_type, lambda context: context.get_total(spec), position)

    # -------------------------------------------------------------------------
    # Types
    # -------------------------------------------------------------------------

    def check(self, node, *types):
        if node.type not in (*types, 'null'):
            names = {
                'number': self.env._("a number"), 'money': self.env._("an amount"), 'text': self.env._("a text"),
                'date': self.env._("a date"), 'datetime': self.env._("a date"), 'boolean': self.env._("a condition"),
            }
            raise FormulaError(self.env._(
                "%(expected)s is expected here, not %(found)s.", expected=names[types[0]].capitalize(), found=names[node.type],
            ), node.position)

    def unify(self, *nodes):
        """ Return the type common to several values. """
        result = 'null'
        for node in nodes:
            if result == 'null' or {result, node.type} in ({'number', 'money'}, {'date', 'datetime'}):
                # An amount and a date with time are the most complete ones
                result = max(result, node.type, key=('null', 'number', 'money', 'date', 'datetime', 'text', 'boolean').index)
            elif node.type not in (result, 'null'):
                self.check(node, result)
        return result


# -------------------------------------------------------------------------
# Operations
# -------------------------------------------------------------------------

def _limit(text):
    return text[:MAX_TEXT_LENGTH]


def _combine(runs, decisive, context):
    """ Return whether one of the conditions is true or, if ``decisive`` is false, whether all of them are.

    Without a value, a condition could be either: the result is also empty unless the others decide it.
    """
    result = not decisive
    for run in runs:
        value = run(context)
        if value is decisive:
            return decisive
        if value is None:
            result = None
    return result


def _finite(number):
    if isinstance(number, complex) or (isinstance(number, float) and not math.isfinite(number)):
        return None
    return float(number) if isinstance(number, int) and abs(number) > 1e15 else number


def _calculate(operator, left, right, context):
    first, second = left(context), right(context)
    if first is None or second is None:
        return None
    try:
        match operator:
            case '+':
                return _finite(first + second)
            case '-':
                return _finite(first - second)
            case '*':
                return _finite(first * second)
            case '/':
                return _finite(first / second)
            case 'mod':
                return _finite(math.fmod(first, second))
            case '^':
                return _finite(float(first) ** float(second))
    except (ZeroDivisionError, OverflowError, ValueError):
        return None


def _as_money(value):
    return value if isinstance(value, tuple) else (value, False)


def _add_money(left, right, operator, context):
    first, second = left(context), right(context)
    if first is None or second is None:
        return None
    (amount, currency), (other_amount, other_currency) = _as_money(first), _as_money(second)
    if currency and other_currency and currency != other_currency:
        return None
    return amount + other_amount if operator == '+' else amount - other_amount, currency or other_currency


def _scale_money(operator, money, factor, context):
    value = money(context)
    if value is None:
        return None
    value = _as_money(value)
    amount = _calculate(operator, lambda _context: value[0], factor, context)
    return None if amount is None else (amount, value[1])


def _divide_money(left, right, context):
    first, second = left(context), right(context)
    if first is None or second is None:
        return None
    first, second = _as_money(first), _as_money(second)
    if (first[1] and second[1] and first[1] != second[1]) or not second[0]:
        return None
    return first[0] / second[0]


def _add_days(left, right, sign, context):
    day, days = left(context), right(context)
    if day is None or days is None:
        return None
    try:
        # A date only accepts whole days
        return day + timedelta(days=sign * (days if isinstance(day, datetime) else int(days)))
    except (OverflowError, ValueError):
        return None


def _subtract_dates(left, right, context):
    first, second = left(context), right(context)
    if first is None or second is None:
        return None
    if isinstance(first, datetime) and isinstance(second, datetime):
        return (first - second).total_seconds() / 86400
    return (_as_day(context.to_local(first)) - _as_day(context.to_local(second))).days


def _as_day(value):
    return value.date() if isinstance(value, datetime) else value


def _compare(operator, left, right, context):
    first, second = left(context), right(context)
    if first is None or second is None:
        return None
    if isinstance(first, tuple) or isinstance(second, tuple):
        (first, currency), (second, other_currency) = _as_money(first), _as_money(second)
        if currency and other_currency and currency != other_currency:
            return None
    if isinstance(first, float) or isinstance(second, float):
        # 0.1 + 0.2 = 0.3
        first, second = round(first, 9), round(second, 9)
    if isinstance(first, date) and isinstance(first, datetime) != isinstance(second, datetime):
        first, second = _as_day(context.to_local(first)), _as_day(context.to_local(second))
    match operator:
        case '=':
            return first == second
        case '<>':
            return first != second
        case '<':
            return first < second
        case '<=':
            return first <= second
        case '>':
            return first > second
        case '>=':
            return first >= second


def _match_record(context, name, reference):
    matches = context.get_matches(name)
    return True if matches is None else context.get_code(reference) in matches


def _match(run, name, is_range, context):
    matches = context.get_matches(name)
    if matches is None:
        return True
    value = run(context)
    if value is None:
        return None

    def compare(operator, other):
        return _compare(operator, lambda _context: value, lambda _context: other, context)
    if is_range:
        first, last = matches
        return (first is None or compare('>=', first)) and (last is None or compare('<=', last))
    return any(compare('=', other) for other in matches)


def _to_text(node, decimals=None):
    """ Return a function that gives the value of a node as text. """
    run, node_type = node.run, node.type
    if node_type == 'text':
        return lambda context: run(context) or ''

    def convert(context):
        value = run(context)
        digits = decimals(context) if decimals else None
        return '' if value is None else context.format(node_type, value, digits)
    return convert


def _convert(node, node_type):
    """ Return the function of a node, with its value as one of ``node_type``. """
    if node.type == 'null' and node_type == 'text':
        return lambda context: ''
    if node_type == 'money' and node.type == 'number':
        def convert(context):
            value = node.run(context)
            return None if value is None else (value, False)
        return convert
    if node_type == 'datetime':
        def convert(context):
            value = node.run(context)
            return context.from_day(value) if isinstance(value, date) and not isinstance(value, datetime) else value
        return convert
    return node.run


# -------------------------------------------------------------------------
# Functions
# -------------------------------------------------------------------------

def _simple(result_type, function, *types):
    """ Return the builder of a function of values, empty if one of them is. """
    def build(parser, arguments, position):
        for argument, expected in zip(arguments, types, strict=False):
            parser.check(argument, *(expected if isinstance(expected, (tuple, set)) else (expected,)))
        runs = [argument.run for argument in arguments]

        def run(context):
            values = [argument(context) for argument in runs]
            if any(value is None for value in values):
                return None if result_type != 'text' else ''
            try:
                result = function(*values)
            except (ValueError, OverflowError, ZeroDivisionError):
                return None if result_type != 'text' else ''
            return _limit(result) if result_type == 'text' else result
        return parser.make(result_type, run, position, *arguments)
    return build


def _keeps_type(function):
    """ Return the builder of a function that gives a number or an amount, as its first value. """
    def build(parser, arguments, position):
        parser.check(arguments[0], *NUMERIC)
        for argument in arguments[1:]:
            parser.check(argument, 'number')
        runs = [argument.run for argument in arguments]

        def run(context):
            value, *others = [argument(context) for argument in runs]
            if value is None or None in others:
                return None
            try:
                if isinstance(value, tuple):
                    return function(value[0], *others), value[1]
                return function(value, *others)
            except (ValueError, OverflowError):
                return None
        return parser.make(arguments[0].type, run, position, *arguments)
    return build


def _round(value, digits=0, method='HALF-UP'):
    return float_round(value, precision_digits=max(0, min(int(digits), 9)), rounding_method=method)


def _build_text(parser, arguments, position):
    if len(arguments) > 1:
        parser.check(arguments[0], *NUMERIC)
        parser.check(arguments[1], 'number')
        digits = arguments[1].run
        convert = _to_text(arguments[0], lambda context: max(0, min(int(digits(context) or 0), 6)))
    else:
        convert = _to_text(arguments[0])
    return parser.make('text', convert, position, *arguments)


def _build_is_null(parser, arguments, position):
    run = arguments[0].run
    return parser.make('boolean', lambda context: run(context) in (None, ''), position, *arguments)


def _build_coalesce(parser, arguments, position):
    node_type = parser.unify(*arguments)
    runs = [_convert(argument, node_type) for argument in arguments]

    def run(context):
        value = None
        for argument in runs:
            value = argument(context)
            if value not in (None, ''):
                break
        return value
    return parser.make(node_type, run, position, *arguments)


def _build_extreme(choose):
    def build(parser, arguments, position):
        node_type = parser.unify(*arguments)
        parser.check(arguments[0], *NUMERIC, *DATES)
        runs = [_convert(argument, node_type) for argument in arguments]

        def run(context):
            values = [value for argument in runs if (value := argument(context)) is not None]
            if not values:
                return None
            if node_type == 'money' and len({currency for _amount, currency in values if currency}) > 1:
                return None
            return choose(values)
        return parser.make(node_type, run, position, *arguments)
    return build


def _build_now(node_type):
    def build(parser, arguments, position):
        return parser.make(node_type, lambda context: context.today if node_type == 'date' else context.now, position)
    return build


def _build_date(parser, arguments, position):
    if len(arguments) == 3:
        return _simple('date', lambda *values: date(*map(int, values)), 'number', 'number', 'number')(parser, arguments, position)
    if len(arguments) == 1:
        parser.check(arguments[0], *DATES)
        return parser.make('date', partial(_local_day, arguments[0].run), position, *arguments)
    raise FormulaError(parser.env._("Date needs a date, or the year, the month and the day."), position)


def _local_day(run, context):
    value = run(context)
    return None if value is None else _as_day(context.to_local(value))


def _build_last_day(parser, arguments, position):
    parser.check(arguments[0], *DATES)

    def get(context):
        day = _local_day(arguments[0].run, context)
        return None if day is None else day.replace(day=calendar.monthrange(day.year, day.month)[1])
    return parser.make('date', get, position, *arguments)


def _build_date_part(get_part):
    """ In the time zone of the user, as it is printed. """
    def build(parser, arguments, position):
        parser.check(arguments[0], *DATES)
        run = arguments[0].run

        def get(context):
            value = run(context)
            return None if value is None else get_part(context.to_local(value))
        return parser.make('number', get, position, *arguments)
    return build


def _get_interval(parser, argument):
    if argument.constant not in INTERVALS:
        raise FormulaError(parser.env._("The interval must be one of these texts: %s", ', '.join(INTERVALS)), argument.position)
    return argument.constant


def _build_date_add(parser, arguments, position):
    interval = _get_interval(parser, arguments[0])
    parser.check(arguments[1], 'number')
    parser.check(arguments[2], *DATES)
    amount, day = arguments[1].run, arguments[2].run
    unit, factor = ('months', 3) if interval == 'quarter' else (f'{interval}s', 1)

    def add(context):
        number, value = amount(context), day(context)
        if number is None or value is None:
            return None
        try:
            return value + relativedelta(**{unit: int(number) * factor})
        except (ValueError, OverflowError):
            return None
    return parser.make(arguments[2].type, add, position, *arguments)


def _build_date_diff(parser, arguments, position):
    interval = _get_interval(parser, arguments[0])
    for argument in arguments[1:]:
        parser.check(argument, *DATES)
    first, second = arguments[1].run, arguments[2].run

    def subtract(context):
        start, end = first(context), second(context)
        if start is None or end is None:
            return None
        start, end = _as_day(context.to_local(start)), _as_day(context.to_local(end))
        if interval in ('day', 'week'):
            days = (end - start).days
            return days if interval == 'day' else int(days / 7)
        delta = relativedelta(end, start)
        months = delta.years * 12 + delta.months
        return int(months / {'month': 1, 'quarter': 3, 'year': 12}[interval])
    return parser.make('number', subtract, position, *arguments)


def _build_date_name(pattern, make_day, maximum):
    def build(parser, arguments, position):
        parser.check(arguments[0], 'number')
        run = arguments[0].run

        def get(context):
            number = run(context)
            if number is None or not 1 <= number <= maximum:
                return ''
            return format_date(context.env, make_day(int(number)), date_format=pattern)
        return parser.make('text', get, position, *arguments)
    return build


def _build_code(parser, arguments, position):
    name = arguments[0].reference
    if not name or parser.get_type(name) not in ('selection', 'many2one'):
        raise FormulaError(parser.env._("Code needs a field with a list of options or a relation."), position)
    node_type = 'text' if parser.get_type(name) == 'selection' else 'number'
    return parser.make(node_type, lambda context: context.get_code(name), position, *arguments)


def _build_in_words(parser, arguments, position):
    parser.check(arguments[0], *NUMERIC)
    run = arguments[0].run

    def spell(context):
        value = run(context)
        if value is None:
            return ''
        amount, currency_id = _as_money(value)
        if abs(amount) >= 1e15:
            return ''
        if currency_id:
            currency = context.env['res.currency'].browse(currency_id).exists()
            if currency:
                return currency.amount_to_text(amount)
        try:
            return num2words(amount, lang=get_lang(context.env).iso_code)
        except NotImplementedError:
            return num2words(amount)
    return parser.make('text', spell, position, *arguments)


def _build_currency(parser, arguments, position):
    parser.check(arguments[0], 'money')
    run = arguments[0].run

    def get(context):
        value = run(context)
        return context.env['res.currency'].browse(value[1]).exists().name or '' if value and value[1] else ''
    return parser.make('text', get, position, *arguments)


def _build_amount(parser, arguments, position):
    parser.check(arguments[0], 'money', 'number')
    run = arguments[0].run

    def get(context):
        value = run(context)
        return None if value is None else _as_money(value)[0]
    return parser.make('number', get, position, *arguments)


def _replace(text, old, new):
    if not old:
        return text
    growth = len(new) - len(old)
    # The rest would be cut anyway
    return text.replace(old, new, max(MAX_TEXT_LENGTH - len(text), 0) // growth + 1 if growth > 0 else -1)


def _to_number(text):
    match = re.match(r'\s*[-+]?\d{1,15}(\.\d{1,15})?', text)
    return float(match[0]) if match else 0.0


def _middle(text, start, length=MAX_TEXT_LENGTH):
    start = max(int(start), 1) - 1
    return text[start:start + max(int(length), 0)]


# name: (minimum and maximum of values, builder)
FUNCTIONS = {
    # Texts
    'len': (1, 1, _simple('number', len, 'text')),
    'upper': (1, 1, _simple('text', str.upper, 'text')),
    'lower': (1, 1, _simple('text', str.lower, 'text')),
    'proper': (1, 1, _simple('text', str.title, 'text')),
    'trim': (1, 1, _simple('text', str.strip, 'text')),
    'left': (2, 2, _simple('text', lambda text, length: text[:max(int(length), 0)], 'text', 'number')),
    'right': (2, 2, _simple('text', lambda text, length: text[max(len(text) - max(int(length), 0), 0):], 'text', 'number')),
    'mid': (2, 3, _simple('text', _middle, 'text', 'number', 'number')),
    'replace': (3, 3, _simple('text', _replace, 'text', 'text', 'text')),
    'contains': (2, 2, _simple('boolean', lambda text, part: part.casefold() in text.casefold(), 'text', 'text')),
    'startswith': (2, 2, _simple('boolean', lambda text, part: text.casefold().startswith(part.casefold()), 'text', 'text')),
    'endswith': (2, 2, _simple('boolean', lambda text, part: text.casefold().endswith(part.casefold()), 'text', 'text')),
    'instr': (2, 2, _simple('number', lambda text, part: text.casefold().find(part.casefold()) + 1, 'text', 'text')),
    'replicate': (2, 2, _simple(
        'text', lambda text, times: text * max(0, min(int(times), MAX_TEXT_LENGTH // max(len(text), 1))), 'text', 'number',
    )),
    'text': (1, 2, _build_text),
    'val': (1, 1, _simple('number', _to_number, 'text')),
    'inwords': (1, 1, _build_in_words),
    # Numbers
    'abs': (1, 1, _keeps_type(abs)),
    'round': (1, 2, _keeps_type(_round)),
    'roundup': (1, 2, _keeps_type(partial(_round, method='UP'))),
    'truncate': (1, 2, _keeps_type(partial(_round, method='DOWN'))),
    'floor': (1, 1, _keeps_type(math.floor)),
    'ceiling': (1, 1, _keeps_type(math.ceil)),
    'sqr': (1, 1, _simple('number', math.sqrt, 'number')),
    'least': (1, MAX_ARGUMENTS, _build_extreme(min)),
    'greatest': (1, MAX_ARGUMENTS, _build_extreme(max)),
    'amount': (1, 1, _build_amount),
    'currency': (1, 1, _build_currency),
    # Dates
    'today': (0, 0, _build_now('date')),
    'now': (0, 0, _build_now('datetime')),
    'date': (1, 3, _build_date),
    'year': (1, 1, _build_date_part(lambda day: day.year)),
    'month': (1, 1, _build_date_part(lambda day: day.month)),
    'day': (1, 1, _build_date_part(lambda day: day.day)),
    'hour': (1, 1, _build_date_part(lambda day: getattr(day, 'hour', 0))),
    'minute': (1, 1, _build_date_part(lambda day: getattr(day, 'minute', 0))),
    'weekday': (1, 1, _build_date_part(lambda day: day.isoweekday())),
    'monthname': (1, 1, _build_date_name('LLLL', lambda number: date(2024, number, 1), 12)),
    'weekdayname': (1, 1, _build_date_name('EEEE', lambda number: date(2024, 1, number), 7)),
    'lastday': (1, 1, _build_last_day),
    'dateadd': (3, 3, _build_date_add),
    'datediff': (3, 3, _build_date_diff),
    # Logic
    'isnull': (1, 1, _build_is_null),
    'coalesce': (1, MAX_ARGUMENTS, _build_coalesce),
    'code': (1, 1, _build_code),
}
# Other names, that those who come from Crystal Reports will write
FUNCTIONS.update({
    alias: FUNCTIONS[name] for alias, name in {
        'length': 'len', 'uppercase': 'upper', 'lowercase': 'lower', 'propercase': 'proper',
        'totext': 'text', 'cstr': 'text', 'tonumber': 'val', 'currentdate': 'today', 'currentdatetime': 'now',
    }.items()
})
