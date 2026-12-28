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
from odoo.tools.misc import format_date, format_datetime, formatLang

from .definition import field_paths, parse_domain, summary_specs

NUMERIC_TYPES = {'integer', 'float', 'monetary'}
DATE_TYPES = {'date', 'datetime'}
SUPPORTED_TYPES = NUMERIC_TYPES | DATE_TYPES | {
    'boolean', 'char', 'many2one', 'selection', 'text',
}
RECORDS_PER_BATCH = 1000


class DataSource:
    def __init__(self, env, model_name, paths):
        if model_name not in env:
            raise UserError(env._("The data model of this report is not available."))
        self.env = env
        self.model = env[model_name]
        self.model.check_access('read')
        self._fields = {}
        for path in paths:
            crossed = resolve_path(self.model, path)
            for field in crossed:
                env[field.model_name].check_field_access(field, 'read')
            self._fields[path] = crossed[-1]
        self._formatters = {path: self._make_formatter(field) for path, field in self._fields.items()}
        self._currency_names = {
            path: field.get_currency_field(env[field.model_name])
            for path, field in self._fields.items()
            if field.type == 'monetary'
        }

    def search_ids(self, data, limit):
        """ Return the ids of the records that match the filter, in order. """
        domain = parse_domain(self.env, data['domain'])
        order = ', '.join(f"{item['field']} {item['direction']}" for item in data['order'])
        # Always the same order: each page of the preview searches again
        order = f'{order or self.model._order}, id'
        try:
            with self.env.cr.savepoint(flush=False):
                return self.model.search(domain, limit=limit, order=order).ids
        except (DataError, ValueError) as error:
            # A value that does not match the type of its field
            raise UserError(self.env._("The filter of the report is not valid.")) from error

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

    def is_numeric(self, path):
        return self.get_type(path) in NUMERIC_TYPES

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

    def format(self, path, value):
        """ Return a value obtained with :meth:`read` as the text to print. """
        return '' if value is None else self._formatters[path](value)

    def format_integer(self, value):
        return formatLang(self.env, value, digits=0)

    def format_decimal(self, value):
        return formatLang(self.env, value, digits=2)

    def _make_formatter(self, field):
        env = self.env
        match field.type:
            case 'integer':
                return lambda value: formatLang(env, value, digits=0)
            case 'float':
                digits = (field.get_digits(env) or (16, 2))[1]
                return lambda value: formatLang(env, value, digits=digits)
            case 'monetary':
                currencies = env['res.currency']
                return lambda value: formatLang(
                    env, value[0], currency_obj=currencies.browse(value[1]) if value[1] else None,
                )
            case 'boolean':
                labels = {True: env._("Yes"), False: env._("No")}
                return lambda value: labels[bool(value)]
            case 'date':
                return lambda value: format_date(env, value) if value else ''
            case 'datetime':
                return lambda value: format_datetime(env, value, dt_format='short') if value else ''
            case 'selection':
                labels = dict(field._description_selection(env))
                return lambda value: str(labels.get(value, value or ''))
            case 'many2one':
                return lambda value: value[1] or ''
            case _:
                return lambda value: value or ''


def resolve_path(model, path):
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
    if field.type not in SUPPORTED_TYPES:
        raise ValidationError(env._("The field “%s” has a type that reports cannot print yet.", path))
    return [*fields, field]


def check_definition_fields(model, definition):
    """ Check that the fields of a normalized definition exist and are used properly.

    :raise ValidationError: at the first one that is not right
    """
    env = model.env
    for path in field_paths(definition):
        resolve_path(model, path)
    for path, operation in summary_specs(definition):
        field_type = resolve_path(model, path)[-1].type
        if (
            (operation in ('sum', 'average') and field_type not in NUMERIC_TYPES)
            or (operation in ('minimum', 'maximum') and field_type not in NUMERIC_TYPES | DATE_TYPES)
        ):
            raise ValidationError(env._("The field “%s” cannot be summarized with that operation.", path))
    for group in definition['groups']:
        field_type = resolve_path(model, group['field'])[-1].type
        if group['interval'] and field_type not in DATE_TYPES:
            raise ValidationError(env._("Only dates can be grouped by interval."))
    for item in definition['data']['order']:
        field = model._fields.get(item['field'])
        if field is None or not field.store or not field.column_type:
            raise ValidationError(env._("The records cannot be sorted by the field “%s”.", item['field']))
    try:
        Domain(parse_domain(env, definition['data']['domain'])).validate(model)
    except (ValueError, TypeError, KeyError) as error:
        raise ValidationError(env._("The filter of the report is not valid.")) from error
