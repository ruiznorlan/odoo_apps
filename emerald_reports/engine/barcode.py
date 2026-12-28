# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Bar codes and QR codes, as rectangles. ReportLab calculates the bars."""

import functools
import re

from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.graphics.shapes import Rect

from .fonts import ASCENT, LINE_HEIGHT
from .vector import make_path

LABELS = {
    'qr': "QR", 'code128': "Code 128", 'code39': "Code 39", 'ean13': "EAN-13", 'ean8': "EAN-8", 'upca': "UPC-A", 'itf': "ITF",
}
NAMES = {
    'qr': 'QR', 'code128': 'Code128', 'code39': 'Standard39', 'ean13': 'EAN13', 'ean8': 'EAN8', 'upca': 'UPCA', 'itf': 'I2of5',
}
# Digits, with the one of control
LENGTHS = {'ean13': 13, 'ean8': 8, 'upca': 12}
VALID_RES = {
    'code128': re.compile(r'[\x20-\x7e]{1,80}'),
    'code39': re.compile(r'[0-9A-Z\-. $/+%]{1,80}'),
    'itf': re.compile(r'([0-9]{2}){1,40}'),
}
MAX_QR_BYTES = 1200
QUIET_ZONES = {'qr': 4, 'ean13': 11, 'ean8': 7, 'upca': 9}  # modules on each side, 10 in the other ones
MIN_MODULE = 0.35  # points: a printer cannot draw thinner bars


class BarcodeError(ValueError):
    """ The value, or the size, does not suit the code. """


def check_value(symbology, value):
    """ Return the value to encode, with its control digit.

    :raise BarcodeError: if it is not valid
    """
    if length := LENGTHS.get(symbology):
        if not re.fullmatch(rf'[0-9]{{{length - 1},{length}}}', value):
            raise BarcodeError
        digit = _get_control_digit(value[:length - 1])
        if value[length - 1:] not in ('', digit):
            raise BarcodeError
        return value[:length - 1] + digit
    if symbology == 'qr':
        if not 0 < len(value.encode(errors='replace')) <= MAX_QR_BYTES:
            raise BarcodeError
    elif not VALID_RES[symbology].fullmatch(value):
        raise BarcodeError
    return value


def _get_control_digit(digits):
    total = sum(int(digit) * (3 if position % 2 == 0 else 1) for position, digit in enumerate(reversed(digits)))
    return str(-total % 10)


@functools.lru_cache(maxsize=256)
def _get_bars(symbology, value):
    """ Return the dark rectangles ``(x, y, width, height)`` in modules, from the top left corner. """
    options = {'barWidth': 1, 'barHeight': 1, 'humanReadable': False, 'quiet': 0}
    if symbology == 'qr':
        options = {'barBorder': 0, 'barLevel': 'M'}
    elif symbology == 'code39':
        options['checksum'] = 0
    elif symbology == 'itf':
        options |= {'checksum': 0, 'bearers': 0}
    [widget] = createBarcodeDrawing(NAMES[symbology], value=value, **options).contents
    rects = [
        shape for shape in _iter_shapes(widget.draw()) if isinstance(shape, Rect) and shape.fillColor is not None
    ]
    left, bottom = min(rect.x for rect in rects), min(rect.y for rect in rects)
    top = max(rect.y + rect.height for rect in rects)
    # The smallest one is the module
    module = min(rect.height for rect in rects) if symbology == 'qr' else 1
    return [
        ((rect.x - left) / module, (top - rect.y - rect.height) / module, rect.width / module, (rect.height if symbology == 'qr' else top - bottom) / module)
        for rect in rects
    ]


def _iter_shapes(group):
    for shape in group.contents:
        if hasattr(shape, 'contents'):
            yield from _iter_shapes(shape)
        else:
            yield shape


def draw_barcode(symbology, value, width, height, color, text_size=0):
    """ Return the composed items of a code, from the top left corner of its box, and the encoded value.

    Its blank margins are inside of the box: without them it cannot be read.

    :param text_size: font size of the value below the bars, 0 not to print it
    :raise BarcodeError: if the value is not valid or the box is too small
    """
    value = check_value(symbology, value)
    bars = _get_bars(symbology, value)
    quiet = QUIET_ZONES.get(symbology, 10)
    modules = max(x + bar_width for x, _y, bar_width, _height in bars)
    available = height - (text_size * LINE_HEIGHT if text_size else 0)
    if symbology == 'qr':
        module = min(width, available) / (modules + 2 * quiet)
        left, top, scale = (width - modules * module) / 2, (available - modules * module) / 2, module
    else:
        module = width / (modules + 2 * quiet)
        left, top, scale = quiet * module, 0, available
    if module < MIN_MODULE or available < 3:
        raise BarcodeError
    path = make_path(
        [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        for x, y, bar_width, bar_height in bars
        for x1, y1, x2, y2 in [(left + x * module, top + y * scale, left + (x + bar_width) * module, top + (y + bar_height) * scale)]
    )
    return [{'type': 'path', 'path': path, 'color': color}], value


def get_text_baseline(height, text_size):
    """ Return the baseline of the value, below the bars. """
    return height - text_size * (LINE_HEIGHT - ASCENT)
