# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io
from collections import OrderedDict

from odoo import api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from .emerald_report_document import DOCUMENT_PREFIX


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def unlink(self):
        if 'emerald_reports' not in self.pool.uninstalling_modules:
            # Not left to the database: the user of the document is no longer needed
            self.env['emerald.report'].sudo().with_context(active_test=False).search(
                [('replaced_action_id', 'in', self.ids)],
            ).replaced_action_id = False
        return super().unlink()

    @api.model
    def _get_standard_action(self, model_name):
        """ Return the main PDF of Odoo of a model, if it has any. """
        return self.sudo().search([
            ('model', '=', model_name), ('report_type', '=', 'qweb-pdf'), ('report_name', 'not like', DOCUMENT_PREFIX),
        ], order='id', limit=1)

    @api.model
    def _get_emerald_reports(self, action):
        """ Return the reports that are printed with an action, of any company, as superuser. """
        reports = self.env['emerald.report'].sudo().with_context(active_test=True)
        return reports.search(
            Domain('document_action_id', '=', action.id) | Domain('replaced_action_id', '=', action.id),
        ) if action else reports

    @api.model
    def _use_standard(self, action, data):
        """ Return whether a document has to be printed with the template of Odoo. """
        if (data or {}).get('proforma') or self.env.context.get('proforma_invoice'):
            # It tells that it is not the official document
            return True
        # The customers only get the report that Odoo has chosen for them, not any other one
        return action.report_name.startswith(DOCUMENT_PREFIX) and not self.env.su and not self.env.user._is_internal()

    def _pre_render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        action = self._get_report(report_ref)
        if self._get_emerald_reports(action) and not self._use_standard(action, data):
            # The tests of Odoo print HTML to avoid the browser, that these reports do not need
            self = self.with_context(force_report_rendering=True)  # noqa: PLW0642
        return super()._pre_render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _render_qweb_pdf_prepare_streams(self, report_ref, data, res_ids=None):
        # Here, and not before, so other modules still complete the PDF: the XML of the invoices, the cover of the quotations...
        action = self._get_report(report_ref)
        reports = self._get_emerald_reports(action)
        if not reports or not res_ids:
            return super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)
        is_own = action.report_name.startswith(DOCUMENT_PREFIX)
        if self._use_standard(action, data):
            standard = self._get_standard_action(action.model) if is_own else action
            if not standard:
                raise AccessError(self.env._("You cannot print “%s”.", action.name))
            return super()._render_qweb_pdf_prepare_streams(standard, data, res_ids=res_ids)

        is_saved = action.attachment and len(res_ids) == len(set(res_ids)) and not self.env.context.get('report_pdf_no_attachment')
        streams = {}
        for record in self.env[action.model].browse(dict.fromkeys(res_ids)):
            report = reports if is_own else reports._get_for_document(record.sudo())
            attachment = action.retrieve_attachment(record) if is_saved else None
            if report and not (attachment and action.attachment_use):
                content = report.sudo(self.env.su)._render_official(record)
                streams[record.id] = {'stream': io.BytesIO(content), 'attachment': attachment}
        if not streams:
            return super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)
        # The ones of other companies, and the ones that are already saved. One by one: Odoo cannot always separate them
        for res_id in dict.fromkeys(res_ids):
            if res_id not in streams:
                [streams[res_id]] = super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=[res_id]).values()
        if len(res_ids) != len(streams):
            # As Odoo does with the repeated ones
            merged = self._merge_pdfs([io.BytesIO(streams[res_id]['stream'].getvalue()) for res_id in res_ids])
            return {False: {'stream': merged, 'attachment': None}}
        return OrderedDict((res_id, streams[res_id]) for res_id in res_ids)

    @api.model
    def _render_qweb_html(self, report_ref, docids, data=None):
        # The page of the portal. The replaced reports keep theirs
        action = self._get_report(report_ref)
        if not action.report_name.startswith(DOCUMENT_PREFIX):
            return super()._render_qweb_html(report_ref, docids, data=data)
        if standard := self._get_standard_action(action.model):
            return super()._render_qweb_html(standard, docids, data=data)
        report = self._get_emerald_reports(action)
        if not report or self._use_standard(action, data):
            raise AccessError(self.env._("You cannot print “%s”.", action.name))
        docids = [docids] if isinstance(docids, int) else docids
        return b''.join(
            report.sudo(self.env.su)._render_official(record, file_format='html') for record in self.env[action.model].browse(docids)
        ), 'html'
