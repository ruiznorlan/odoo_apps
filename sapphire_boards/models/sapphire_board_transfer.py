# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from odoo import api, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.orm.utils import COLLECTION_TYPES

from .sapphire_board import LOOK_FIELDS
from .sapphire_piece import (
    COLUMNS,
    EMPTY_SPEC,
    MAX_LIMIT,
    OWN_TYPES,
    SPEC_FIELDS,
    is_storable,
)
from .sapphire_piece_filter import AUTHOR_GROUP, SOURCE_PREFIX

FORMAT_VERSION = 1
MAX_LENGTH = 1_000_000
MAX_PIECES = 100
MAX_TASKS = 200
MAX_NAME = 200


class SapphireBoard(models.Model):
    """ Boards as text: to take them to another database, and to start from a template.

    A board has no data of Odoo, only what to ask for. The text can come from anyone, so nothing in it is trusted: each
    piece is created with the access rights and the checks of who imports it, and the ones that fail are left out.
    """
    _inherit = 'sapphire.board'

    # -------------------------------------------------------------------------
    # Export
    # -------------------------------------------------------------------------

    @api.readonly
    def export_board(self):
        """ Return a board as a dictionary, without who can open it, and the names of the pieces that cannot go in it. """
        self.ensure_one()
        self.check_access('read')
        is_author = self.env.user.has_group(AUTHOR_GROUP)
        sources, pieces, left_out = {}, [], []
        for piece in self.piece_ids:
            values = {'name': piece.name, 'options': piece.options or {}, **piece._get_spec(), **{name: piece[name] for name in 'xywh'}}
            source = piece._get_source(piece.model)
            if source or (piece.model or '').startswith(SOURCE_PREFIX):
                if not is_author or not source or not source.has_access('read'):
                    # How a source is calculated is only for the authors
                    left_out.append(piece.name)
                    continue
                values['model'] = sources.setdefault(source, f'{SOURCE_PREFIX}{len(sources) + 1}')
            if piece.piece_type == 'task':
                values['tasks'] = piece.task_ids.sorted('sequence').mapped('name')
            pieces.append(values)
        data = {
            'sapphire_boards': FORMAT_VERSION,
            'name': self.name,
            'period': self.period,
            'refresh_minutes': self.refresh_minutes,
            **{name: self[name] for name in LOOK_FIELDS},
            'filters': [item for item in self.filters or [] if self._get_filter_field(item)],
            'pieces': pieces,
        }
        if sources:
            data['sources'] = [{
                'key': key,
                'name': source.name,
                'source_type': source.source_type,
                'text': source.query if source.source_type == 'sql' else source.code,
                'columns': [{name: column[name] for name in ('name', 'label', 'column_type')} for column in source.column_ids],
            } for source, key in sources.items()]
        return {'data': data, 'left_out': left_out}

    # -------------------------------------------------------------------------
    # Import
    # -------------------------------------------------------------------------

    @api.model
    def import_board(self, content, accepts_sources=False):
        """ Create a board from the text of an exported one.

        :param bool accepts_sources: whether an advanced author has read the SQL and the Python that it brings
        :return: the id of the board with the ``notes`` of what was left out or has to be checked, or the ``sources`` to read before
        """
        self.browse().check_access('create')
        if not isinstance(content, str) or len(content) > MAX_LENGTH:
            raise UserError(self.env._("The file is too big to be a board."))
        try:
            data = json.loads(content, parse_constant=self._refuse_constant)
        except (ValueError, RecursionError):
            raise UserError(self.env._("The file is not a board of Sapphire Boards.")) from None
        self._check_import(data)
        sources = data.get('sources') or []
        if sources and accepts_sources is not True and self.env.user.has_group(AUTHOR_GROUP):
            # It would run with the access rights of who opens the board, that is first of all who imports it
            return {'sources': [{name: source[name] for name in ('name', 'source_type', 'text')} for source in sources]}
        board, notes = self._create_from_data(data)
        return {'id': board.id, 'notes': notes}

    @staticmethod
    def _refuse_constant(name):
        raise ValueError(name)

    @api.model
    def _check_import(self, data):
        """ Check the structure of an imported board. What each value means is checked when it is created. """
        def is_text(value, length=MAX_LENGTH):
            return isinstance(value, str) and len(value) <= length and is_storable(value)

        def is_list(value, length):
            return isinstance(value, list) and len(value) <= length and all(isinstance(item, dict) for item in value)

        if not isinstance(data, dict) or type(data.get('sapphire_boards')) is not int:
            raise UserError(self.env._("The file is not a board of Sapphire Boards."))
        if data['sapphire_boards'] != FORMAT_VERSION:
            raise UserError(self.env._("The board was exported with another version of Sapphire Boards. Update the module first."))
        sources = data.get('sources') or []
        is_valid = (
            is_text(data.get('name'), MAX_NAME) and data['name'].strip()
            and is_list(data.get('pieces'), MAX_PIECES)
            and is_list(data.get('filters') or [], MAX_PIECES)
            and is_list(sources, MAX_PIECES)
            and all(
                all(is_text(source.get(name), MAX_NAME) for name in ('key', 'name')) and is_text(source.get('text'))
                and source.get('source_type') in ('sql', 'python') and is_list(source.get('columns') or [], MAX_PIECES)
                for source in sources
            )
            and all(is_text(piece.get('name'), MAX_NAME) and piece['name'].strip() for piece in data['pieces'])
        )
        if not is_valid:
            raise UserError(self.env._("The file is damaged: it is not a complete board."))

    @api.model
    def _create_from_data(self, data):
        """ Create a board, and return it with what was left out and why. """
        notes = []
        periods = dict(self._fields['period'].selection)
        minutes = data.get('refresh_minutes')
        look = {name: data[name] for name in LOOK_FIELDS if isinstance(data.get(name), bool if name.startswith('has_') else str)}
        if look.get('style') not in dict(self._fields['style'].selection):
            look.pop('style', None)
        board = self.create({
            'name': data['name'].strip(),
            'period': data['period'] if isinstance(data.get('period'), str) and data['period'] in periods else 'all',
            'refresh_minutes': minutes if type(minutes) is int and 0 <= minutes <= 1440 else 0,
            **look,
        })
        sources = self._create_sources(data.get('sources') or [], notes)
        for piece in data['pieces']:
            try:
                with self.env.cr.savepoint():
                    new = self.env['sapphire.piece'].create({**self._get_piece_values(piece, sources), 'board_id': board.id})
                    if new._has_fixed_records():
                        notes.append(self.env._(
                            "“%s” filters by some records of the database it comes from: check its filter, as here they can be others.",
                            new.name,
                        ))
            except (UserError, ValueError, TypeError, OverflowError) as error:
                notes.append(self.env._("“%(name)s” was left out: %(reason)s", name=piece['name'], reason=error))
        filters = []
        for item in data.get('filters') or []:
            if item in filters:
                continue
            if item.keys() == {'model', 'field'} and self._get_filter_field(item):
                filters.append(item)
            else:
                notes.append(self.env._("The filter by “%s” was left out.", str(item.get('field'))[:MAX_NAME]))
        board.filters = filters
        return board, notes

    @api.model
    def _create_sources(self, items, notes):
        """ Return the new sources by their key in the imported board. Nobody else can use them until their author says so. """
        if not items or not self.env.user.has_group(AUTHOR_GROUP):
            return {}
        types = dict(self.env['sapphire.source.column']._fields['column_type'].selection)
        sources = {}
        for item in items:
            try:
                with self.env.cr.savepoint():
                    columns = [
                        {name: column[name] for name in ('name', 'label', 'column_type')} for column in item.get('columns') or []
                    ]
                    if not all(isinstance(value, str) for column in columns for value in column.values()) or not all(
                        column['column_type'] in types for column in columns
                    ):
                        raise ValidationError(self.env._("Its columns are not valid."))
                    sources[item['key']] = self.env['sapphire.source'].create({
                        'name': item['name'],
                        'source_type': item['source_type'],
                        'query' if item['source_type'] == 'sql' else 'code': item['text'],
                        'column_ids': [(0, 0, {**column, 'sequence': index}) for index, column in enumerate(columns)],
                    })
            except KeyError:
                notes.append(self.env._("The source “%s” was left out: its columns are not valid.", item['name']))
            except (UserError, ValueError, TypeError, OverflowError) as error:
                notes.append(self.env._("The source “%(name)s” was left out: %(reason)s", name=item['name'], reason=error))
        return sources

    @api.model
    def _get_piece_values(self, piece, sources):
        """ Return the values to create an imported piece, only with those that a piece has and of the right type.

        :raise UserError: if one of them is not valid
        """
        spec = {name: piece.get(name, default) for name, default in EMPTY_SPEC.items()}
        spec['model'] = piece.get('model', False)
        place = {name: piece.get(name) for name in 'xywh'}
        numbers = [spec['limit'], *place.values()]
        is_valid = (
            all(type(value) is int for value in numbers)
            and 0 <= spec['limit'] <= MAX_LIMIT
            and type(spec['goal']) in (int, float)
            and all(value is False or value is None or isinstance(value, str) for name, value in spec.items() if name not in ('limit', 'goal'))
            and place['x'] >= 0 and 0 <= place['y'] <= 10000 and 1 <= place['w'] <= COLUMNS - place['x'] and 1 <= place['h'] <= 200
        )
        if not is_valid:
            raise ValidationError(self.env._("The piece has a value that is not valid."))
        # Before creating it, as PostgreSQL would refuse some of them with an error of its own
        self.env['sapphire.piece']._check_option_values(piece.get('options'))
        values = {name: spec[name] or EMPTY_SPEC.get(name, False) for name in SPEC_FIELDS}
        values.update(place, name=piece['name'].strip(), options=piece.get('options') or {})
        if values['piece_type'] in OWN_TYPES:
            values['model'] = False
            tasks = piece.get('tasks') or []
            if not isinstance(tasks, list) or len(tasks) > MAX_TASKS or not all(isinstance(task, str) and task.strip() for task in tasks):
                raise ValidationError(self.env._("The tasks are not valid."))
            values['task_ids'] = [(0, 0, {'name': task[:MAX_NAME], 'sequence': index}) for index, task in enumerate(tasks)]
        elif (values['model'] or '').startswith(SOURCE_PREFIX):
            # Never the number that is written: it would be another source of this database
            if values['model'] not in sources:
                raise AccessError(self.env._("Only advanced authors can bring sources in SQL or Python."))
            values['model'] = sources[values['model']]._get_key()
        return values

    # -------------------------------------------------------------------------
    # Templates
    # -------------------------------------------------------------------------

    @api.model
    def _get_templates(self):
        """ Return boards that are ready to use. Other modules add here those of their application.

        Each one has an ``id``, a ``name``, a ``description`` and the ``pieces``, as in an exported board, and it can have its
        ``period`` and its ``filters``.
        """
        return []

    @api.model
    @api.readonly
    def get_templates(self):
        """ Return the templates that have something to show to the user. """
        return [
            {name: template[name] for name in ('id', 'name', 'description')}
            for template in self._get_templates()
            if any(piece['model'] in self.env and self.env[piece['model']].has_access('read') for piece in template['pieces'])
        ]

    @api.model
    def create_from_template(self, template_id):
        """ Create a board from a template and return its id. """
        template = next((template for template in self._get_templates() if template['id'] == template_id), None)
        if not template:
            raise UserError(self.env._("The template is no longer available."))
        board, _notes = self._create_from_data(template)
        return board.id


class SapphirePiece(models.Model):
    _inherit = 'sapphire.piece'

    def _has_fixed_records(self):
        """ Return whether the filter of a piece has the id of a record, that is another one in another database. """
        self.ensure_one()
        if not self.model or self._get_source(self.model):
            return False
        Model = self.env[self.model]
        for condition in self._eval_domain(Model, self.domain).iter_conditions():
            field = self._get_field(Model, condition.field_expr)
            values = condition.value if isinstance(condition.value, COLLECTION_TYPES) else [condition.value]
            if (field.relational or field.name == 'id') and any(type(value) is int for value in values):
                return True
        return False
