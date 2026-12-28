# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Format of the numbers and dates of a report, over the one of the language."""

from odoo.tools.float_utils import float_round
from odoo.tools.misc import (
    NON_BREAKING_SPACE,
    format_date,
    format_datetime,
    format_time,
    formatLang,
)

# LDML patterns, or the names of the ones of each language
DATE_FORMATS = {
    'short': 'short',
    'medium': 'medium',
    'long': 'long',
    'full': 'full',
    'month_year': 'LLLL yyyy',
    'year': 'yyyy',
    'iso': 'yyyy-MM-dd',
}
NEGATIVE_FORMATS = ('minus', 'parentheses')
MAX_DECIMALS = 6
NEGATIVE_COLOR = '#C00000'

DEFAULT_FORMAT = {
    'decimals': None,  # those of the field or the currency
    'thousands': True,
    'symbol': True,
    'negative': 'minus',
    'negative_red': False,
    'zero_blank': False,
    'date': None,  # the one of the language
    'time': True,
}


def format_number(env, value, digits, options=None, currency=None):
    """ Return a number as text.

    :param int digits: decimals, unless the currency or the options have others
    :param dict options: values that differ from ``DEFAULT_FORMAT``
    """
    options = {**DEFAULT_FORMAT, **(options or {})}
    if options['decimals'] is not None:
        digits = options['decimals']
    elif currency:
        digits = currency.decimal_places
    # As formatLang, so that both agree on what is zero
    rounded = float_round(value, precision_digits=digits, rounding_method='HALF-EVEN')
    if options['zero_blank'] and not rounded:
        return ''
    in_parentheses = options['negative'] == 'parentheses' and rounded < 0
    text = formatLang(env, abs(rounded) if in_parentheses else rounded, digits=digits, grouping=options['thousands'])
    if options['symbol'] and currency and currency.symbol:
        parts = (text, currency.symbol) if currency.position == 'after' else (currency.symbol, text)
        text = NON_BREAKING_SPACE.join(parts)
    return f'({text})' if in_parentheses else text


def format_day(env, value, options=None):
    """ Return a date as text. A date and time must be already in the time zone of the user. """
    date_format = (options or {}).get('date')
    return format_date(env, value, date_format=DATE_FORMATS[date_format] if date_format else False)


def format_moment(env, value, options=None):
    """ Return a date and time in UTC as text, in the time zone of the user. """
    options = {**DEFAULT_FORMAT, **(options or {})}
    if options['date'] is None and options['time']:
        return format_datetime(env, value, dt_format='short')
    text = format_day(env, value, options)
    return f"{text} {format_time(env, value, time_format='short')}" if options['time'] else text
