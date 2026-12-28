# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import copy
import io
from unittest.mock import patch

from PIL import Image

from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.emerald_reports.engine import default_definition


@tagged('post_install', '-at_install')
class TestInvoiceTemplate(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        definition = default_definition()
        for section in definition['sections']:
            section['height'], section['elements'] = 0, []
            if section['type'] == 'detail':
                section['height'], section['elements'] = 20, [{
                    'id': 'name', 'type': 'field', 'field': 'name', 'x': 0, 'y': 0, 'width': 200, 'height': 12, 'style': {},
                }]
        cls.report = cls.env['emerald.report'].sudo().create({
            'name': "Emerald Invoice", 'model_id': cls.env['ir.model']._get_id('account.move'),
            'definition': definition, 'is_invoice_template': True,
        })
        cls.invoices = cls.env['account.move'].create([{
            'move_type': 'out_invoice', 'partner_id': cls.partner_a.id, 'invoice_date': '2026-01-01',
            'invoice_line_ids': [Command.create({'product_id': cls.product_a.id, 'price_unit': 100})],
        } for _index in range(2)])
        cls.invoices.action_post()

    def test_choose_template(self):
        action = self.report.invoice_action_id
        self.assertIn(action, self.invoices[0]._get_available_action_reports())
        self.assertIn(action, self.partner_a.available_invoice_template_pdf_report_ids)
        self.assertIn(action, self.company_data['default_journal_sale'].available_invoice_template_pdf_report_ids)
        self.report.name = "Renamed"
        self.assertEqual(action.name, "Renamed")
        self.partner_a.invoice_template_pdf_report_id = action
        self.report.active = False
        self.assertFalse(action.exists())
        self.assertFalse(self.partner_a.invoice_template_pdf_report_id)

    def test_only_for_invoices(self):
        with self.assertRaises(ValidationError):
            self.report.copy({'model_id': self.env['ir.model']._get_id('res.partner')})

    def test_send(self):
        """ Sending does not need access to Emerald Reports, only to the invoice. """
        self.assertFalse(self.env.user.has_group('emerald_reports.emerald_reports_group_user'))
        with self.assertRaises(AccessError):
            self.report.with_user(self.env.user).check_access('read')
        self.company_data['default_journal_sale'].invoice_template_pdf_report_id = self.report.invoice_action_id
        rendered = []
        original = type(self.report)._render_document

        def _render_document(report, record_id):
            self.assertFalse(report.env.su)
            self.assertEqual(report.env.user, self.env.user)
            rendered.append(record_id)
            return original(report, record_id)
        with patch.object(type(self.report), '_render_document', _render_document):
            self.env['account.move.send']._generate_and_send_invoices(self.invoices, sending_methods=['manual'])
        self.assertEqual(rendered, self.invoices.ids)
        for invoice in self.invoices:
            self.assertTrue(invoice.invoice_pdf_report_id.raw.content.startswith(b'%PDF'))
        self.assertNotEqual(*[invoice.invoice_pdf_report_id.raw.content for invoice in self.invoices])

    def test_uploaded_image(self):
        """ The images of the report are printed for whoever sends the invoice. """
        output = io.BytesIO()
        Image.new('RGB', (40, 20), 'red').save(output, 'PNG')
        attachment = self.env['ir.attachment'].sudo().create({
            'name': "logo.png", 'raw': output.getvalue(), 'res_model': 'emerald.report', 'res_id': self.report.id,
        })
        definition = copy.deepcopy(self.report.definition)
        [detail] = [section for section in definition['sections'] if section['type'] == 'detail']
        detail['elements'].append({
            'id': 'logo', 'type': 'image', 'source': 'file', 'attachment_id': attachment.id,
            'x': 0, 'y': 0, 'width': 40, 'height': 20, 'style': {},
        })
        self.report.definition = definition
        self.assertIn(b'/Image', self.report.sudo(False)._render_document(self.invoices[0].id))

    def test_without_access_to_the_invoice(self):
        self.env['ir.access'].sudo().create({
            'name': "Hide", 'model_id': self.env['ir.model']._get_id('account.move'), 'operation': 'crud',
            'domain': f"[('id', '!=', {self.invoices[0].id})]",
        })
        with self.assertRaises(AccessError):
            self.report.sudo(False)._render_document(self.invoices[0].id)

    def test_other_templates_stay_the_same(self):
        with patch.object(type(self.report), '_render_document') as render:
            self.env['ir.actions.report']._pre_render_qweb_pdf('account.report_invoice', self.invoices.ids)
        render.assert_not_called()
