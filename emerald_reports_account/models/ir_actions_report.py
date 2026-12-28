# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io

from odoo import models

STANDARD_TEMPLATE = 'account.account_invoices'


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _get_emerald_template(self, report_ref):
        """ Return the report of Emerald Reports, as superuser, that an action prints. """
        action = self._get_report(report_ref)
        return self.env['emerald.report'].sudo().search([('invoice_action_id', '=', action.id)], limit=1)

    def _pre_render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        report_sudo = self._get_emerald_template(report_ref)
        if not report_sudo:
            return super()._pre_render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        invoices = self.env['account.move'].browse(res_ids)
        is_proforma = (data or {}).get('proforma') or self.env.context.get('proforma_invoice')
        # The customers only get the template chosen for them, not any other one
        is_allowed = self.env.user._is_internal() or all(
            self.env['account.move.send']._get_default_pdf_report_id(invoice) == report_sudo.invoice_action_id
            for invoice in invoices
        )
        if is_proforma or not is_allowed:
            # The template of Odoo tells that it is not the official invoice
            return super()._pre_render_qweb_pdf(STANDARD_TEMPLATE, res_ids=res_ids, data=data)
        reader = self.env.ref('emerald_reports_account.user_template').sudo()
        streams = {}
        for invoice in invoices:
            # With the logo and the currency of the company of the invoice, in the language of the customer
            report = report_sudo.sudo(self.env.su).with_context(
                allowed_company_ids=invoice.company_id.ids, lang=invoice.partner_id.lang or self.env.lang,
                tz=self.env.context.get('tz') or self.env.user.tz,
            )
            # Never as superuser, as in the portal, nor with what the sender can read
            content = report._render_document(invoice.id, reader=reader)
            streams[invoice.id] = {'stream': io.BytesIO(content), 'attachment': None}
        return streams, 'pdf'

    def _render_qweb_html(self, report_ref, docids, data=None):
        # The page of the invoice in the portal
        if self._get_emerald_template(report_ref):
            report_ref = STANDARD_TEMPLATE
        return super()._render_qweb_html(report_ref, docids, data=data)
