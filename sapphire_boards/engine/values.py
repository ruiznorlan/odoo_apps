# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import math
from datetime import UTC, date, datetime
from decimal import Decimal


def convert(value, lang):
    """ Return a value of a source as the pieces expect it: a number, a text, a date without time zone or ``None``. """
    match value:
        case Decimal():
            return float(value) if value.is_finite() else None
        case float() if not math.isfinite(value):
            return None
        case None | bool() | int() | float() | str():
            return value
        case datetime():
            return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value
        case date():
            return value
        case dict():
            # The translated fields
            return next((str(value[code]) for code in (lang, 'en_US') if value.get(code)), str(value) if value else '')
        case list() | tuple():
            return ', '.join(str(item) for item in value)
        case memoryview() | bytes():
            return ''
    return str(value)
