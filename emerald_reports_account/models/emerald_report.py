# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

INVOICE_DOMAIN = [('move_type', 'in', ('out_invoice', 'out_refund', 'out_receipt'))]


class EmeraldReport(models.Model):
    _inherit = 'emerald.report'

    is_invoice_template = fields.Boolean(
        string="Invoice Template",
        help="Can be chosen as the invoice template of a journal or a customer. Whoever prints "
             "or sends those invoices gets this report, even without access to Emerald Reports.",
    )
    invoice_action_id = fields.Many2one(
        'ir.actions.report', string="Invoice Report", readonly=True, copy=False, index='btree_not_null',
        groups='base.group_system',
    )

    @api.constrains('is_invoice_template', 'model_id', 'definition')
    def _check_invoice_template(self):
        for report in self:
            if report.is_invoice_template and report.model != 'account.move':
                raise ValidationError(self.env._("Only the reports of journal entries can be invoice templates."))
            if report.is_invoice_template:
                report._check_document_subreports()

    @api.model_create_multi
    def create(self, vals_list):
        reports = super().create(vals_list)
        reports.filtered('is_invoice_template')._update_invoice_actions()
        return reports

    def write(self, vals):
        result = super().write(vals)
        if not vals.keys().isdisjoint(('is_invoice_template', 'name', 'active', 'company_id')):
            self._update_invoice_actions()
        return result

    def unlink(self):
        actions_sudo = self.sudo().invoice_action_id
        result = super().unlink()
        actions_sudo.unlink()
        return result

    def _update_invoice_actions(self):
        """ Create, update or remove the reports that the journals and customers can choose.

        As superuser: designers cannot manage actions.
        """
        languages = [code for code, _name in self.env['res.lang'].get_installed()]
        for report in self.sudo():
            if not report.is_invoice_template or not report.active:
                report.invoice_action_id.unlink()
                continue
            if not report.invoice_action_id:
                report.invoice_action_id = self.env['ir.actions.report'].sudo().create({
                    'name': report.name,
                    'model': 'account.move',
                    'report_type': 'qweb-pdf',
                    'report_name': f'emerald_reports_account.report_{report.id}',
                    'is_invoice_report': True,
                })
            report.invoice_action_id.domain = str(INVOICE_DOMAIN + (
                [('company_id', 'child_of', report.company_id.id)] if report.company_id else []
            ))
            for code in languages:
                report.invoice_action_id.with_context(lang=code).name = report.with_context(lang=code).name
