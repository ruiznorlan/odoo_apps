# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import copy
import io
from unittest.mock import patch

from PIL import Image

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import BinaryBytes, mute_logger
from odoo.tools.pdf import PdfFileReader

from .common import EmeraldReportsCommon
from odoo.addons.base.models.ir_actions_report import IrActionsReport
from odoo.addons.emerald_reports import uninstall_hook


class DocumentsCommon(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref('base.user_admin')
        cls.reader = new_test_user(cls.env, 'emerald_reader', groups='base.group_user')

    @classmethod
    def create_document(cls, model, text="<{display_name}>", **values):
        report = cls.create_report(model, detail=(20, [cls.element('t', text=text, width=400)]))
        report.with_user(cls.admin).write({'document_user_id': cls.reader.id, **values})
        return report

    @classmethod
    def create_action(cls, model, name='emerald_test', **values):
        cls.env['ir.ui.view'].create({
            'type': 'qweb', 'name': name, 'key': f'emerald_reports.{name}',
            'arch': f'<t t-name="emerald_reports.{name}"><p>Standard <t t-out="docs.mapped(\'display_name\')"/></p></t>',
        })
        return cls.env['ir.actions.report'].create({
            'name': "Standard", 'model': model, 'report_type': 'qweb-pdf', 'report_name': f'emerald_reports.{name}', **values,
        })

    def print_text(self, action, records, user=None, **context):
        actions = self.env['ir.actions.report'].with_user(user or self.admin).with_context(**context)
        content, _type = actions._render_qweb_pdf(action.report_name, records.ids)
        if not content.startswith(b'%PDF'):
            return content.decode()
        return ' '.join(page.extract_text() for page in PdfFileReader(io.BytesIO(content)).pages)


@tagged('post_install', '-at_install')
class TestDocuments(HttpCase, DocumentsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.action = cls.create_action('res.partner')
        cls.partners = cls.env['res.partner'].create([{'name': "Ana"}, {'name': "Luis"}])
        cls.report = cls.create_document('res.partner', replaced_action_id=cls.action.id)

    def test_replace(self):
        text = self.print_text(self.action, self.partners)
        self.assertIn("<Ana>", text)
        self.assertIn("<Luis>", text)
        self.report.active = False
        self.assertIn("Standard", self.print_text(self.action, self.partners))
        self.report.active = True
        self.report.with_user(self.admin).replaced_action_id = False
        self.assertIn("Standard", self.print_text(self.action, self.partners))
        self.assertFalse(self.report.document_user_id)

    def test_download(self):
        """ As the buttons of Odoo do. """
        self.authenticate('admin', 'admin')
        response = self.url_open(f'/report/pdf/{self.action.report_name}/{self.partners[0].id}')
        self.assertIn("<Ana>", PdfFileReader(io.BytesIO(response.content)).pages[0].extract_text())

    def test_company(self):
        """ Each company can print its own one. The others keep the shared one, or the one of Odoo. """
        company, other = self.env['res.company'].create([{'name': "One"}, {'name': "Two"}])
        self.reader.company_ids += company
        self.admin.company_ids += company
        self.partners[0].company_id = company
        self.partners[1].company_id = other
        self.report.company_id = company
        text = self.print_text(self.action, self.partners[0], allowed_company_ids=company.ids)
        self.assertIn("<Ana>", text)
        actions = self.env['ir.actions.report'].sudo()
        self.assertFalse(actions._get_emerald_reports(self.action)._get_for_document(self.partners[1]))
        shared = self.create_document('res.partner', "Shared", replaced_action_id=self.action.id)
        reports = actions._get_emerald_reports(self.action)
        self.assertEqual([reports._get_for_document(partner) for partner in self.partners], [self.report, shared])
        with self.assertRaisesRegex(AccessError, "does not have access to the company Two"):
            shared._render_official(self.partners[1])

    def test_company_nearest(self):
        """ A branch prints its own one, and not the one of its parent. """
        parent = self.env['res.company'].create({'name': "Parent"})
        branch = self.env['res.company'].create({'name': "Branch", 'parent_id': parent.id})
        self.reader.company_ids += parent + branch
        self.report.write({'company_id': parent.id, 'name': "A"})
        other = self.create_document('res.partner', replaced_action_id=self.action.id, company_id=branch.id)
        other.name = "Z"
        reports = self.env['ir.actions.report']._get_emerald_reports(self.action)
        for company, expected in ((parent, self.report), (branch, other)):
            self.partners[0].company_id = company
            self.assertEqual(reports._get_for_document(self.partners[0]), expected)
        with self.assertRaisesRegex(ValidationError, "does not have access to the company Other"):
            other.company_id = self.env['res.company'].create({'name': "Other"})

    def test_companies_together(self):
        """ The documents of the other companies are printed too, although Odoo cannot separate them. """
        company = self.env['res.company'].create({'name': "One"})
        self.reader.company_ids += company
        self.admin.company_ids += company
        third = self.env['res.partner'].create({'name': "Third"})
        self.partners[0].company_id = company
        self.report.company_id = company
        standard = self.report.sudo()._render_official(self.partners[0])

        def prepare_streams(_actions, _report_ref, _data, res_ids=None):
            return {res_ids[0] if len(res_ids) == 1 else False: {'stream': io.BytesIO(standard), 'attachment': None}}
        records = self.partners[1] + self.partners[0] + third
        actions = self.env['ir.actions.report'].with_user(self.admin).with_context(allowed_company_ids=(self.env.company + company).ids)
        with patch.object(IrActionsReport, '_render_qweb_pdf_prepare_streams', prepare_streams):
            streams = actions._render_qweb_pdf_prepare_streams(self.action.report_name, {}, records.ids)
            self.assertEqual(list(streams), records.ids)
            # As Odoo does, the repeated ones are printed twice
            streams = actions._render_qweb_pdf_prepare_streams(self.action.report_name, {}, records.ids + third.ids)
        self.assertEqual(list(streams), [False])
        self.assertEqual(len(PdfFileReader(streams[False]['stream']).pages), 4)

    def test_repeated(self):
        self.assertEqual(self.print_text(self.action, self.env['res.partner'].browse(self.partners[0].ids * 2)).count("<Ana>"), 2)

    def test_user_of_another_company(self):
        """ Who prints a record without company does not need the ones of the chosen user. """
        company = self.env['res.company'].create({'name': "One"})
        user = new_test_user(self.env, 'emerald_other', groups='base.group_user', company_id=company.id, company_ids=[Command.set(company.ids)])
        self.assertIn("<Ana>", self.print_text(self.action, self.partners[0], user=user))

    def test_archived(self):
        self.report.active = False
        self.assertIn("Standard", self.print_text(self.action, self.partners[0], active_test=False))

    def test_change_of_model(self):
        """ Who had chosen the report does not print the records of another model. """
        report = self.create_document('res.partner', is_document=True)
        action = report.document_action_id
        report.model_id = self.env['ir.model']._get('res.country')
        self.assertFalse(action.exists())
        self.assertEqual(report.document_action_id.model, 'res.country')

    def test_removed_action(self):
        self.action.unlink()
        self.assertFalse(self.report.replaced_action_id or self.report.document_user_id)

    def test_removed_model(self):
        """ As when its application is uninstalled. """
        model = self.env['ir.model'].create({'name': "Emerald", 'model': 'x_emerald'})
        report = self.create_document('x_emerald', text="Hello", is_document=True)
        action = report.document_action_id
        model.unlink()
        self.assertFalse(report.exists() or action.exists())

    def test_own_action(self):
        self.report.with_user(self.admin).write({'replaced_action_id': False, 'is_document': True, 'document_user_id': self.reader.id})
        action = self.report.document_action_id
        self.assertEqual((action.name, action.model, action.print_report_name), ("Test Report", 'res.partner', "object.display_name"))
        self.assertIn("<Ana>", self.print_text(action, self.partners[0]))
        self.report.name = "Renamed"
        self.assertEqual(action.name, "Renamed")
        if 'mail.template' in self.env:
            template = self.env['mail.template'].create({
                'name': "T", 'model_id': self.report.model_id.id, 'report_template_ids': [Command.set(action.ids)],
            })
            values = template.with_user(self.admin)._generate_template(self.partners[0].ids, ['report_template_ids'])
            [(name, content)] = values[self.partners[0].id]['attachments']
            self.assertEqual(name, "Ana.pdf")
            self.assertTrue(content.content.startswith(b'%PDF'))
        html, _type = self.env['ir.actions.report'].with_user(self.admin)._render_qweb_html(action.report_name, self.partners[0].ids)
        self.assertIn(b"Standard", html)
        self.report.active = False
        self.assertFalse(action.exists())

    def test_model_without_report(self):
        """ As the tasks: Odoo does not have any PDF of them. """
        country = self.env.ref('base.cr')
        self.assertFalse(self.env['ir.actions.report']._get_standard_action('res.country'))
        report = self.create_document('res.country', is_document=True)
        action = report.document_action_id
        self.assertIn("<Costa Rica>", self.print_text(action, country))
        actions = self.env['ir.actions.report'].with_user(self.admin)
        self.assertIn(b"&lt;Costa Rica&gt;", actions._render_qweb_html(action.report_name, country.ids)[0])
        with self.assertRaises(AccessError):
            self.print_text(action, country, proforma_invoice=True)

    def test_proforma(self):
        """ The template of Odoo tells that it is not the official document. """
        self.assertIn("Standard", self.print_text(self.action, self.partners, proforma_invoice=True))

    def test_saved_document(self):
        """ What is already saved does not change. """
        self.action.write({'attachment': "'saved.pdf'", 'attachment_use': True})
        self.assertIn("<Ana>", self.print_text(self.action, self.partners[0]))
        self.report.definition = self.definition(detail=(20, [self.element('t', text="Changed")]))
        self.assertIn("<Ana>", self.print_text(self.action, self.partners[0]))
        self.action.attachment_use = False
        self.assertIn("Changed", self.print_text(self.action, self.partners[0]))
        self.assertEqual(self.env['ir.attachment'].search_count([
            ('res_model', '=', 'res.partner'), ('res_id', '=', self.partners[0].id), ('name', '=', 'saved.pdf'),
        ]), 1)

    def test_other_users(self):
        """ Who prints it does not need Emerald Reports, only the record. """
        self.assertIn("<Ana>", self.print_text(self.action, self.partners[0], user=self.internal_user))
        self.env['ir.access'].create({
            'name': "Hide", 'model_id': self.env['ir.model']._get_id('res.partner'), 'operation': 'crud',
            'domain': f"[('id', '!=', {self.partners[0].id})]",
        })
        with self.assertRaises(AccessError):
            self.print_text(self.action, self.partners[0], user=self.internal_user)
        # Nor does the chosen user read it, although it is printed as superuser
        with self.assertRaisesRegex(UserError, "who cannot read this document"):
            self.report.sudo()._render_official(self.partners[0])

    def test_portal_user(self):
        customer = new_test_user(self.env, 'emerald_portal', groups='base.group_portal')
        own = self.create_document('res.partner', "Own", is_document=True).document_action_id
        partner = customer.partner_id
        self.assertIn(customer.name, self.print_text(self.action, partner, user=customer))
        # Not another one, unless Odoo has chosen it
        self.assertIn("Standard", self.print_text(own, partner, user=customer))
        content, _type = self.env['ir.actions.report'].with_user(customer).sudo()._render_qweb_pdf(own.report_name, partner.ids)
        self.assertIn("Own", PdfFileReader(io.BytesIO(content)).pages[0].extract_text())

    def test_only_what_the_user_reads(self):
        """ It can be printed as superuser, as in the portal: whoever designs it must not get more data. """
        partner = self.partners[0]
        partner.signup_type = 'SECRET'
        parameter = self.env['ir.config_parameter'].search([], limit=1)
        child = self.create_report(detail=(12, [self.element('t', text="{signup_type}")]))
        text = self.element('t', text="{name}")
        for name, sections, values in (
            ('field', [self.element('t', text="{signup_type}")], {}),
            ('formula', [self.element('t', text="{@f}")], {'formulas': [{'name': 'f', 'text': "{signup_type}"}]}),
            ('filter', [text], {'data': {'domain': "[('signup_type', '=', 'SECRET')]", 'order': []}}),
            ('parameter', [text], {'parameters': [{
                'name': 'p', 'type': 'record', 'model': 'ir.config_parameter', 'default': parameter.id, 'domain': "[('key', '!=', False)]",
            }]}),
            ('subreport', [self.element('s', 'subreport', report_id=child.id, links=[{'target': 'id', 'value': 'id'}])], {}),
        ):
            self.report.definition = {**self.definition(detail=(20, sections)), **values}
            for user in (self.admin, self.env.user):
                with self.subTest(name=name, user=user.login), self.assertRaises((AccessError, UserError)):
                    self.print_text(self.action, partner, user=user)

    def test_only_the_administrators(self):
        """ The designers cannot change what Odoo prints, neither directly nor through what it contains. """
        child = self.create_report(detail=(12, [self.element('t', text="Inside")]))
        output = io.BytesIO()
        Image.new('RGB', (4, 2), 'red').save(output, 'PNG')
        image = self.env['ir.attachment'].create({
            'name': "logo", 'raw': output.getvalue(), 'res_model': 'emerald.report', 'res_id': self.report.id,
        })
        self.report.definition = self.definition(detail=(40, [
            self.element('s', 'subreport', report_id=child.id, links=[{'target': 'id', 'value': 'id'}]),
            self.element('i', 'image', y=20, source='file', attachment_id=image.id),
        ]))
        report, line_report = self.report.with_user(self.designer), child.with_user(self.designer)
        values = {'name': "New", 'model_id': self.report.model_id.id}
        for name, change in {
            'document': lambda: report.write({'description': "Changed"}),
            'archive': lambda: report.write({'active': False}),
            'unlink': report.unlink,
            'subreport': lambda: line_report.write({'definition': line_report.definition}),
            'image': lambda: image.with_user(self.designer).write({'raw': BinaryBytes(b'y')}),
            'create': lambda: report.create({**values, 'is_document': True}),
            'replace': lambda: report.create({**values, 'replaced_action_id': self.action.id}),
            'default': lambda: report.with_context(default_is_document=True).create(values),
            'mark': lambda: report.create(values).write({'is_document': True}),
            'user': lambda: report.create({**values, 'document_user_id': self.admin.id}),
            'default value': lambda: self.env['ir.default'].with_user(self.designer).set('emerald.report', 'is_document', True, user_id=True),
        }.items():
            with self.subTest(name=name), self.assertRaises(AccessError):
                change()
        self.assertFalse(report.has_access('write'))
        self.assertTrue(self.report.with_user(self.admin).has_access('write'))
        # The copy is an ordinary report
        duplicate = report.copy()
        self.assertFalse(duplicate.sudo().is_document or duplicate.sudo().replaced_action_id)
        duplicate.name = "Mine"

    def test_user_of_the_document(self):
        self.assertEqual(self.create_report().document_user_id, self.env['res.users'])
        report = self.create_report()
        report.with_user(self.admin).is_document = True
        self.assertEqual(report.document_user_id, self.admin)
        portal = new_test_user(self.env, 'emerald_portal', groups='base.group_portal')
        for user in (self.env['res.users'], self.env.ref('base.user_root'), portal):
            with self.subTest(user=user.login), self.assertRaisesRegex(ValidationError, "Choose the internal user"):
                report.document_user_id = user

    def test_checks(self):
        other_action = self.create_action('res.country', 'emerald_other')
        own = self.create_document('res.partner', is_document=True).document_action_id
        for action in (other_action, own):
            with self.subTest(action=action.name), self.assertRaisesRegex(ValidationError, "is not a PDF of Odoo"):
                self.report.with_user(self.admin).replaced_action_id = action
        with self.assertRaisesRegex(ValidationError, "already replaces"):
            self.create_document('res.partner', replaced_action_id=self.action.id)
        with self.assertRaisesRegex(ValidationError, "cannot be replaced"):
            self.action.report_name = 'hr_expense.report_expense'
            self.report.with_user(self.admin).replaced_action_id = self.action
            self.report._check_document()
        child = self.create_report(detail=(12, [self.element('t', text="Inside")]))
        with self.assertRaisesRegex(ValidationError, "not linked with the document"):
            self.report.definition = self.definition(detail=(20, [
                self.element('s', 'subreport', report_id=child.id, links=[{'target': 'name', 'value': 'name'}]),
            ]))

    def test_language_and_company(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.report.definition = {**self.report.definition, 'translations': {'fr_FR': {"<{display_name}>": "Nom: {display_name}"}}}
        users = self.env['res.users'].browse(self.internal_user.id)
        users.lang = 'fr_FR'
        self.assertIn("Nom: Ana", self.print_text(self.action, self.partners[0], user=users, lang='fr_FR'))
        self.assertIn("<Ana>", self.print_text(self.action, self.partners[0], user=users, lang='en_US'))

    def test_uninstall(self):
        own = self.create_document('res.partner', is_document=True).document_action_id
        uninstall_hook(self.env)
        self.assertFalse(own.exists())
        self.assertTrue(self.action.exists())


@tagged('post_install', '-at_install')
class TestDocumentsOfApps(HttpCase, DocumentsCommon):
    """ The same with the documents of other applications, if they are installed: none of them is a dependency. """

    def require(self, model):
        if model not in self.env:
            self.skipTest(f"{model} is not installed")

    def create_invoice(self):
        company = self.env.company
        if not company.chart_template:
            self.env['account.chart.template'].try_loading('generic_coa', company=company, install_demo=False)
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.env['res.partner'].create({'name': "Customer"}).id, 'invoice_date': '2026-01-01',
            'invoice_line_ids': [Command.create({'name': "Service", 'price_unit': 100})],
        })
        invoice.action_post()
        self.reader.group_ids += self.env.ref('account.group_account_invoice')
        return invoice

    def send(self, invoice):
        self.env['account.move.send'].with_user(self.admin)._generate_and_send_invoices(invoice.with_user(self.admin), sending_methods=['manual'])
        return PdfFileReader(io.BytesIO(invoice.invoice_pdf_report_id.raw.content)).pages[0].extract_text()

    def test_invoice_of_a_journal(self):
        self.require('account.move')
        self.admin.group_ids += self.env.ref('account.group_account_invoice')
        invoice = self.create_invoice()
        lines = self.create_report('account.move.line', detail=(12, [self.element('t', text="Line {name}", width=300)]))
        report = self.create_document('account.move', is_document=True)
        definition = copy.deepcopy(report.definition)
        definition['sections'][2].update(height=40)
        definition['sections'][2]['elements'].append(self.element(
            's', 'subreport', y=20, width=400, report_id=lines.id, links=[{'target': 'move_id', 'value': 'id'}],
        ))
        report.definition = definition
        action = report.document_action_id
        self.assertTrue(action.is_invoice_report)
        self.assertIn(action, invoice._get_available_action_reports())
        invoice.journal_id.invoice_template_pdf_report_id = action
        text = self.send(invoice)
        self.assertIn(f"<{invoice.name}", text)
        self.assertIn("Line Service", text)

    def test_invoice_replaced(self):
        self.require('account.move')
        self.admin.group_ids += self.env.ref('account.group_account_invoice')
        invoice = self.create_invoice()
        self.create_document('account.move', replaced_action_id=self.env.ref('account.account_invoices').id)
        self.assertIn(f"<{invoice.name}", self.send(invoice))
        # The customer, without an account
        self.authenticate(None, None)
        url = f'/my/invoices/{invoice.id}?access_token={invoice._portal_ensure_token()}'
        page = self.url_open(f'{url}&report_type=html')
        self.assertEqual(page.status_code, 200)
        self.assertIn(invoice.name, page.text)
        response = self.url_open(f'{url}&report_type=pdf&download=true')
        self.assertIn(f"<{invoice.name}", PdfFileReader(io.BytesIO(response.content)).pages[0].extract_text())

    def test_sale_order(self):
        self.require('sale.order')
        self.reader.group_ids += self.env.ref('sales_team.group_sale_salesman_all_leads')
        order = self.env['sale.order'].create({'partner_id': self.env['res.partner'].create({'name': "Customer"}).id})
        self.create_document('sale.order', replaced_action_id=self.env.ref('sale.action_report_saleorder').id)
        self.authenticate(None, None)
        response = self.url_open(f'/my/orders/{order.id}?access_token={order._portal_ensure_token()}&report_type=pdf')
        self.assertIn(f"<{order.name}", PdfFileReader(io.BytesIO(response.content)).pages[0].extract_text())

    def test_task(self):
        self.require('project.task')
        self.reader.group_ids += self.env.ref('project.group_project_manager')
        task = self.env['project.task'].create({'name': "Paint", 'project_id': self.env['project.project'].create({'name': "House"}).id})
        report = self.create_document('project.task', "<{name}> {project_id}", is_document=True)
        with mute_logger('odoo.http'):
            self.assertIn("<Paint> House", self.print_text(report.document_action_id, task, user=self.reader))
