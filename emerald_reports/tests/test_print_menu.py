# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports import uninstall_hook


@tagged('post_install', '-at_install')
class TestPrintMenu(HttpCase, EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.create_report(detail=(20, [cls.element('n', 'field', field='name', width=200)]))
        cls.partners = cls.env['res.partner'].create([{'name': f"Emerald {number}"} for number in range(3)])

    def get_print_actions(self, user):
        self.env.invalidate_all()
        bindings = self.env['ir.actions.actions'].with_user(user).get_bindings('res.partner')
        return [action['name'] for action in bindings.get('report', ())]

    def test_print_menu_follows_the_report(self):
        report = self.report.with_user(self.designer)
        self.assertNotIn("Test Report", self.get_print_actions(self.report_user))
        report.show_in_print_menu = True
        self.assertIn("Test Report", self.get_print_actions(self.report_user))
        self.assertNotIn("Test Report", self.get_print_actions(self.internal_user))
        report.name = "Renamed"
        self.assertIn("Renamed", self.get_print_actions(self.report_user))
        report.active = False
        self.assertNotIn("Renamed", self.get_print_actions(self.report_user))
        report.active = True
        self.assertIn("Renamed", self.get_print_actions(self.report_user))
        # A copy has its own action
        report.copy({'name': "Copy"})
        self.assertIn("Copy", self.get_print_actions(self.report_user))
        action = report.sudo().print_action_id
        report.unlink()
        self.assertFalse(action.exists())
        self.assertNotIn("Renamed", self.get_print_actions(self.report_user))

    def test_run_action(self):
        self.report.show_in_print_menu = True
        action = self.report.print_action_id
        context = {'active_model': 'res.partner', 'active_ids': self.partners[:2].ids, 'active_id': self.partners[0].id}
        result = self.env['ir.actions.server'].browse(action.id).with_user(self.report_user).with_context(**context).run()
        self.assertEqual(result['tag'], 'emerald_reports.print')
        self.assertEqual(result['params'], {
            'report_id': self.report.id, 'name': "Test Report", 'record_ids': self.partners[:2].ids, 'has_parameters': False,
        })
        with self.assertRaises(AccessError):
            self.env['ir.actions.server'].browse(action.id).with_user(self.internal_user).with_context(**context).run()

    def test_only_the_given_records(self):
        run = self.report._prepare_run(record_ids=self.partners[1:].ids)
        self.assertEqual(run.ids, self.partners[1:].ids)
        self.assertEqual(self.report._prepare_run(record_ids=[]).ids, [])
        # The filter of the report still applies
        self.report.definition = self.grouped_definition([], {}, domain="[('name', '=', 'Emerald 2')]")
        self.assertEqual(self.report._prepare_run(record_ids=self.partners.ids).ids, self.partners[2].ids)

    def test_archived_records(self):
        self.partners[0].active = False
        self.assertEqual(self.report._prepare_run(record_ids=self.partners.ids).record_count, 3)
        self.assertNotIn(self.partners[0].id, self.report._prepare_run().ids)
        self.report.definition = self.grouped_definition([], {}, domain="[('active', '=', True)]")
        self.assertEqual(self.report._prepare_run(record_ids=self.partners.ids).record_count, 2)

    def test_reports_of_other_companies(self):
        self.report.show_in_print_menu = True
        self.report.company_id = self.env['res.company'].create({'name': "Other"})
        self.assertNotIn("Test Report", self.get_print_actions(self.report_user))
        self.report_user.company_ids += self.report.company_id
        user = self.report_user.with_context(allowed_company_ids=self.report_user.company_ids.ids)
        self.env.invalidate_all()
        bindings = self.env['ir.actions.actions'].with_user(user).with_context(user.env.context).get_bindings('res.partner')
        self.assertIn("Test Report", [action['name'] for action in bindings['report']])

    def test_uninstall(self):
        self.report.show_in_print_menu = True
        action = self.report.print_action_id
        uninstall_hook(self.env)
        self.assertFalse(action.exists())

    def test_record_ids_do_not_give_access(self):
        self.env['ir.access'].create({
            'name': "Hide", 'model_id': self.env['ir.model']._get_id('res.partner'), 'operation': 'crud',
            'domain': f"[('id', '!=', {self.partners[0].id})]",
        })
        run = self.report.with_user(self.report_user)._prepare_run(record_ids=self.partners.ids)
        self.assertEqual(run.ids, self.partners[1:].ids)

    def test_download(self):
        self.authenticate('emerald_user', 'emerald_user')
        url = f'/emerald_reports/{self.report.id}/pdf'
        response = self.url_open(url, data={
            'record_ids': ','.join(map(str, self.partners.ids)), 'csrf_token': self.csrf_token(),
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b'%PDF'))
