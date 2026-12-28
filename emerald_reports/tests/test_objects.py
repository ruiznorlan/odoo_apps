# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import io

from PIL import Image

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import normalize_definition
from odoo.addons.emerald_reports.engine.formats import format_moment, format_number
from odoo.addons.emerald_reports.engine.images import make_image


@tagged('post_install', '-at_install')
class TestObjects(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': "Ana", 'ref': "Emerald", 'color': -5, 'country_id': cls.env.ref('base.cr').id,
        })

    @staticmethod
    def png(width=40, height=20, color='red'):
        output = io.BytesIO()
        Image.new('RGB', (width, height), color).save(output, 'PNG')
        return output.getvalue()

    def render(self, elements, height=100, section='detail', **options):
        """ Return the page of a report with one partner. """
        report = self.env['emerald.report'].create({
            'name': "Test", 'model_id': self.env['ir.model']._get_id('res.partner'),
            'definition': self.grouped_definition(
                [], {section: (height, elements, options)}, domain=f"[('id', '=', {self.partner.id})]",
            ),
        })
        self.assertTrue(report._render_pdf().startswith(b'%PDF'))
        return report.get_page()

    # -------------------------------------------------------------------------
    # Formats
    # -------------------------------------------------------------------------

    def test_number_formats(self):
        crc = self.env['res.currency'].with_context(active_test=False).search([('name', '=', 'CRC')])
        crc.write({'symbol': '₡', 'position': 'before', 'rounding': 0.01})
        for value, options, currency, expected in (
            (1234.5, {}, None, "1,234.50"),
            (1234.5, {'decimals': 0, 'thousands': False}, None, "1234"),
            (-1234.5, {'negative': 'parentheses'}, None, "(1,234.50)"),
            (-1234.5, {'negative': 'parentheses'}, crc, "(₡ 1,234.50)"),
            (1234.5, {'decimals': 3}, crc, "₡ 1,234.500"),
            (1234.5, {'symbol': False}, crc, "1,234.50"),
            (0, {'zero_blank': True}, crc, ""),
            (0.004, {'zero_blank': True}, None, ""),
            (0.006, {'zero_blank': True}, None, "0.01"),
            (-0.001, {'negative': 'parentheses'}, None, "0.00"),
        ):
            with self.subTest(value=value, options=options):
                text = format_number(self.env, value, 2, options, currency)
                self.assertEqual(text.replace('\N{NO-BREAK SPACE}', ' '), expected)

    def test_number_format_of_the_language(self):
        lang = self.env['res.lang']._activate_lang('es_CR')
        lang.write({'decimal_point': ',', 'thousands_sep': '.', 'grouping': '[3,0]'})
        env = self.env(context={'lang': 'es_CR'})
        self.assertEqual(format_number(env, 1234.5, 2, {'decimals': 1}), "1.234,5")

    def test_date_formats(self):
        self.env.user.tz = 'America/Costa_Rica'
        moment = self.partner.create_date.replace(year=2026, month=3, day=1, hour=3, minute=0, second=0)
        for options, expected in (
            ({'date': 'iso', 'time': False}, "2026-02-28"),
            ({'date': 'month_year', 'time': False}, "February 2026"),
            ({'date': 'long', 'time': False}, "February 28, 2026"),
            ({'time': False}, "02/28/2026"),
        ):
            with self.subTest(options=options):
                self.assertEqual(format_moment(self.env, moment, options), expected)
        self.assertIn("9:00", format_moment(self.env, moment, {'date': 'iso'}))

    def test_format_of_the_elements(self):
        element = self.element('c', 'field', field='color', format={'negative': 'parentheses', 'negative_red': True})
        [text] = self.render([element])['items']
        self.assertEqual((text['text'], text['color']), ("(5)", '#C00000'))
        summary = self.element('s', 'summary', field='color', operation='sum', format={'decimals': 1, 'negative_red': True})
        [text] = self.render([summary], section='report_footer')['items']
        self.assertEqual((text['text'], text['color']), ("-5.0", '#C00000'))
        self.partner.color = 0
        self.assertFalse(self.render([self.element('c', 'field', field='color', format={'zero_blank': True})])['items'])

    def test_only_negative_numbers_in_red(self):
        red = {'negative_red': True}
        self.partner.partner_latitude = -0.4
        element = self.element('l', 'field', field='partner_latitude', format={**red, 'decimals': 0})
        self.assertEqual(self.render([element])['items'][0]['color'], '#000000')
        summary = self.element('d', 'summary', field='create_date', operation='maximum', format=red)
        self.assertEqual(self.render([summary], section='report_footer')['items'][0]['color'], '#000000')

    def test_measure_of_the_page_numbers(self):
        text = self.element('p', text="{:page_n_of_m}", width=30, can_grow=True)
        page = self.render([text, self.element('after', y=12, text="After")], height=24)
        *lines, after = [item for item in page['items'] if item['type'] == 'text']
        self.assertGreater(len(lines), 1)
        self.assertGreater(after['y'], lines[-1]['y'])

    def test_rotated_photo(self):
        output, exif = io.BytesIO(), Image.Exif()
        exif[0x112] = 6
        Image.new('RGB', (100, 50), 'red').save(output, 'JPEG', exif=exif)
        image = make_image(output.getvalue(), 100, 100)
        self.assertEqual((image.width, image.height), (50, 100))
        with Image.open(io.BytesIO(image.content)) as content:
            self.assertEqual((content.size, content.getexif().get(0x112, 1)), ((50, 100), 1))

    def test_suppress_section_without_image(self):
        photo = self.element('i', 'image', source='field', field='image_128', height=50)
        after = {'report_footer': (20, [self.element('t', text="End")])}

        def get_top():
            definition = self.grouped_definition(
                [], {'detail': (60, [photo], {'suppress_blank': True}), **after}, domain=f"[('id', '=', {self.partner.id})]",
            )
            report = self.env['emerald.report'].create({
                'name': "Test", 'model_id': self.env['ir.model']._get_id('res.partner'), 'definition': definition,
            })
            return next(item['y'] for item in report.get_page()['items'] if item['type'] == 'text')
        self.partner.image_1920 = False
        without_image = get_top()
        self.partner.image_1920 = BinaryBytes(self.png())
        self.assertAlmostEqual(get_top() - without_image, 60, places=1)

    def test_invalid_formats(self):
        for options in (
            {'decimals': 7}, {'decimals': True}, {'decimals': '2'}, {'negative': 'red'}, {'date': 'yyyy'}, {'time': 1}, [],
        ):
            definition = self.definition(detail=(20, [self.element('c', 'field', field='color', format=options)]))
            with self.subTest(options=options), self.assertRaises(ValidationError):
                normalize_definition(self.env, definition)

    # -------------------------------------------------------------------------
    # Fields inside of a text
    # -------------------------------------------------------------------------

    def test_fields_in_a_text(self):
        text = "Dear {name} ({country_id.code}), {{braces}} {:page_number}/{:page_count} { alone }"
        page = self.render([self.element('t', text=text, width=500)])
        self.assertEqual(self.texts(page), ["Dear Ana (CR), {braces} 1/1 { alone }"])

    def test_wrong_fields_in_a_text(self):
        for text in ("{missing}", "{country_id.missing}", "{:missing}", "{:group_name}"):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                self.render([self.element('t', text=text)])

    def test_text_with_a_field_the_user_cannot_read(self):
        from odoo.exceptions import AccessError  # noqa: PLC0415
        self.patch(self.env['res.partner']._fields['ref'], 'groups', 'base.group_system')
        report = self.create_report(detail=(20, [self.element('t', text="Ref: {ref}")]))
        with self.assertRaises(AccessError):
            report.with_user(self.report_user).get_page()

    def test_braces_of_previous_versions(self):
        definition = self.definition(detail=(20, [self.element('t', text="{name} {")]))
        definition['version'] = 2
        definition = normalize_definition(self.env, definition)
        self.assertEqual(definition['sections'][2]['elements'][0]['text'], "{{name}} {{")
        self.assertEqual(normalize_definition(self.env, definition), definition)

    # -------------------------------------------------------------------------
    # Borders, boxes and images
    # -------------------------------------------------------------------------

    def test_border_and_background(self):
        style = {'border_width': 1, 'border_color': '#ff0000', 'background': '#00ff00'}
        items = self.render([self.element('t', text="x", width=50, height=20, style=style)])['items']
        self.assertEqual(
            [(item['type'], item['color']) for item in items],
            [('rect', '#00FF00')] + [('rect', '#FF0000')] * 4 + [('text', '#000000')],
        )
        left = items[0]['x']
        self.assertEqual([(round(rect['x'] - left, 2), rect['width'], rect['height']) for rect in items[:5]], [
            (0, 50, 20), (0, 50, 1), (0, 50, 1), (0, 1, 18), (49, 1, 18),
        ])
        # The text does not touch the border
        self.assertEqual(items[5]['x'] - left, 3)

    def test_box_grows_with_its_content(self):
        self.partner.ref = "one two three four five six seven eight nine ten"
        box = self.element('box', 'box', width=100, height=30, style={'background': '#EEEEEE'})
        text = self.element('r', 'field', field='ref', x=5, y=5, width=40, can_grow=True)
        below = self.element('below', text="Below", y=40)
        items = self.render([box, text, below])['items']
        self.assertEqual(items[0]['color'], '#EEEEEE')
        last = [item for item in items if item['type'] == 'text' and item['text'] != "Below"][-1]
        bottom = items[0]['y'] + items[0]['height']
        self.assertGreater(bottom, last['y'])
        self.assertGreater(items[-1]['y'], bottom)

    def test_image_field_and_logo(self):
        self.partner.image_1920 = BinaryBytes(self.png())
        self.env.company.logo = BinaryBytes(self.png(20, 20, 'blue'))
        field = self.element('i', 'image', source='field', field='image_1920', width=100, height=100)
        logo = self.element('l', 'image', source='company_logo', x=200, width=50, height=100, style={'align': 'right'})
        page = self.render([field, logo])
        self.assertEqual([(item['width'], item['height']) for item in page['items']], [(100, 50), (50, 50)])
        self.assertEqual(set(page['images']), {item['image'] for item in page['items']})
        self.assertTrue(all(uri.startswith('data:image/png;base64,') for uri in page['images'].values()))
        # Nothing to print
        self.partner.image_1920 = False
        self.assertEqual(len(self.render([field, logo])['items']), 1)

    def test_only_image_fields_are_images(self):
        for name in ('name', 'missing', 'category_id'):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                self.render([self.element('i', 'image', source='field', field=name)])
        with self.assertRaises(ValidationError):
            self.render([self.element('i', 'field', field='image_1920')])

    def test_content_that_is_not_an_image(self):
        report = self.create_report()
        for content in (b'<svg xmlns="http://www.w3.org/2000/svg"/>', b'text', b'\x89PNG\r\n\x1a\nbroken'):
            attachment = self.env['ir.attachment'].create({
                'name': "x", 'raw': content, 'res_model': 'emerald.report', 'res_id': report.id,
            })
            with self.subTest(content=content):
                page = self.render([self.element('i', 'image', source='file', attachment_id=attachment.id)])
                self.assertFalse(page['items'])

    def test_uploaded_image(self):
        report = self.create_report().with_user(self.designer)
        attachment = self.env['ir.attachment'].with_user(self.designer).create({
            'name': "x.png", 'raw': self.png(), 'res_model': 'emerald.report', 'res_id': report.id,
        })
        report.definition = self.definition(
            report_header=(50, [self.element('i', 'image', source='file', attachment_id=attachment.id, width=40, height=40)]),
        )
        page = report.with_user(self.report_user).get_page()
        self.assertEqual(len(page['images']), 1)
        self.assertTrue(base64.b64decode(next(iter(page['images'].values())).split(',')[1]))
        # The copy does not depend on the original
        new_report = report.copy()
        new_id = new_report.definition['sections'][0]['elements'][0]['attachment_id']
        self.assertNotEqual(new_id, attachment.id)
        report.unlink()
        self.assertEqual(len(new_report.with_user(self.report_user).get_page()['images']), 1)

    def test_attachments_of_other_documents(self):
        attachment = self.env['ir.attachment'].create({
            'name': "x.png", 'raw': self.png(), 'res_model': 'res.partner', 'res_id': self.partner.id,
        })
        with self.assertRaises(ValidationError):
            self.render([self.element('i', 'image', source='file', attachment_id=attachment.id)])
        # Neither in a definition that has not been saved
        report = self.create_report()
        definition = self.definition(detail=(20, [self.element('i', 'image', source='file', attachment_id=attachment.id)]))
        with self.assertRaises(ValidationError):
            report.get_page(definition=definition)
