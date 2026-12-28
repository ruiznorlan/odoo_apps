# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Read and format the values of a report.

Records are read through the ORM as the user running the report: access rights,
record rules, field groups and active companies apply as in any other view.
"""

from collections import defaultdict

from psycopg2 import DataError

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.misc import NON_BREAKING_SPACE

from .definition import (
    attachment_ids,
    field_paths,
    image_paths,
    parse_domain,
    pivot_elements,
    pivot_groups,
    pivot_paths,
    pivot_specs,
    subreport_elements,
    summary_specs,
)
from .formats import format_day, format_moment, format_number

NUMERIC_TYPES = {'integer', 'float', 'monetary'}
DATE_TYPES = {'date', 'datetime'}
SUPPORTED_TYPES = NUMERIC_TYPES | DATE_TYPES | {
    'boolean', 'char', 'many2one', 'selection', 'text',
}
IMAGE_TYPES = {'binary'}
RECORDS_PER_BATCH = 1000


class Source:
    """ Where the values of a report come from.

    What :meth:`load` returns behaves as a list of records: a slice with one of them
    is what :meth:`read` takes, and it is false if there is none.
    """

    def __init__(self, env):
        self.env = env
        self._currencies = {}

    def check_definition(self, definition):
        """ Check that the fields of a normalized definition exist and are used properly.

        :raise ValidationError: at the first one that is not right
        """
        raise NotImplementedError

    def search_ids(self, data, limit, ids=None, domain=None):
        """ Return what identifies each record to print, in order. """
        raise NotImplementedError

    def get_hierarchy(self, path, ids):
        """ Return ``{id: (id of its parent or None, name)}`` of the values of a relation, with all their ancestors. """
        raise NotImplementedError

    def load(self, ids, paths):
        """ Return the given records, ready to read the given fields. """
        raise NotImplementedError

    def iter_values(self, ids, paths):
        """ Yield the tuple of values of ``paths`` for each record. """
        raise NotImplementedError

    def get_type(self, path):
        raise NotImplementedError

    def read(self, record, path):
        """ Return the value of a field: ``(amount, currency id)`` if it is monetary. """
        raise NotImplementedError

    def format(self, path, value, options=None):
        """ Return a value obtained with :meth:`read` as the text to print. """
        raise NotImplementedError

    def is_numeric(self, path):
        return self.get_type(path) in NUMERIC_TYPES

    def format_summary(self, path, operation, value, options=None):
        """ Return a value calculated by :class:`Grouping` as the text to print. """
        if operation == 'count':
            return format_number(self.env, value, 0, options)
        if operation == 'average' and self.get_type(path) == 'integer':
            return format_number(self.env, value, 2, options)
        return self.format(path, value, options)

    def format_percentage(self, value, options=None):
        text = format_number(self.env, value, 2, options)
        return f'{text}{NON_BREAKING_SPACE}%' if text and (options or {}).get('symbol', True) else text

    def format_value(self, field_type, value, options=None):
        """ Return as text a value that does not come from a field of Odoo. """
        if value is None:
            return ''
        env = self.env
        match field_type:
            case 'integer':
                return format_number(env, value, 0, options)
            case 'float':
                return format_number(env, value, 0 if isinstance(value, int) else 2, options)
            case 'monetary':
                amount, currency_id = value
                if currency_id not in self._currencies:
                    # Once each, as a query can return any id
                    self._currencies[currency_id] = env['res.currency'].browse(currency_id or ()).exists()
                return format_number(env, amount, 2, options, self._currencies[currency_id])
            case 'boolean':
                return env._("Yes") if value else env._("No")
            case 'date':
                return format_day(env, value, options)
            case 'datetime':
                return format_moment(env, value, options)
        return value

    def format_integer(self, value):
        return format_number(self.env, value, 0)


class DataSource(Source):
    """ The records of a model, with the access rights of the user. """

    def __init__(self, env, model_name, paths, images=()):
        if model_name not in env:
            raise UserError(env._("The data model of this report is not available."))
        super().__init__(env)
        self.model = env[model_name]
        self.model.check_access('read')
        self._fields = {}
        for path in [*paths, *images]:
            crossed = resolve_path(self.model, path, IMAGE_TYPES if path in images else SUPPORTED_TYPES)
            for field in crossed:
                env[field.model_name].check_field_access(field, 'read')
            self._fields[path] = crossed[-1]
        self._formatters = {path: self._make_formatter(field) for path, field in self._fields.items() if path not in images}
        self._currency_names = {
            path: field.get_currency_field(env[field.model_name])
            for path, field in self._fields.items()
            if field.type == 'monetary'
        }

    def check_definition(self, definition):
        check_definition_fields(self.model, definition)

    def search_ids(self, data, limit, ids=None, domain=None):
        """ Return the ids of the records that match the filter, in order.

        :param list ids: records to choose from, all of them by default
        :param Domain domain: more conditions, those of the parameters
        """
        domain = Domain(parse_domain(self.env, data['domain'])) & (domain or Domain.TRUE)
        if ids is not None:
            domain &= Domain('id', 'in', ids)
            if active_name := self.model._active_name:
                # Whoever selects archived records wants to print them
                domain &= Domain(active_name, 'in', [True, False])
        order = ', '.join(f"{item['field']} {item['direction']}" for item in data['order'])
        # Always the same order: each page of the preview searches again
        order = f'{order or self.model._order}, id'
        try:
            with self.env.cr.savepoint(flush=False):
                return self.model.search(domain, limit=limit, order=order).ids
        except (DataError, ValueError) as error:
            # A value that does not match the type of its field
            raise UserError(self.env._("The filter of the report is not valid.")) from error

    def get_hierarchy(self, path, ids):
        """ The ancestors that the user cannot read are ignored, as if there were none. """
        model = self.env[self._fields[path].comodel_name]
        result, seen = {}, set()
        pending = model.browse(ids)
        is_ancestor = False
        while pending:
            seen.update(pending.ids)
            records = pending._filtered_access('read') if is_ancestor else pending
            for record in records:
                # The names of the values have already been read, whatever the access to them is
                parent = record.sudo()[model._parent_name]
                result[record.id] = parent.id or None, record.sudo().display_name or ''
            pending = model.browse(sorted({parent for parent, _name in result.values() if parent} - seen))
            is_ancestor = True
        # Only the ones that have been found
        return {
            record_id: (parent if parent in result else None, name) for record_id, (parent, name) in result.items()
        }

    def load(self, ids, paths):
        """ Return the records, with the given field paths already fetched.

        Fetching also checks the access to the related records. Reading them
        attribute by attribute would not: the ORM returns what is in the cache,
        and printing the name of a record loads the others as superuser.

        :raise AccessError: if the user cannot read one of the related records
        """
        # Fields to fetch on each model crossed by the paths: {('partner_id',): ['name', 'country_id']}
        names_by_parent = defaultdict(dict)
        for path in paths:
            names = path.split('.')
            for depth, name in enumerate(names):
                names_by_parent[tuple(names[:depth])][name] = True
        records = self.model.browse(ids)
        # Shorter paths first, as each one is the way to the next
        for parents, names in sorted(names_by_parent.items(), key=lambda item: len(item[0])):
            related = records
            for parent in parents:
                related = related[parent]
            related.check_access('read')
            related.fetch(list(names))
        return records

    def iter_values(self, ids, paths):
        """ Yield the tuple of values of ``paths`` for each record. """
        for start in range(0, len(ids), RECORDS_PER_BATCH):
            for record in self.load(ids[start:start + RECORDS_PER_BATCH], paths):
                yield tuple(self.read(record, path) for path in paths)

    def get_type(self, path):
        return self._fields[path].type

    def read(self, record, path):
        """ Return the value of ``path``, or ``None`` if there is no related record.

        Many2one values are ``(id, name)`` and monetary ones ``(amount, currency id)``.
        """
        *parents, name = path.split('.')
        for parent in parents:
            record = record[parent]
        if not record:
            return None
        field = self._fields[path]
        if field.type == 'many2one':
            # Same name, and same visibility, as in any other view
            return field.convert_to_read(record[name], record) or None
        if field.type == 'monetary':
            currency_name = self._currency_names[path]
            return record[name], (record[currency_name].id if currency_name else False)
        return record[name]

    def format(self, path, value, options=None):
        """ Return a value obtained with :meth:`read` as the text to print. """
        return '' if value is None else self._formatters[path](value, options)

    def _make_formatter(self, field):
        env = self.env
        match field.type:
            case 'integer':
                return lambda value, options: format_number(env, value, 0, options)
            case 'float':
                digits = (field.get_digits(env) or (16, 2))[1]
                return lambda value, options: format_number(env, value, digits, options)
            case 'monetary':
                currencies = env['res.currency']
                return lambda value, options: format_number(env, value[0], 2, options, currencies.browse(value[1] or ()))
            case 'boolean':
                labels = {True: env._("Yes"), False: env._("No")}
                return lambda value, options: labels[bool(value)]
            case 'date':
                return lambda value, options: format_day(env, value, options) if value else ''
            case 'datetime':
                return lambda value, options: format_moment(env, value, options) if value else ''
            case 'selection':
                labels = dict(field._description_selection(env))
                return lambda value, options: str(labels.get(value, value or ''))
            case 'many2one':
                return lambda value, options: value[1] or ''
            case _:
                return lambda value, options: value or ''


def has_hierarchy(model):
    """ Whether the records of a model depend on others of the same model.

    Some of them, such as the users, inherit the parent of another model.
    """
    field = model._fields.get(model._parent_name)
    return field is not None and field.type == 'many2one' and field.comodel_name == model._name


def resolve_path(model, path, types=SUPPORTED_TYPES):
    """ Return the fields crossed by ``path``, starting from ``model``.

    :raise ValidationError: if the path cannot be printed in a report
    """
    env = model.env
    fields = []
    *parents, last = path.split('.')
    for name in parents:
        field = model._fields.get(name)
        if field is None or field.type != 'many2one':
            raise ValidationError(env._("The field “%(path)s” does not exist in %(model)s.", path=path, model=model._description))
        fields.append(field)
        model = env[field.comodel_name]
    field = model._fields.get(last)
    if field is None:
        raise ValidationError(env._("The field “%(path)s” does not exist in %(model)s.", path=path, model=model._description))
    if field.type not in types:
        raise ValidationError(env._("The field “%s” has a type that reports cannot print yet.", path))
    return [*fields, field]


def check_attachments(env, definition):
    if ids := attachment_ids(definition):
        # The users of the report could not read the attachments of other documents
        attachments = env['ir.attachment'].sudo().browse(ids).exists()
        if any(attachment.res_model != 'emerald.report' for attachment in attachments):
            raise ValidationError(env._("The image does not belong to a report. Upload it again."))


def check_formulas(env, definition, get_type):
    """ Check the formulas and that the printed fields exist. Return the :class:`FormulaSet`. """
    from .formula_source import FormulaSet  # noqa: PLC0415 it needs the classes of this file
    formulas = FormulaSet(env, definition, get_type)
    for path in [*field_paths(definition), *pivot_paths(definition)]:
        formulas.get_type(path)
    formulas.check_groups(definition, summary_specs(definition))
    for element in subreport_elements(definition):
        for link in element['links']:
            if formulas.uses_totals(link['value']):
                raise ValidationError(env._("“%s” uses totals: it cannot be linked with a subreport.", link['value']))
    return formulas


def check_operations(env, definition, get_type):
    """ Check that each summary and group suits the type of its field. """
    pivots = pivot_elements(definition)
    for path, operation in [
        *(spec for element in pivots for spec in pivot_specs(element)),
        *summary_specs(definition), *((total['field'], total['operation']) for total in definition['running_totals']),
    ]:
        field_type = get_type(path)
        if (
            (operation in ('sum', 'average') and field_type not in NUMERIC_TYPES)
            or (operation in ('minimum', 'maximum') and field_type not in NUMERIC_TYPES | DATE_TYPES)
        ):
            raise ValidationError(env._("The field “%s” cannot be summarized with that operation.", path))
    for element in pivots:
        if element['type'] == 'chart' and element['value']['operation'] != 'count' and get_type(element['value']['field']) not in NUMERIC_TYPES:
            raise ValidationError(env._("A chart cannot draw the field “%s”: it is not a number.", element['value']['field']))
    pivot_dimensions = [group for element in pivots for rows, column in [pivot_groups(element)] for group in (*rows, column) if group]
    for group in [*definition['groups'], *pivot_dimensions]:
        field_type = get_type(group['field'])
        if group['interval'] and field_type not in DATE_TYPES:
            raise ValidationError(env._("Only dates can be grouped by interval."))
        if group['hierarchical'] and field_type != 'many2one':
            raise ValidationError(env._("“%s” is not a relation with a hierarchy.", group['field']))


def check_definition_fields(model, definition):
    """ Check that the fields of a normalized definition exist and are used properly.

    :raise ValidationError: at the first one that is not right
    """
    from .parameters import check_parameters, check_rules  # noqa: PLC0415 it needs the functions of this file
    env = model.env
    formulas = check_formulas(env, definition, lambda path: resolve_path(model, path)[-1].type)
    for path in image_paths(definition):
        resolve_path(model, path, IMAGE_TYPES)
    check_attachments(env, definition)
    check_operations(env, definition, formulas.get_type)
    for group in definition['groups']:
        if group['hierarchical']:
            if not has_hierarchy(env[resolve_path(model, group['field'])[-1].comodel_name]):
                raise ValidationError(env._("“%s” is not a relation with a hierarchy.", group['field']))
    check_parameters(env, definition)
    check_rules(model, definition)
    for item in definition['data']['order']:
        field = model._fields.get(item['field'])
        if field is None or not field.store or not field.column_type:
            raise ValidationError(env._("The records cannot be sorted by the field “%s”.", item['field']))
    try:
        Domain(parse_domain(env, definition['data']['domain'])).validate(model)
    except (ValueError, TypeError, KeyError) as error:
        raise ValidationError(env._("The filter of the report is not valid.")) from error
