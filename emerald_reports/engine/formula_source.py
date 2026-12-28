# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Formulas of a report: check them, and calculate them for each record.

A formula is one more field, called ``@name``, for the rest of the engine.
"""

from datetime import UTC, datetime, time
from time import perf_counter

from odoo import fields
from odoo.exceptions import UserError, ValidationError

from .datasource import RECORDS_PER_BATCH, Source
from .definition import summary_specs
from .formulas import FIELD_TYPES, FormulaError, parse_formula

MAX_NESTING = 20
MAX_SECONDS = 120  # calculating the formulas of one execution
SPECIAL_TYPES = {
    'record_number': 'number', 'record_count': 'number', 'group_name': 'text',
    'report_name': 'text', 'company_name': 'text', 'user_name': 'text',
}
CONDITION_TYPES = {
    'hidden': 'boolean', 'bold': 'boolean', 'italic': 'boolean', 'underline': 'boolean',
    'new_page_before': 'boolean', 'new_page_after': 'boolean',
    'color': 'text', 'background': 'text', 'border_color': 'text',
}


class FormulaSet:
    """ The formulas and the conditions of a definition, already parsed.

    :param get_type: function that returns the type of a field of the source
    :param bool is_lazy: only parse the formulas that are asked for
    :raise ValidationError: at the first one with a mistake, telling where it is
    """

    def __init__(self, env, definition, get_type, is_lazy=False):
        self.env = env
        self._get_field_type = get_type
        self._texts = {formula['name']: formula['text'] for formula in definition['formulas']}
        self._formulas = {}
        self._parsing = []
        self._levels = {}  # how many formulas each one goes through
        self.conditions = {}
        if is_lazy:
            return
        for name in self._texts:
            self.get(name)
        for section in definition['sections']:
            self._parse_conditions(('section', section['type'], section.get('group')), section)
            for element in section['elements']:
                self._parse_conditions(('element', element['id']), element)

    def _parse_conditions(self, key, item):
        for name, text in item.get('conditions', {}).items():
            self.conditions.setdefault(key, {})[name] = self.parse_condition(name, text)

    def parse_condition(self, name, text):
        formula = self.parse(text, self.env._("Condition “%s”", name))
        if formula.type not in (CONDITION_TYPES[name], 'null'):
            raise ValidationError(self.env._(
                "The condition “%s” must give a color.", name,
            ) if CONDITION_TYPES[name] == 'text' else self.env._(
                "The condition “%s” must give true or false.", name,
            ))
        return formula

    def check(self, text, name, condition, definition):
        """ Check a formula that is being written.

        :param str condition: property that changes, if it is not a formula with a name
        :return: ``{'type'}``, or ``{'error', 'position'}`` to show them in the editor
        """
        try:
            if condition:
                formula = self.parse_condition(condition, text)
            else:
                self._texts[name] = text
                formula = self.get(name)
                self.check_groups(definition, summary_specs(definition))
            self.check_group_totals(definition, [formula])
        except ValidationError as error:
            cause = error.__cause__
            if isinstance(cause, FormulaError):
                return {'error': cause.args[0], 'position': cause.position}
            return {'error': error.args[0]}
        return {'type': formula.field_type}

    def parse(self, text, title):
        try:
            formula = parse_formula(self.env, text, self.get_type, SPECIAL_TYPES)
        except FormulaError as error:
            if getattr(error.__cause__, 'is_located', False):
                # The mistake is in another formula that this one uses
                raise error.__cause__ from None
            before = text[:error.position]
            located = ValidationError(self.env._(
                "%(title)s, line %(line)s, column %(column)s: %(message)s", title=title,
                line=before.count('\n') + 1, column=len(before) - before.rfind('\n'), message=error.args[0],
            ))
            located.is_located = True
            raise located from error
        except RecursionError as error:
            raise ValidationError(self.env._("%s: the formula has too many levels.", title)) from error
        for _operation, path, group_path in formula.totals:
            for name in (path, group_path):
                if self.uses_totals(name):
                    raise ValidationError(self.env._("%(title)s: “%(name)s” already uses totals.", title=title, name=name))
        return formula

    def get(self, name):
        """ Return a formula by its name, without the ``@``. """
        if name not in self._texts:
            raise ValidationError(self.env._("There is no formula called “%s”.", name))
        if name not in self._formulas:
            if name in self._parsing:
                raise ValidationError(self.env._("The formula “%s” depends on itself.", name))
            level = len(self._parsing) + 1
            if level <= MAX_NESTING:
                self._parsing.append(name)
                try:
                    formula = self.parse(self._texts[name], self.env._("Formula “%s”", name))
                finally:
                    self._parsing.pop()
                level = 1 + max((self._levels[path[1:]] for path in formula.references if path.startswith('@')), default=0)
            if level > MAX_NESTING:
                raise ValidationError(self.env._("The formula “%s” depends on too many others, one after another.", name))
            self._levels[name] = level
            self._formulas[name] = formula
        return self._formulas[name]

    def get_type(self, path):
        """ Return the type of a field or of a formula. """
        return self.get(path[1:]).field_type if path.startswith('@') else self._get_field_type(path)

    def _get_all(self, formula):
        """ Return a formula with all the ones that it uses. """
        pending, found = [formula], []
        while pending:
            current = pending.pop()
            if current not in found:
                found.append(current)
                pending.extend(self.get(name[1:]) for name in current.references if name.startswith('@'))
        return found

    def uses_totals(self, path):
        """ Whether a field can only be calculated once the records are grouped. """
        return path.startswith('@') and any(
            formula.totals or formula.specials & {'record_number', 'record_count', 'group_name'}
            for formula in self._get_all(self.get(path[1:]))
        )

    def _iter_used(self, paths):
        used = [self.get(path[1:]) for path in paths if path.startswith('@')]
        used += [formula for conditions in self.conditions.values() for formula in conditions.values()]
        for formula in used:
            yield from self._get_all(formula)

    def get_fields(self, paths):
        """ Return the fields to read in order to print ``paths`` and evaluate the conditions. """
        result = [path for path in paths if not path.startswith('@')]
        for formula in self._iter_used(paths):
            result += sorted(name for name in formula.references if not name.startswith('@'))
        return list(dict.fromkeys(result))

    def get_totals(self, paths):
        """ Return the ``(field, operation)`` of the totals used by ``paths`` and by the conditions. """
        return list(dict.fromkeys(
            (path, operation)
            for formula in self._iter_used(paths) for operation, path, _group in sorted(formula.totals)
        ))

    def check_groups(self, definition, specs):
        """ Check what is calculated before the totals, and the groups of these. """
        for path in [*(group['field'] for group in definition['groups']), *(path for path, _operation in specs)]:
            if self.uses_totals(path):
                raise ValidationError(self.env._("“%s” uses totals: it cannot be grouped nor summarized.", path))
        self.check_group_totals(definition, [*self._formulas.values(), *(
            formula for conditions in self.conditions.values() for formula in conditions.values()
        )])

    def check_group_totals(self, definition, formulas):
        """ Check that the groups of the totals exist. """
        group_fields = [group['field'] for group in definition['groups']]
        for formula in formulas:
            for _operation, _path, group_path in formula.totals:
                if group_path and group_path not in group_fields:
                    raise ValidationError(self.env._("A total by “%s” needs a group by that field.", group_path))
                if group_fields.count(group_path) > 1:
                    raise ValidationError(self.env._("There are two groups by “%s”: a formula cannot know which total to use.", group_path))


class FormulaSource(Source):
    """ Another source, with the formulas as fields. """

    def __init__(self, source, formulas, report_name):
        super().__init__(source.env)
        self.source = source
        self.formulas = formulas
        self.today = fields.Date.context_today(self.env.user)
        self.now = fields.Datetime.now()
        self.seconds = 0  # already spent on the formulas
        self.is_evaluating = False
        self.specials = {
            'report_name': report_name, 'company_name': self.env.company.name, 'user_name': self.env.user.name,
        }

    def search_ids(self, data, limit, ids=None):
        return self.source.search_ids(data, limit, ids)

    def load(self, ids, paths):
        return self.source.load(ids, self.formulas.get_fields(paths))

    def iter_values(self, ids, paths):
        if not any(path.startswith('@') for path in paths):
            yield from self.source.iter_values(ids, paths)
            return
        for start in range(0, len(ids), RECORDS_PER_BATCH):
            batch = ids[start:start + RECORDS_PER_BATCH]
            records = self.load(batch, paths)
            for position in range(len(batch)):
                context = FormulaContext(self, records[position:position + 1])
                yield tuple(context.read(path) for path in paths)

    def get_type(self, path):
        return self.formulas.get_type(path) if path.startswith('@') else self.source.get_type(path)

    def read(self, record, path):
        return FormulaContext(self, record).read(path)

    def format(self, path, value, options=None):
        if path.startswith('@'):
            return self.format_value(self.get_type(path), value, options)
        return self.source.format(path, value, options)


class FormulaContext:
    """ Values that the formulas can use for one record.

    :param run: report that is being printed, to know the totals and the special fields
    """

    def __init__(self, source, record, run=None, index=0, group=None):
        self.env = source.env
        self.today = source.today
        self.now = source.now
        self._source = source
        self._record = record
        self._run = run
        self._index = index
        self._group = group
        self._values = {}

    def evaluate(self, formula):
        source = self._source
        if source.is_evaluating:
            # As part of another one
            return self._run_formula(formula)
        source.is_evaluating, start = True, perf_counter()
        try:
            return self._run_formula(formula)
        finally:
            source.is_evaluating = False
            source.seconds += perf_counter() - start
            if source.seconds > MAX_SECONDS:
                raise UserError(self.env._("The formulas of this report take too long to calculate. Simplify them or filter the records."))

    def _run_formula(self, formula):
        try:
            return formula.node.run(self)
        except RecursionError as error:
            raise UserError(self.env._("The formulas of this report have too many levels.")) from error
        except (ArithmeticError, ValueError):
            return None

    def read(self, path):
        """ Return the value of a field or a formula, as :meth:`Source.read` does. """
        if not path.startswith('@'):
            return self._source.source.read(self._record, path) if self._record else None
        if path not in self._values:
            self._values[path] = self.evaluate(self._source.formulas.get(path[1:]))
        return self._values[path]

    # Used by the formulas

    def get_value(self, path):
        value = self.read(path)
        if path.startswith('@'):
            return value
        match self._source.get_type(path):
            case 'char' | 'text':
                return value or ''
            case 'selection':
                return self._source.source.format(path, value) if value else ''
            case 'many2one':
                return value[1] or '' if value else ''
            case 'date' | 'datetime':
                return value or None
        return value

    def get_code(self, path):
        value = self.read(path)
        if self._source.get_type(path) == 'many2one':
            return value[0] if value else None
        return value or ''

    def get_total(self, spec):
        operation, path, group_path = spec
        group = self._run.grouping.root
        if group_path:
            groups = self._run.grouping.groups_by_record
            group = next((
                group for group in (groups[self._index] if self._index < len(groups) else ())
                if self._run.groups[group.level]['field'] == group_path
            ), None)
        values = group.summaries[path, operation] if group else ()
        # The totals of several currencies are not one amount
        return values[0] if len(values) == 1 else None

    def get_special(self, name):
        match name:
            case 'record_number':
                return self._index + 1
            case 'record_count':
                return self._run.record_count
            case 'group_name':
                return self._group.name if self._group else ''
        return self._source.specials[name] or ''

    def to_local(self, value):
        return fields.Datetime.context_timestamp(self.env.user, value) if isinstance(value, datetime) else value

    def from_day(self, day):
        """ Return the moment when a day begins for the user, in UTC. """
        return datetime.combine(day, time.min, tzinfo=self.env.tz).astimezone(UTC).replace(tzinfo=None)

    def format(self, node_type, value, digits):
        options = {} if digits is None else {'decimals': digits}
        return self._source.format_value(FIELD_TYPES[node_type], value, options)
