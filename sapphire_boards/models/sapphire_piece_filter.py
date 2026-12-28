# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools import format_date
from odoo.tools.misc import get_lang

DATE_TYPES = ('date', 'datetime')
STEPS = {
    'day': relativedelta(days=1),
    'week': relativedelta(weeks=1),
    'month': relativedelta(months=1),
    'quarter': relativedelta(months=3),
    'year': relativedelta(years=1),
}
# Written in a piece that does not follow the period of the board
NO_DATE = 'none'
# The data of a piece are those of a source: it goes before its id
SOURCE_PREFIX = 'source:'
AUTHOR_GROUP = 'sapphire_boards.sapphire_boards_group_author'


class SapphirePieceFilter(models.AbstractModel):
    """ What the person who looks at a board chooses: a period and some filters, that each piece applies to its data.

    The client sends ``{'period': {'id': 'month'}, 'filters': [{'model':, 'groupby':, 'values': []}]}``. A filter says
    where it comes from, and each piece finds which of its own fields means the same.
    """
    _name = 'sapphire.piece.filter'
    _description = "Sapphire Piece: period and filters"

    # -------------------------------------------------------------------------
    # Period
    # -------------------------------------------------------------------------

    @api.model
    def _resolve_period(self, period):
        """ Return the first day of a period, the day after the last one, and how far the previous period is.

        The days are those of the time zone of the user. ``None`` for a side without limit.
        """
        period = period or {}
        if not isinstance(period, dict):
            raise ValidationError(self.env._("The period is not valid."))
        today = fields.Date.context_today(self)
        name = period.get('id') or 'all'
        if not isinstance(name, str):
            raise ValidationError(self.env._("The period is not valid."))
        if name == 'all':
            return None, None, None
        if name == 'custom':
            try:
                start, stop = (fields.Date.to_date(period.get(side) or None) for side in ('start', 'stop'))
            except (ValueError, TypeError) as error:
                raise ValidationError(self.env._("The period is not valid.")) from error
            if start and stop and start > stop:
                raise ValidationError(self.env._("The period ends before it starts."))
            stop = stop and stop + STEPS['day']
            step = None
            if start and stop:
                step = stop - start
                if start.day == stop.day == 1:
                    step = relativedelta(months=(stop.year - start.year) * 12 + stop.month - start.month)
            return start, stop, step
        if name == 'last_30_days':
            tomorrow = today + STEPS['day']
            return tomorrow - timedelta(days=30), tomorrow, timedelta(days=30)
        is_last = name.startswith('last_')
        unit = name.removeprefix('last_')
        if unit not in STEPS:
            raise ValidationError(self.env._("The period is not valid."))
        start = self._get_start_of(today, unit)
        if is_last:
            start -= STEPS[unit]
        return start, start + STEPS[unit], STEPS[unit]

    @api.model
    def _get_start_of(self, day, granularity):
        """ Return the first day of the part of the calendar where a day is. That of the week depends on the language. """
        if granularity == 'week':
            first_day = int(get_lang(self.env).week_start) - 1
            return day - timedelta(days=(day.weekday() - first_day) % 7)
        return fields.Date.start_of(day, granularity)

    @api.model
    def _get_date_path(self, Model, spec):
        """ Return the date of a piece that the period of the board filters, or ``None``. """
        if spec['date_field']:
            return None if spec['date_field'] == NO_DATE else spec['date_field']
        path, _separator, granularity = (spec['groupby'] or '').partition(':')
        return path if granularity else self._get_main_date(Model)

    @api.model
    def _get_main_date(self, Model):
        """ Return the date that sorts some data, that is usually the one that matters, or else when they were created. """
        names = [part.split()[0] for part in Model._order.split(',')]
        for name in (*names, 'date', 'create_date'):
            field = Model._fields.get(name)
            if field and field.store and field.type in DATE_TYPES and Model._has_field_access(field, 'read'):
                return name
        return None

    @api.model
    def _get_range_domain(self, Model, path, start, stop):
        """ Return the domain of the days from ``start`` until the one before ``stop``. """
        is_datetime = self._get_field(Model, path).type == 'datetime'
        domain = Domain.TRUE
        for operator, day in (('>=', start), ('<', stop)):
            if day:
                if is_datetime:
                    midnight = datetime.combine(day, time.min, tzinfo=self.env.tz)
                    day = midnight.astimezone(UTC).replace(tzinfo=None)
                # Not with the methods of the fields, that write the years before 1000 without their zeros
                domain &= Domain(path, operator, day.isoformat(sep=' ') if is_datetime else day.isoformat())
        return domain

    @api.model
    def _shift_range(self, start, stop, step):
        """ Return the same days, one step before. """
        if stop.day == 1:
            # Whole months: the previous ones too, however long they are
            return start - step, stop - step
        last = stop - STEPS['day']
        return start - step, last - step + STEPS['day']

    @api.model
    def _get_elapsed_range(self, start, stop):
        """ Return the days of a period until today: one that is not over is compared with the same stretch. """
        tomorrow = fields.Date.context_today(self) + STEPS['day']
        return (start, tomorrow) if start < tomorrow < stop else (start, stop)

    @api.model
    def _format_range(self, start, stop):
        last = stop - STEPS['day']
        if start == last:
            return format_date(self.env, start)
        return f'{format_date(self.env, start)} – {format_date(self.env, last)}'

    # -------------------------------------------------------------------------
    # Filters
    # -------------------------------------------------------------------------

    @api.model
    def _apply_filters(self, Model, spec, filters, period):
        """ Apply the filters of the board to a piece.

        A filter by a month is one more period: both are crossed, to be able to compare the result with the one before.

        :return: the domain of the filters, the period, and the positions of the filters that mean nothing in the piece
        """
        domain = Domain.TRUE
        ignored = []
        date_path = self._get_date_path(Model, spec)
        start, stop, step = period
        shortest = None
        dates = {}
        for index, board_filter in enumerate(filters or []):
            filter_domain = self._get_filter_domain(Model, spec, board_filter)
            days = filter_domain is not None and date_path and self._get_filter_days(Model, spec, board_filter, date_path)
            path, _separator, granularity = board_filter['groupby'].partition(':')
            if granularity and board_filter['model'] != Model._name and dates.setdefault(board_filter['model'], path) != path:
                # Two dates of other data, such as those of an invoice and of its payment, cannot be the only one of these
                filter_domain = None
            if filter_domain is None:
                ignored.append(index)
            elif days:
                start = max(start or days[0], days[0])
                stop = min(stop or days[1], days[1])
                shortest = min(shortest or days, days, key=lambda group: group[1] - group[0])
            else:
                domain &= filter_domain
        # Without a period, a month is compared with the previous month, also if its year was chosen too
        return domain, (start, stop, step or (shortest and shortest[2])), ignored

    @api.model
    def _get_filter_days(self, Model, spec, board_filter, date_path):
        """ Return the days of a filter by one group of the date that the period filters, or ``None``. """
        path, _separator, granularity = board_filter['groupby'].partition(':')
        values = board_filter['values']
        if not granularity or len(values) != 1 or not values[0] or (Model._name == board_filter['model'] and path != date_path):
            return None
        field = self._get_filter_field(board_filter)
        return *self._get_group_range(field, granularity, values[0]), STEPS[granularity]

    @api.model
    def _get_filter_field(self, board_filter):
        """ Return the field that a filter comes from, once it is known that the filter is valid. """
        try:
            model_name, groupby, values = (board_filter[name] for name in ('model', 'groupby', 'values'))
            is_source = model_name.startswith(SOURCE_PREFIX)
            Source = None if is_source else self.env[model_name]
            path, _separator, granularity = groupby.partition(':')
            is_valid = isinstance(values, list) and all(isinstance(value, (str, int, float) if is_source else (str, int)) for value in values)
        except (KeyError, TypeError, AttributeError):
            is_valid = False
        if not is_valid or (granularity and not all(value is False or isinstance(value, str) for value in values)):
            raise ValidationError(self.env._("A filter of the board is not valid."))
        if is_source:
            if granularity and granularity not in STEPS:
                raise ValidationError(self.env._("A filter of the board is not valid."))
            # The days of a source are already those of the user
            return SimpleNamespace(type='date' if granularity else 'char')
        self._check_groupby(Source, groupby)
        return self._get_field(Source, path)

    @api.model
    def _get_filter_domain(self, Model, spec, board_filter):
        """ Return the domain of a filter in the data of a piece, or ``None`` if they have nothing to do with it. """
        field = self._get_filter_field(board_filter)
        model_name, groupby, values = (board_filter[name] for name in ('model', 'groupby', 'values'))
        path, _separator, granularity = groupby.partition(':')
        is_same_model = Model._name == model_name
        if granularity:
            target = path if is_same_model else self._get_date_path(Model, spec)
            if not target or (not is_same_model and not all(values)):
                return None
            return Domain.OR(
                self._get_range_domain(Model, target, *self._get_group_range(field, granularity, value))
                if value else Domain(target, '=', False)
                for value in values
            )
        if is_same_model:
            return Domain(path, 'in', values)
        if field.type != 'many2one':
            return None
        target = self._find_link(Model, field) or self._find_place(Model, field)
        return Domain(target, 'in', values) if target else None

    @api.model
    def _get_group_range(self, field, granularity, value):
        """ Return the first day of a group of dates, and the day after the last one, from what Odoo returns for it. """
        if field.type == 'datetime':
            start = fields.Datetime.to_datetime(value).replace(tzinfo=UTC).astimezone(self.env.tz).date()
        else:
            start = fields.Date.to_date(value)
        return start, start + STEPS[granularity]

    @api.model
    def _find_link(self, Model, field):
        """ Return the field of some data that links to the same as a field of other data, or ``None``.

        The one with the same name, the main one or the only one: among several, choosing would be guessing.
        """
        if Model._name == field.comodel_name:
            return 'id'
        links = [
            name for name, link in Model._fields.items()
            if link.type == 'many2one' and link.store and link.comodel_name == field.comodel_name
            and name not in models.MAGIC_COLUMNS and Model._has_field_access(link, 'read')
        ]
        if field.name in links:
            return field.name
        main_link = self._get_main_links().get(Model._name, {}).get(field.comodel_name)
        if main_link in links:
            return main_link
        return links[0] if len(links) == 1 else None

    @api.model
    def _get_main_links(self):
        """ Return, by model, the field that is meant when others talk about its customer or its salesperson.

        Other modules add here those of their application, as ``{model: {linked model: field}}``.
        """
        return {}

    @api.model
    def _has_partner(self, Model):
        field = Model._fields.get('partner_id')
        return bool(field and field.store and field.comodel_name == 'res.partner' and Model._has_field_access(field, 'read'))

    @api.model
    def _find_place(self, Model, field):
        """ Return the path to the country or the province of the contact of some data, or ``None``. """
        name = {'res.country': 'country_id', 'res.country.state': 'state_id'}.get(field.comodel_name)
        return f'partner_id.{name}' if name and self._has_partner(Model) else None
