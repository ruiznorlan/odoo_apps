# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Fonts embedded in the PDF and served to the browser.

The standard PDF fonts have no glyph for several currencies, among them the
Costa Rican colon. The preview loads these same files, so a text measures the
same on screen and on paper.
"""

import functools

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from odoo.tools.misc import file_path

ASCENT = 0.905  # of the font size, from the top of the line to the baseline
LINE_HEIGHT = 1.15

FONT_FILES = {
    (False, False): ('EmeraldSans', 'LiberationSans-Regular.ttf'),
    (True, False): ('EmeraldSans-Bold', 'LiberationSans-Bold.ttf'),
    (False, True): ('EmeraldSans-Italic', 'LiberationSans-Italic.ttf'),
    (True, True): ('EmeraldSans-BoldItalic', 'LiberationSans-BoldItalic.ttf'),
}


@functools.cache
def _register(name, filename):
    pdfmetrics.registerFont(TTFont(name, file_path(f'emerald_reports/static/fonts/{filename}')))
    return name


def font_name(bold, italic):
    return _register(*FONT_FILES[bold, italic])


def text_width(text, font, size):
    return pdfmetrics.stringWidth(text, font, size)
