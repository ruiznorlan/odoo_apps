# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io

from odoo import models


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _pre_render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        action = self._get_report(report_ref)
        report_sudo = self.env['emerald.report'].sudo().search([('invoice_action_id', '=', action.id)], limit=1)
        if not report_sudo:
            return super()._pre_render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        streams = {}
        for invoice in self.env['account.move'].browse([res_ids] if isinstance(res_ids, int) else res_ids):
            # With the logo and the currency of the company of the invoice
            report = report_sudo.sudo(self.env.su).with_company(invoice.company_id)
            streams[invoice.id] = {'stream': io.BytesIO(report._render_document(invoice.id)), 'attachment': None}
        return streams, 'pdf'
