# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io
from datetime import datetime

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.pdf import PdfFileReader

from .common import EmeraldReportsCommon


@tagged('post_install', '-at_install')
class TestReportRun(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A model without other records, to know exactly what is printed
        cls.env['res.partner.industry'].search([]).active = False
        cls.industries = cls.env['res.partner.industry'].create([
            {'name': f"Industry {number:03}", 'full_name': f"Full {number:03}"} for number in range(1, 121)
        ])
        cls.report = cls.create_report(
            'res.partner.industry',
            report_header=(30, [cls.element('title', 'special', special='report_name')]),
            page_header=(20, [cls.element('first', 'field', field='name')]),
            detail=(15, [
                cls.element('number', 'special', special='record_number', width=30),
                cls.element('name', 'field', field='name', x=40),
            ]),
            report_footer=(20, [cls.element('count', 'special', special='record_count')]),
            page_footer=(20, [
                cls.element('page', 'special', special='page_n_of_m'),
                cls.element('last', 'field', field='name', x=200),
            ]),
        )

    def test_pages(self):
        first = self.report.get_page()
        self.assertEqual((first['number'], first['record_count']), (1, 120))
        self.assertEqual((first['width'], first['height']), (612, 792))
        texts = self.texts(first)
        self.assertEqual(texts[:4], ["Test Report", "Industry 001", "1", "Industry 001"])

        printed = []
        for number in range(1, first['page_count'] + 1):
            page = self.report.get_page(number)
            texts = self.texts(page)
            self.assertEqual(texts[-2], f"Page {number} of {first['page_count']}")
            details = [t for t in texts if t.startswith("Industry")]
            # The header shows the first record of the page and the footer the last one
            self.assertEqual((details[0], details[-1]), (details[1], details[-2]))
            printed += details[1:-1]
        self.assertEqual(printed, self.industries.mapped('name'))
        self.assertIn("120", texts)

    def test_items_stay_inside_the_margins(self):
        margin = self.report.definition['page']['margin_top']
        for item in self.report.get_page(2)['items']:
            self.assertGreaterEqual(item['y'], margin)
            self.assertLessEqual(item['y'], 792 - margin)

    def test_page_out_of_range(self):
        last = self.report.get_page(999)
        self.assertEqual(last['number'], last['page_count'])
        self.assertEqual(self.report.get_page(-5)['number'], 1)

    def test_pdf_has_the_same_pages_as_the_preview(self):
        self.patch(self.env.registry['emerald.report'], '_order', 'id')
        with self.subTest("several batches"):
            self.startPatcher(self._patch_batch_size(7))
            reader = PdfFileReader(io.BytesIO(self.report._render_pdf()))
            count = self.report.get_page()['page_count']
            self.assertEqual(len(reader.pages), count)
            for number, page in enumerate(reader.pages, start=1):
                self.assertEqual(
                    page.extract_text().split(),
                    " ".join(self.texts(self.report.get_page(number))).split(),
                )

    def _patch_batch_size(self, size):
        from unittest.mock import patch  # noqa: PLC0415
        return patch('odoo.addons.emerald_reports.engine.report_run.RECORDS_PER_BATCH', size)

    def test_no_records(self):
        self.industries.active = False
        page = self.report.get_page()
        self.assertEqual((page['page_count'], page['record_count']), (1, 0))
        self.assertEqual(self.texts(page), ["Test Report", "0", "Page 1 of 1"])
        self.assertTrue(self.report._render_pdf().startswith(b'%PDF'))

    def test_footers_without_details_show_the_last_record(self):
        definition = self.definition(
            page_header=(20, [self.element('first', 'field', field='name')]),
            report_footer=(20, [self.element('last', 'field', field='name')]),
        )
        self.assertEqual(self.texts(self.report.get_page(definition=definition)), ["Industry 001", "Industry 120"])

    def test_too_many_objects_on_a_page(self):
        definition = self.definition(detail=(0.25, [
            self.element(f'e{i}', 'line', width=1, height=0.25) for i in range(500)
        ]))
        with self.assertRaises(UserError):
            self.report.get_page(definition=definition)

    def test_unsaved_definition(self):
        definition = self.definition(detail=(15, [self.element('t', text="Draft")]))
        self.assertEqual(self.texts(self.report.get_page(definition=definition))[0], "Draft")
        self.assertEqual(self.texts(self.report.get_page())[0], "Test Report")

    def test_max_records(self):
        self.env['ir.config_parameter'].set_int('emerald_reports.max_records', 119)
        with self.assertRaises(UserError):
            self.report.get_page()
        self.env['ir.config_parameter'].set_int('emerald_reports.max_records', 120)
        self.report.get_page()

    def test_line_and_underline_are_rectangles(self):
        definition = self.definition(report_header=(30, [
            self.element('line', 'line', x=10, y=5, width=50, height=2, style={'color': '#1ad3bb'}),
            self.element('text', text="Total", y=10, style={'underline': True}),
        ]))
        items = self.report.get_page(definition=definition)['items']
        self.assertEqual([item['type'] for item in items], ['rect', 'text', 'rect'])
        self.assertEqual(items[0], {
            'type': 'rect', 'x': 52.52, 'y': 47.52, 'width': 50, 'height': 2, 'color': '#1AD3BB',
        })

    def test_formats(self):
        crc = self.env['res.currency'].with_context(active_test=False).search([('name', '=', 'CRC')])
        crc.write({'active': True, 'symbol': '₡', 'position': 'before'})
        company = self.env['res.company'].create({
            'name': "Formats", 'currency_id': crc.id, 'country_id': self.env.ref('base.cr').id,
        })
        self.env.user.tz = 'America/Costa_Rica'
        self.env.cr.execute(
            "UPDATE res_company SET create_date = %s WHERE id = %s", [datetime(2026, 3, 1, 3, 30), company.id],
        )
        company.invalidate_recordset()
        source_model = 'res.company'
        from odoo.addons.emerald_reports.engine import DataSource  # noqa: PLC0415
        paths = ['name', 'currency_id', 'country_id.code', 'active', 'create_date', 'currency_id.rounding',
                 'currency_id.position', 'sequence', 'parent_id.name', 'parent_id']
        source = DataSource(self.env, source_model, paths)
        values = {path: source.format(company, path) for path in paths}
        self.assertEqual(values['name'], "Formats")
        self.assertEqual(values['currency_id'], "CRC")
        self.assertEqual(values['country_id.code'], "CR")
        self.assertEqual(values['active'], "Yes")
        # Stored in UTC, printed in the timezone of the user
        self.assertIn("9:30", values['create_date'])
        self.assertIn("28", values['create_date'])
        self.assertEqual(values['currency_id.position'], "Before Amount")
        self.assertEqual(values['sequence'], "10")
        self.assertEqual(values['parent_id.name'], "")
        self.assertEqual(values['parent_id'], "")
        self.assertTrue(source.is_numeric('sequence'))
        self.assertFalse(source.is_numeric('name'))
