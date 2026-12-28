# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import copy
import io
from unittest.mock import patch

from PIL import Image

from odoo import SUPERUSER_ID
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import BinaryBytes, mute_logger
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
        cls.designer = new_test_user(cls.env, 'emerald_designer', groups='emerald_reports.emerald_reports_group_designer')
        cls.manager = new_test_user(
            cls.env, 'emerald_manager', groups='emerald_reports.emerald_reports_group_designer,account.group_account_manager',
        )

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

        def _render_document(report, record_id, reader=None):
            self.assertFalse(report.env.su)
            self.assertEqual(report.env.user, self.env.user)
            rendered.append(record_id)
            return original(report, record_id, reader=reader)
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

    def test_translation_for_the_customer(self):
        self.env['res.lang']._activate_lang('fr_FR')
        definition = copy.deepcopy(self.report.definition)
        definition['sections'][2]['elements'].append({
            'id': 'label', 'type': 'text', 'text': "Invoice", 'x': 200, 'y': 0, 'width': 100, 'height': 12, 'style': {},
        })
        self.report.definition = {**definition, 'translations': {'fr_FR': {"Invoice": "Facture"}}}
        invoice = self.invoices[0]
        for lang, text in (('fr_FR', "Facture"), ('en_US', "Invoice")):
            invoice.partner_id.lang = lang
            content, _type = self.env['ir.actions.report']._render_qweb_pdf(self.report.invoice_action_id.report_name, invoice.ids)
            page = PdfFileReader(io.BytesIO(content)).pages[0]
            self.assertIn(text, page.extract_text())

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

    def make_report(self, model, links=(), **values):
        """ Return a report and the object that prints it inside of another one. """
        definition = default_definition()
        for section in definition['sections']:
            section['height'], section['elements'] = 0, []
        definition['sections'][2].update(height=12, elements=[{
            'id': 'text', 'type': 'text', 'text': "<{display_name}>", 'x': 0, 'y': 0, 'width': 400, 'height': 12, 'style': {},
        }])
        report = self.env['emerald.report'].sudo().create({
            'name': model, 'model_id': self.env['ir.model']._get_id(model), 'definition': definition, **values,
        })
        return report, {
            'id': 'sub', 'type': 'subreport', 'x': 0, 'y': 14, 'width': 400, 'height': 12, 'style': {}, 'report_id': report.id,
            'links': [{'target': target, 'value': value} for target, value in links],
        }

    def set_subreport(self, element):
        definition = copy.deepcopy(self.report.definition)
        definition['sections'][2].update(height=30, elements=[definition['sections'][2]['elements'][0], element])
        self.report.with_user(self.manager).definition = definition

    def test_subreports_only_of_the_invoice(self):
        """ The templates are printed as superuser: their subreports never leave the invoice. """
        for model, links in (
            ('ir.config_parameter', []), ('account.move', [('partner_id', 'partner_id')]), ('account.move', []),
            ('account.move.line', [('partner_id', 'partner_id')]),
        ):
            _report, element = self.make_report(model, links)
            with self.subTest(model=model, links=links), self.assertRaisesRegex(ValidationError, "not linked with the document"):
                self.set_subreport(element)
        lines, element = self.make_report('account.move.line', [('move_id', 'id')])
        self.set_subreport(element)
        invoice, other = self.invoices
        self.company_data['default_journal_sale'].invoice_template_pdf_report_id = self.report.invoice_action_id
        self.env['account.move.send']._generate_and_send_invoices(invoice, sending_methods=['manual'])
        self.authenticate(None, None)
        url = f'/my/invoices/{invoice.id}?access_token={invoice._portal_ensure_token()}&report_type=pdf&download=true'
        text = PdfFileReader(io.BytesIO(self.url_open(url).content)).pages[0].extract_text()
        self.assertEqual(text.count('<'), len(invoice.line_ids))
        self.assertNotIn(other.name, text)
        # It changes later: it is checked again when it is printed
        lines.sudo().write({'model_id': self.env['ir.model']._get_id('res.partner'), 'definition': default_definition()})
        with self.assertRaisesRegex(UserError, "not linked with the document"):
            self.report._render_document(invoice.id)

    def test_subreport_of_another_invoice(self):
        """ The link is with the invoice, but its value is the one of another record. """
        _lines, element = self.make_report('account.move.line', [('move_id', 'reversed_entry_id')])
        self.set_subreport(element)
        invoice, other = self.invoices
        invoice.sudo().reversed_entry_id = other
        self.assertIn('<', PdfFileReader(io.BytesIO(self.report._render_pdf([invoice.id]))).pages[0].extract_text())
        self.assertNotIn('<', PdfFileReader(io.BytesIO(self.report._render_document(invoice.id))).pages[0].extract_text())

    def print_everywhere(self):
        """ Return what the customer gets in the portal, and what the automatic sending attaches. """
        invoice = self.invoices[0]
        journal = self.company_data['default_journal_sale'].sudo()
        journal.invoice_template_pdf_report_id = False
        if not invoice.invoice_pdf_report_id:
            self.env['account.move.send']._generate_and_send_invoices(invoice, sending_methods=['manual'])
        journal.invoice_template_pdf_report_id = self.report.invoice_action_id
        self.authenticate(None, None)
        # It is printed again, with the template that is chosen now
        yield self.url_open(f'/my/invoices/{invoice.id}?access_token={invoice._portal_ensure_token()}&report_type=pdf').content
        # The scheduled action that sends them
        actions = self.env['ir.actions.report'].with_user(SUPERUSER_ID)
        try:
            streams, _type = actions._pre_render_qweb_pdf(self.report.sudo().invoice_action_id.report_name, invoice.ids)
        except (AccessError, UserError):
            yield b''
        else:
            yield streams[invoice.id]['stream'].getvalue()

    def test_only_what_an_accountant_reads(self):
        """ The portal prints as superuser: the template must not reveal more than what the invoicing users read. """
        employee_user = new_test_user(self.env, 'emerald_seller', groups='base.group_user')
        self.invoices[0].sudo().invoice_user_id = employee_user
        employee_user.sudo().totp_secret = 'JBSWY3DPEHPK3PXP'
        self.partner_a.sudo().signup_type = 'JBSWY'
        hidden_company = self.env['res.company'].sudo().create({'name': "Hidden company"})
        hidden = self.env['res.partner'].sudo().create({'name': "Hidden partner", 'company_id': hidden_company.id})
        parameter = self.env['ir.config_parameter'].sudo().search([], limit=1)
        definition = copy.deepcopy(self.report.definition)
        [element] = definition['sections'][2]['elements']
        text = {**element, 'type': 'text', 'field': None}
        lines, subreport = self.make_report('account.move.line', [('move_id', 'id')])
        lines_definition = copy.deepcopy(lines.definition)
        lines_definition['sections'][2]['elements'][0]['text'] = "<{move_id.invoice_user_id.totp_secret}>"
        lines.definition = lines_definition

        def make(elements=(element,), **values):
            result = {**copy.deepcopy(definition), **values}
            result['sections'][2].update(height=40, elements=list(elements))
            return result

        def record_parameter(model, record, domain='[]'):
            return [{'name': 'p', 'type': 'record', 'model': model, 'default': record.id, 'domain': domain}]
        for name, malicious in {
            'field': make([{**text, 'text': "<{invoice_user_id.totp_secret}>"}]),
            'formula': make([{**text, 'text': "<{@f}>"}], formulas=[{'name': 'f', 'text': '{partner_id.signup_type}'}]),
            'filter': make(data={'domain': "[('partner_id.signup_type', '=like', 'JBS%')]", 'order': []}),
            'parameter': make([{**text, 'text': "<{?p}>"}], parameters=record_parameter('res.partner', hidden)),
            'parameter filter': make(parameters=record_parameter('ir.config_parameter', parameter, "[('key', '!=', False)]")),
            'subreport': make([element, subreport]),
        }.items():
            self.report.with_user(self.manager).sudo(name != 'subreport').definition = malicious
            for number, content in enumerate(self.print_everywhere()):
                with self.subTest(name=name, number=number), mute_logger('odoo.http'):
                    printed = ''
                    if content.startswith(b'%PDF'):
                        printed = PdfFileReader(io.BytesIO(content)).pages[0].extract_text()
                    self.assertNotIn('JBSWY', printed)
                    self.assertNotIn("Hidden", printed)
                    if 'filter' in name:
                        # Not even whether the condition is met
                        self.assertFalse(printed)

    def test_user_of_the_templates(self):
        user = self.env.ref('emerald_reports_account.user_template').sudo()
        self.assertFalse(user.active or user.password)
        with self.assertRaisesRegex(UserError, "cannot be deleted"):
            user.unlink()
        definition = copy.deepcopy(self.report.definition)
        definition['sections'][2]['elements'].append({
            'id': 'user', 'type': 'special', 'special': 'user_name', 'x': 200, 'y': 0, 'width': 200, 'height': 12, 'style': {},
        })
        self.report.definition = definition
        # In another company, that was created later
        other = self.setup_other_company()
        invoice = self.env['account.move'].with_company(other['company']).create({
            'move_type': 'out_invoice', 'partner_id': self.partner_a.id, 'invoice_date': '2026-01-01',
            'invoice_line_ids': [Command.create({'name': "Service", 'price_unit': 10})],
        })
        invoice.action_post()
        content, _type = self.env['ir.actions.report']._render_qweb_pdf(self.report.invoice_action_id.report_name, invoice.ids)
        text = PdfFileReader(io.BytesIO(content)).pages[0].extract_text()
        self.assertIn(invoice.name, text)
        # Who prints it is still the person
        self.assertIn(self.env.user.name, text)

    def test_only_the_managers_change_the_templates(self):
        lines, element = self.make_report('account.move.line', [('move_id', 'id')])
        self.set_subreport(element)
        image = self.env['ir.attachment'].sudo().create({'name': "logo", 'raw': BinaryBytes(b'x'), 'res_model': 'emerald.report', 'res_id': self.report.id})
        definition = default_definition()
        for user, allowed in ((self.designer, False), (self.manager, True)):
            template, line_report = self.report.sudo(False).with_user(user), lines.sudo(False).with_user(user)
            for name, change in {
                'template': lambda template=template: template.write({'description': "Changed"}),
                'subreport': lambda line_report=line_report: line_report.write({'definition': line_report.definition}),
                'image': lambda user=user: image.sudo(False).with_user(user).write({'raw': BinaryBytes(b'y')}),
                'new': lambda template=template: template.create({
                    'name': "New", 'model_id': self.report.model_id.id, 'definition': definition, 'is_invoice_template': True,
                }),
                'default': lambda template=template: template.with_context(default_is_invoice_template=True).create({
                    'name': "New", 'model_id': self.report.model_id.id, 'definition': definition,
                }),
                'mark': lambda template=template: template.create({
                    'name': "New", 'model_id': self.report.model_id.id, 'definition': definition,
                }).write({'is_invoice_template': True}),
            }.items():
                with self.subTest(user=user.login, name=name):
                    if allowed:
                        change()
                    else:
                        with self.assertRaises(AccessError):
                            change()
            self.assertEqual(template.has_access('write'), allowed)
        # The other reports are still up to the designers
        other = self.report.sudo(False).with_user(self.designer).copy()
        self.assertFalse(other.is_invoice_template)
        other.name = "Mine"
        self.assertTrue(self.report.sudo(False).with_user(self.manager).copy().is_invoice_template)

    def test_time_zone_of_the_sender(self):
        """ The query does not get the one of the technical user. """
        self.env.user.sudo().tz = 'America/Costa_Rica'
        with patch.object(type(self.report), '_prepare_run', autospec=True, side_effect=UserError("Stop")) as prepare:
            with self.assertRaises(UserError):
                self.render(self.invoices[0], tz=False)
        env = prepare.call_args.args[0].env
        self.assertEqual(str(env.tz), 'America/Costa_Rica')
        self.assertEqual(env.user, self.env.ref('emerald_reports_account.user_template'))

    def test_template_of_a_company(self):
        action = self.report.invoice_action_id
        self.report.company_id = self.env.company
        self.assertIn(action, self.invoices[0]._get_available_action_reports())
        self.assertIn(action, self.partner_a.available_invoice_template_pdf_report_ids)
        self.assertIn(action, self.company_data['default_journal_sale'].available_invoice_template_pdf_report_ids)
        self.report.company_id = self.env['res.company'].sudo().create({'name': "Other"})
        self.assertNotIn(action, self.invoices[0]._get_available_action_reports())
