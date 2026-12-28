# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import UTC, datetime, time, timedelta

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
            return start, stop, (stop - start if start and stop else None)
        if name == 'last_30_days':
            tomorrow = today + STEPS['day']
            return tomorrow - timedelta(days=30), tomorrow, timedelta(days=30)
        is_last = name.startswith('last_')
        unit = name.removeprefix('last_')
        if unit not in STEPS:
            raise ValidationError(self.env._("The period is not valid."))
        if unit == 'week':
            first_day = int(get_lang(self.env).week_start) - 1
            start = today - timedelta(days=(today.weekday() - first_day) % 7)
        else:
            start = fields.Date.start_of(today, unit)
        if is_last:
            start -= STEPS[unit]
        return start, start + STEPS[unit], STEPS[unit]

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
                    value = fields.Datetime.to_string(midnight.astimezone(UTC).replace(tzinfo=None))
                else:
                    value = fields.Date.to_string(day)
                domain &= Domain(path, operator, value)
        return domain

    @api.model
    def _get_previous_range(self, spec, start, stop, step):
        """ Return the days to compare a period with, or ``None``.

        A period that is not over is compared with the same stretch: this month until today with the previous one until
        the same day.
        """
        if not start or not stop or not spec['compare']:
            return None
        tomorrow = fields.Date.context_today(self) + STEPS['day']
        if start < tomorrow < stop:
            stop = tomorrow
        if spec['compare'] == 'year':
            step = STEPS['year']
            return start - step, stop - step
        return start - step, min(stop - step, start)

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
    def _get_filters_domain(self, Model, spec, filters):
        """ Return the domain of the filters of the board, and the positions of those that mean nothing in a piece. """
        domain = Domain.TRUE
        ignored = []
        for index, board_filter in enumerate(filters or []):
            filter_domain = self._get_filter_domain(Model, spec, board_filter)
            if filter_domain is None:
                ignored.append(index)
            else:
                domain &= filter_domain
        return domain, ignored

    @api.model
    def _get_filter_domain(self, Model, spec, board_filter):
        """ Return the domain of a filter in the data of a piece, or ``None`` if they have nothing to do with it. """
        try:
            model_name, groupby, values = (board_filter[name] for name in ('model', 'groupby', 'values'))
            Source = self.env[model_name]
            path, _separator, granularity = groupby.partition(':')
            is_valid = isinstance(values, list) and all(isinstance(value, (str, int)) for value in values)
        except (KeyError, TypeError, AttributeError):
            is_valid = False
        if not is_valid:
            raise ValidationError(self.env._("A filter of the board is not valid."))
        self._check_groupby(Source, groupby)
        field = self._get_field(Source, path)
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
        target = self._find_link(Model, field)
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

        The one with the same name, or the only one: among several, choosing would be guessing.
        """
        if Model._name == field.comodel_name:
            return 'id'
        links = [
            name for name, link in Model._fields.items()
            if link.type == 'many2one' and link.store and link.comodel_name == field.comodel_name
            and name not in models.MAGIC_COLUMNS
        ]
        if field.name in links:
            return field.name
        return links[0] if len(links) == 1 else None
