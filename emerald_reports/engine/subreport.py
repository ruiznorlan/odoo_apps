# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Reports printed inside another one.

A linked subreport has, for each record of the main report, the ones that share the values
of its links. They are searched for once, with the values of all the records. Only the
links with a parameter or with the document of a query need one execution for each value.
"""

from collections import defaultdict
from time import perf_counter

from odoo.exceptions import UserError
from odoo.fields import Datetime, Domain

from .definition import RECORD_TARGET
from .references import is_field

MAX_EXECUTIONS = 200  # of each subreport, when they cannot be done at once
# What can be compared: {type: class}
CLASSES = {
    'integer': 'number', 'float': 'number', 'many2one': 'number', 'char': 'text', 'text': 'text', 'selection': 'text',
    'date': 'date', 'datetime': 'datetime', 'boolean': 'boolean',
}
RECORD_TYPES = {'integer', 'many2one'}  # that can be the document of a query


def can_link(target, target_type, value_type):
    """ Return whether a value can be compared with a field or a parameter of a subreport, or be its document. """
    if target == RECORD_TARGET:
        return value_type in RECORD_TYPES
    if target.startswith('?') and value_type == 'datetime':
        return target_type == 'date'
    return value_type in CLASSES and CLASSES[value_type] == CLASSES.get(target_type)


class Subreport:
    """ The executions of a report that an object of another one prints.

    :param ReportRun run: the main report
    :param open_report: function that returns a :class:`ReportRun` of the subreport, without pages.
        It takes the ``domain`` and the ``link_paths`` of the links with a field, the values of the
        ``parameters`` and the ``record_id`` of the document of its query.
    """

    def __init__(self, run, element, open_report):
        self.run = run
        self.env = run.env
        self.element = element
        self.links = element['links']
        self._open_report = open_report
        self._field_links = [link for link in self.links if is_field(link['target']) and link['target'] != RECORD_TARGET]
        self._is_one_search = len(self._field_links) == len(self.links)
        self._keys = None
        self._ids_by_key = None
        self._runs = {}

    def get_run(self, index):
        """ Return the execution for a record of the main report, or ``None`` if there is nothing to print. """
        key = self._get_key(index) if self.links else ()
        if None in key:
            return None
        if key not in self._runs:
            self._runs[key] = self._make_run(key)
        return self._runs[key]

    def get_options(self, index):
        """ Return the ``(parameters, record ids)`` to open the subreport on its own. Without links, ``None`` are all the records. """
        run = self.get_run(index)
        key = self._get_key(index) if self.links else ()
        parameters = self._get_options(key)['parameters']
        record_id = self._get_options(key)['record_id']
        if record_id:
            return parameters, [record_id]
        return parameters, (run.ids if run else []) if self._field_links or None in key else None

    def _get_key(self, index):
        if self._keys is None:
            paths = list(dict.fromkeys(link['value'] for link in self.links))
            source = self.run.source
            for link in self.links:
                field_type = source.get_type(link['value'])
                if field_type not in CLASSES or (link['target'] == RECORD_TARGET and field_type not in RECORD_TYPES):
                    raise UserError(self.env._("“%s” cannot be linked with a subreport.", link['value']))
            positions = [paths.index(link['value']) for link in self.links]
            types = [source.get_type(link['value']) for link in self.links]
            self._keys = [
                tuple(
                    self._convert(link['target'], _make_key(row[position], field_type), field_type)
                    for link, position, field_type in zip(self.links, positions, types, strict=True)
                )
                for row in source.iter_values(self.run.ids, paths)
            ]
        return self._keys[index] if index < len(self._keys) else (None,)

    def _convert(self, target, value, field_type):
        if target == RECORD_TARGET:
            # There is no document with the id 0
            return value or None
        if value and target.startswith('?') and field_type == 'datetime':
            # The parameters are days, for whoever opens the report
            return Datetime.context_timestamp(self.env.user, value).date()
        return value

    def _open(self, **options):
        start = perf_counter()
        run = self._open_report(self.element['report_id'], **options)
        self.run.add_execution(run, perf_counter() - start)
        self._check_types(run)
        return run

    def _get_options(self, key):
        """ Return what is not a field: the values of the parameters and the document. """
        parameters, record_id = {}, None
        for link, value in zip(self.links, key, strict=False):
            if link['target'] == RECORD_TARGET:
                record_id = value
            elif not is_field(link['target']):
                parameters[link['target'][1:]] = value.isoformat() if hasattr(value, 'isoformat') else value
        return {'parameters': parameters, 'record_id': record_id}

    def _make_run(self, key):
        if self._is_one_search and self.links:
            run, ids_by_key = self._search()
            return run.restrict(ids_by_key[key]) if key in ids_by_key else None
        if len(self._runs) >= MAX_EXECUTIONS:
            raise UserError(self.env._(
                "A subreport would have to be executed more than %s times. Link it by a field, or filter the records.", MAX_EXECUTIONS,
            ))
        links = [link for link in self.links if link in self._field_links]
        values = dict(zip((link['target'] for link in self.links), key, strict=True))
        run = self._open(
            **self._get_options(key), link_paths=[link['target'] for link in links],
            domain=Domain.AND([Domain(link['target'], '=', values[link['target']]) for link in links]),
        )
        return run.restrict(run.ids) if run.ids else None

    def _search(self):
        """ Return the execution with the records of every value of the links, and their ids by value. """
        if self._ids_by_key is None:
            self._get_key(0)
            targets = [link['target'] for link in self.links]
            values = [sorted({key[position] for key in self._keys if None not in key}) for position in range(len(targets))]
            run = self._open(
                link_paths=targets, parameters=None, record_id=None,
                domain=Domain.AND([Domain(target, 'in', items) for target, items in zip(targets, values, strict=True)]),
            )
            types = [run.source.get_type(target) for target in targets]
            ids_by_key = defaultdict(list)
            for record_id, row in zip(run.ids, run.source.iter_values(run.ids, targets), strict=True):
                ids_by_key[tuple(_make_key(value, field_type) for value, field_type in zip(row, types, strict=True))].append(record_id)
            run.preload()
            self._ids_by_key = run, dict(ids_by_key)
        return self._ids_by_key

    def _check_types(self, run):
        for link in self._field_links:
            if CLASSES.get(run.source.get_type(link['target'])) != CLASSES[self.run.source.get_type(link['value'])]:
                raise UserError(self.env._(
                    "“%(value)s” cannot be linked with “%(target)s”: they are of different types.", value=link['value'], target=link['target'],
                ))


def _make_key(value, field_type):
    """ Return a value to compare, or ``None`` if there is none. """
    if field_type == 'boolean':
        return bool(value)
    if value is None or value is False or (isinstance(value, str) and not value):
        return None
    if field_type == 'many2one':
        return value[0]
    if field_type == 'float' and value == int(value):
        return int(value)
    return value
