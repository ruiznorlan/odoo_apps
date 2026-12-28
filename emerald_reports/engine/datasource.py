# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Read and format the values of a report.

Records are read through the ORM as the user running the report: access rights,
record rules, field groups and active companies apply as in any other view.
"""

from collections import defaultdict

from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import format_date, format_datetime, formatLang

NUMERIC_TYPES = {'integer', 'float', 'monetary'}
SUPPORTED_TYPES = NUMERIC_TYPES | {
    'boolean', 'char', 'date', 'datetime', 'many2one', 'selection', 'text',
}


class DataSource:
    def __init__(self, env, model_name, paths):
        if model_name not in env:
            raise UserError(env._("The data model of this report is not available."))
        self.env = env
        self.model = env[model_name]
        self.model.check_access('read')
        self._readers = {path: self._make_reader(path) for path in paths}
        self._numeric = {
            path for path in paths if resolve_path(self.model, path)[-1].type in NUMERIC_TYPES
        }
        # Fields to fetch on each model crossed by the paths: {('partner_id',): ['name', 'country_id']}
        self._names_by_parent = defaultdict(list)
        for path in paths:
            names = path.split('.')
            for depth, name in enumerate(names):
                if name not in self._names_by_parent[tuple(names[:depth])]:
                    self._names_by_parent[tuple(names[:depth])].append(name)

    def search_ids(self, limit):
        return self.model.search([], limit=limit).ids

    def load(self, ids):
        """ Return the records, with the fields of the report already fetched.

        Fetching also checks the access to the related records. Reading them
        attribute by attribute would not: the ORM returns what is in the cache,
        and printing the name of a record loads the others as superuser.

        :raise AccessError: if the user cannot read one of the related records
        """
        records = self.model.browse(ids)
        # Shorter paths first, as each one is the way to the next
        for parents, names in sorted(self._names_by_parent.items(), key=lambda item: len(item[0])):
            related = records
            for parent in parents:
                related = related[parent]
            related.check_access('read')
            related.fetch(names)
        return records

    def is_numeric(self, path):
        return path in self._numeric

    def format(self, record, path):
        """ Return the value of ``path`` as the text to print. """
        *parents, name = path.split('.')
        for parent in parents:
            record = record[parent]
        return self._readers[path](record, name) if record else ''

    def _make_reader(self, path):
        """ Check the access to ``path`` and return the function that formats it. """
        env = self.env
        fields = resolve_path(self.model, path)
        for field in fields:
            env[field.model_name].check_field_access(field, 'read')
        field = fields[-1]

        match field.type:
            case 'integer':
                return lambda record, name: formatLang(env, record[name], digits=0)
            case 'float':
                digits = (field.get_digits(env) or (16, 2))[1]
                return lambda record, name: formatLang(env, record[name], digits=digits)
            case 'monetary':
                currency_name = field.get_currency_field(env[field.model_name])
                return lambda record, name: formatLang(
                    env, record[name], currency_obj=record[currency_name] if currency_name else None,
                )
            case 'boolean':
                labels = {True: env._("Yes"), False: env._("No")}
                return lambda record, name: labels[bool(record[name])]
            case 'date':
                return lambda record, name: format_date(env, record[name]) if record[name] else ''
            case 'datetime':
                return lambda record, name: format_datetime(env, record[name], dt_format='short') if record[name] else ''
            case 'selection':
                return lambda record, name: field.convert_to_export(record[name], record)
            case 'many2one':
                # Same name, and same visibility, as in any other view
                return lambda record, name: (field.convert_to_read(record[name], record) or (0, ''))[1] or ''
            case _:
                return lambda record, name: record[name] or ''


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
