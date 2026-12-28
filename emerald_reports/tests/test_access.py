# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import EmeraldReportsCommon


@tagged('post_install', '-at_install')
class TestAccess(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.create_report(detail=(15, [cls.element('name', 'field', field='name', width=300)]))

    def all_texts(self, report):
        page_count = report.get_page()['page_count']
        return [text for number in range(1, page_count + 1) for text in self.texts(report.get_page(number))]

    def test_groups(self):
        report = self.report
        self.env.invalidate_all()
        for operation in ('read', 'write', 'unlink'):
            self.assertFalse(report.with_user(self.internal_user).has_access(operation))
            self.assertTrue(report.with_user(self.designer).has_access(operation))
        self.assertTrue(report.with_user(self.report_user).has_access('read'))
        self.assertFalse(report.with_user(self.report_user).has_access('write'))
        with self.assertRaises(AccessError):
            report.with_user(self.internal_user).get_page()
        with self.assertRaises(AccessError):
            report.with_user(self.internal_user)._render_pdf()
        with self.assertRaises(AccessError):
            report.with_user(self.report_user).write({'name': "x"})

    def test_designer_can_create(self):
        model = self.env['ir.model'].with_user(self.designer).search([('model', '=', 'res.partner')])
        report = self.env['emerald.report'].with_user(self.designer).create({'name': "Mine", 'model_id': model.id})
        self.assertTrue(report.get_page()['items'])

    def test_model_the_user_cannot_read(self):
        report = self.create_report('ir.model.access' if 'ir.model.access' in self.env else 'ir.config_parameter')
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            report.with_user(self.report_user).get_page()
        with self.assertRaises(AccessError):
            report.with_user(self.report_user)._render_pdf()

    def test_restricted_field(self):
        # Computed without reading a column: only the explicit check protects it
        self.patch(self.env['res.partner']._fields['name'], 'groups', 'base.group_system')
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            self.report.with_user(self.report_user).get_page()

    def test_restricted_field_through_a_relation(self):
        report = self.create_report('res.partner', detail=(15, [
            self.element('code', 'field', field='country_id.code'),
        ]))
        self.patch(self.env['res.country']._fields['code'], 'groups', 'base.group_system')
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            report.with_user(self.report_user).get_page()

    def test_related_record_the_user_cannot_read(self):
        """ Printing the name of a record must not open the way to its other fields. """
        company = self.env['res.company'].create({'name': "Emerald Hidden"})
        partner = self.env['res.partner'].create({'name': "Hidden Parent", 'ref': "SECRET", 'company_id': company.id})
        child = self.env['res.partner'].create({'name': "Visible Child"})
        self.env.cr.execute("UPDATE res_partner SET parent_id = %s WHERE id = %s", [partner.id, child.id])
        only_name = self.create_report(detail=(15, [
            self.element('parent', 'field', field='parent_id', width=300),
        ]))
        name_and_field = self.create_report(detail=(15, [
            self.element('parent', 'field', field='parent_id', width=200),
            self.element('ref', 'field', field='parent_id.ref', x=210),
        ]))
        self.env.invalidate_all()
        # The name is visible, as in any other view
        self.assertTrue(self.all_texts(only_name.with_user(self.report_user)))
        with self.assertRaises(AccessError):
            self.all_texts(name_and_field.with_user(self.report_user))
        with self.assertRaises(AccessError):
            name_and_field.with_user(self.report_user)._render_pdf()

    def test_only_designers_run_unsaved_definitions(self):
        definition = self.definition(detail=(15, [self.element('t', text="x")]))
        self.env.invalidate_all()
        self.assertTrue(self.report.with_user(self.designer).get_page(definition=definition))
        with self.assertRaises(AccessError):
            self.report.with_user(self.report_user).get_page(definition=definition)

    def test_records_follow_the_active_companies(self):
        company_a, company_b = self.env['res.company'].create([{'name': "Emerald A"}, {'name': "Emerald B"}])
        user = new_test_user(
            self.env, 'emerald_multi', groups='emerald_reports.emerald_reports_group_user,base.group_partner_manager',
            company_id=company_a.id, company_ids=[Command.set((company_a + company_b).ids)],
        )
        self.env['res.partner'].create([
            {'name': "Partner of A", 'company_id': company_a.id},
            {'name': "Partner of B", 'company_id': company_b.id},
        ])
        self.env.invalidate_all()
        report = self.report.with_user(user)
        only_a = self.all_texts(report.with_context(allowed_company_ids=company_a.ids))
        self.assertIn("Partner of A", only_a)
        self.assertNotIn("Partner of B", only_a)
        both = self.all_texts(report.with_context(allowed_company_ids=(company_a + company_b).ids))
        self.assertIn("Partner of B", both)

    def test_reports_of_other_companies(self):
        company = self.env['res.company'].create({'name': "Emerald Other"})
        self.report.company_id = company
        self.env.invalidate_all()
        report = self.report.with_user(self.report_user)
        self.assertFalse(self.env['emerald.report'].with_user(self.report_user).search([('id', '=', report.id)]))
        with self.assertRaises(AccessError):
            report.get_page()
