# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain

MANAGER_GROUP = 'account.group_account_manager'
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

    # The invoices are official documents: what they print is up to who manages the accounting

    @api.model
    def _get_locked_ids(self):
        """ Return the templates, and the reports that they print inside, if the user cannot change them. """
        if self.env.su or self.env.user.has_group(MANAGER_GROUP):
            return []
        templates = self.sudo().with_context(active_test=False).search([('is_invoice_template', '=', True)])
        ids = set(templates.ids)
        for template in templates:
            ids.update(template._get_subreports().ids)
        return sorted(ids)

    @api.model
    def _access_domain(self, operation):
        # Also applied to the images of the reports
        domain = super()._access_domain(operation)
        if operation in ('write', 'unlink') and (locked_ids := self._get_locked_ids()):
            domain &= Domain('id', 'not in', locked_ids)
        return domain

    def _make_access_error_message(self, operation, domain):
        locked = self.browse(self._get_locked_ids()) & self if operation in ('write', 'unlink') else self.browse()
        if locked and not domain.is_false():
            return locked._make_template_error()
        return super()._make_access_error_message(operation, domain)

    def _make_template_error(self):
        return AccessError(self.env._(
            "“%s” is used to print the invoices. Only the administrators of the accounting can change it.",
            self[:1].sudo().name,
        ))

    def _check_new_templates(self):
        templates = self.filtered('is_invoice_template')
        if templates and templates._get_locked_ids():
            raise templates._make_template_error()

    @api.model_create_multi
    def create(self, vals_list):
        reports = super().create(vals_list)
        reports.filtered('is_invoice_template')._update_invoice_actions()
        # Also when it comes from a default value
        reports._check_new_templates()
        return reports

    def write(self, vals):
        others = self.filtered(lambda report: not report.is_invoice_template)
        result = super().write(vals)
        others._check_new_templates()
        if not vals.keys().isdisjoint(('is_invoice_template', 'name', 'active', 'company_id')):
            self._update_invoice_actions()
        return result

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        if self._get_locked_ids() and 'is_invoice_template' not in (default or {}):
            # The designers prepare their changes in a copy
            for vals in vals_list:
                vals['is_invoice_template'] = False
        return vals_list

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
