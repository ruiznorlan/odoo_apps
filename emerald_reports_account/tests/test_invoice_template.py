# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import copy
import io
from unittest.mock import patch

from PIL import Image

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools.pdf import PdfFileReader

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.emerald_reports.engine import default_definition


@tagged('post_install', '-at_install')
class TestInvoiceTemplate(HttpCase, AccountTestInvoicingCommon):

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
        self.assertIn(b'/Subtype /Image', self.report.sudo(False)._render_document(self.invoices[0].id))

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

    def test_image_of_another_report(self):
        """ The images are read as superuser: only the ones of the report itself. """
        output = io.BytesIO()
        Image.new('RGB', (40, 20), 'red').save(output, 'PNG')
        other = self.report.copy()
        attachment = self.env['ir.attachment'].sudo().create({
            'name': "secret.png", 'raw': output.getvalue(), 'res_model': 'emerald.report', 'res_id': other.id,
        })
        definition = copy.deepcopy(self.report.definition)
        [detail] = [section for section in definition['sections'] if section['type'] == 'detail']
        detail['elements'].append({
            'id': 'logo', 'type': 'image', 'source': 'file', 'attachment_id': attachment.id,
            'x': 0, 'y': 0, 'width': 40, 'height': 20, 'style': {},
        })
        self.report.definition = definition
        self.assertNotIn(b'/Subtype /Image', self.report.sudo(False)._render_document(self.invoices[0].id))

    def render(self, invoice, data=None, **context):
        streams, _type = self.env['ir.actions.report'].with_context(**context)._pre_render_qweb_pdf(
            self.report.invoice_action_id.report_name, invoice.ids, data=data,
        )
        return streams[invoice.id]['stream']

    def test_nothing_to_print(self):
        self.report.definition = {**self.report.definition, 'data': {'domain': "[('move_type', '=', 'out_refund')]", 'order': []}}
        with self.assertRaisesRegex(UserError, "nothing to print"):
            self.render(self.invoices[0])

    def test_language_of_the_customer(self):
        self.env['res.lang']._activate_lang('es_419')
        self.partner_a.lang = 'es_419'
        definition = copy.deepcopy(self.report.definition)
        [detail] = [section for section in definition['sections'] if section['type'] == 'detail']
        detail['elements'][0].update(field='partner_id.country_id')
        self.report.definition = definition
        country = self.env.ref('base.de')
        country.with_context(lang='es_419').name = "Alemania"
        self.partner_a.country_id = country
        for lang in ('en_US', False):
            with self.subTest(lang=lang):
                self.assertIn("Alemania", PdfFileReader(self.render(self.invoices[0], lang=lang)).pages[0].extract_text())

    def test_proforma(self):
        with patch.object(type(self.report), '_render_document') as render:
            self.env['ir.actions.report']._pre_render_qweb_pdf(
                self.report.invoice_action_id.report_name, self.invoices.ids, data={'proforma': True},
            )
            self.env['ir.actions.report'].with_context(proforma_invoice=True)._pre_render_qweb_pdf(
                self.report.invoice_action_id.report_name, self.invoices.ids,
            )
        render.assert_not_called()

    def test_portal(self):
        invoice = self.invoices[0]
        self.company_data['default_journal_sale'].invoice_template_pdf_report_id = self.report.invoice_action_id
        self.env['account.move.send']._generate_and_send_invoices(invoice, sending_methods=['manual'])
        url = f'/my/invoices/{invoice.id}?access_token={invoice._portal_ensure_token()}'
        self.authenticate(None, None)  # as whoever has the link
        page = self.url_open(f'{url}&report_type=html')
        self.assertEqual(page.status_code, 200)
        self.assertIn(invoice.name, page.text)
        response = self.url_open(f'{url}&report_type=pdf&download=true')
        self.assertEqual(response.content, invoice.invoice_pdf_report_id.raw.content)
        # The template of the journal, but not another one
        customer = new_test_user(self.env, 'emerald_portal', groups='base.group_portal')
        actions = self.env['ir.actions.report'].with_user(customer).sudo()
        other = self.report.copy()
        for report, times in ((self.report, 1), (other, 0)):
            with (
                self.subTest(report=report.name),
                patch.object(type(self.report), '_render_document', return_value=b'%PDF') as render,
            ):
                actions._pre_render_qweb_pdf(report.sudo().invoice_action_id.report_name, invoice.ids)
                self.assertEqual(render.call_count, times)

    def test_template_of_a_company(self):
        action = self.report.invoice_action_id
        self.report.company_id = self.env.company
        self.assertIn(action, self.invoices[0]._get_available_action_reports())
        self.assertIn(action, self.partner_a.available_invoice_template_pdf_report_ids)
        self.assertIn(action, self.company_data['default_journal_sale'].available_invoice_template_pdf_report_ids)
        self.report.company_id = self.env['res.company'].sudo().create({'name': "Other"})
        self.assertNotIn(action, self.invoices[0]._get_available_action_reports())
