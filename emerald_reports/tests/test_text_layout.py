# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine.fonts import FONT_FILES, font_name, text_width
from odoo.addons.emerald_reports.engine.text_layout import layout_text


@tagged('post_install', '-at_install')
class TestTextLayout(EmeraldReportsCommon):

    def layout(self, text, width=100, height=12, align='left', **kwargs):
        style = {'font_size': 10, 'bold': False, 'italic': False, 'align': align}
        return layout_text(text, {'width': width, 'height': height, 'style': style}, **kwargs)

    def lines(self, *args, **kwargs):
        return [line['text'] for line in self.layout(*args, **kwargs)]

    def test_currency_glyphs_in_every_font(self):
        from reportlab.pdfbase import pdfmetrics  # noqa: PLC0415
        for bold, italic in FONT_FILES:
            glyphs = pdfmetrics.getFont(font_name(bold, italic)).face.charToGlyph
            for char in '₡€$£¥ñÑáéíóúü¿¡…\xa0':
                self.assertIn(ord(char), glyphs, f"{char!r} bold={bold} italic={italic}")

    def test_alignment(self):
        width = text_width("Hello", font_name(False, False), 10)
        for align, expected in (('left', 0), ('center', (100 - width) / 2), ('right', 100 - width)):
            with self.subTest(align=align):
                self.assertAlmostEqual(self.layout("Hello", align=align)[0]['x'], expected, places=1)

    def test_empty_text(self):
        self.assertEqual(self.layout(""), [])
        self.assertEqual(self.lines("a\n\nb", height=40), ["a", "b"])

    def test_wrap(self):
        self.assertEqual(self.lines("one two three four", width=45, height=40), ["one two", "three four"])

    def test_long_word_is_cut_without_losing_characters(self):
        text = "abcdefghijklmnopqrstuvwxyz" * 3
        lines = self.lines(text, width=60, height=200)
        self.assertGreater(len(lines), 1)
        self.assertEqual("".join(lines), text)

    def test_overflow_is_visible(self):
        [line] = self.lines("a text that does not fit in its box", width=60)
        self.assertTrue(line.endswith("…"), line)
        self.assertLessEqual(text_width(line, font_name(False, False), 10), 60)

    def test_every_line_fits(self):
        font = font_name(False, False)
        text = "Lorem ipsum dolor sit amet, consectetur adipiscing elit " * 5
        for width in (20, 33, 57, 120):
            for line in self.lines(text, width=width, height=400):
                self.assertLessEqual(text_width(line, font, 10), width)

    def test_box_narrower_than_a_character(self):
        self.assertEqual(len(self.lines("hello world", width=1, height=30)), 2)

    def test_number_that_does_not_fit_is_never_cut(self):
        [line] = self.lines("1,234,567.89", width=30, is_number=True)
        self.assertEqual(set(line), {'#'})
        self.assertEqual(self.lines("1,234,567.89", width=80, is_number=True), ["1,234,567.89"])
