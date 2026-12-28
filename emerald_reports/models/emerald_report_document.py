# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
""" Reports that Odoo prints as the document of a record, of any model.

They are printed for whoever gets the document, as the customers in the portal, so they always read the data
with the permissions of the same user, and only the administrators can choose and change them.
"""

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

ADMIN_GROUP = 'base.group_system'
DOCUMENT_PREFIX = 'emerald_reports.document_'
# Odoo builds them with several records, or with the original files
NOT_REPLACEABLE = ('hr_expense.report_expense', 'account.report_original_vendor_bill')


class EmeraldReport(models.Model):
    _inherit = 'emerald.report'

    # Never copied: the designers prepare their changes in a copy
    is_document = fields.Boolean(
        string="Use as an Odoo Document", copy=False, groups=ADMIN_GROUP,
        help="Add it to the reports of Odoo of its data model, to choose it where they are chosen, "
             "as in the email templates or in the invoice template of a journal.",
    )
    replaced_action_id = fields.Many2one(
        'ir.actions.report', string="Replaces", copy=False, index='btree_not_null', ondelete='set null', groups=ADMIN_GROUP,
        help="Report of Odoo that is printed with this one instead: from its buttons, emails and the portal.",
    )
    document_user_id = fields.Many2one(
        'res.users', string="Print with the Permissions of", copy=False, ondelete='restrict', groups=ADMIN_GROUP,
        compute='_compute_document_user_id', store=True, readonly=False,
        help="The document only shows what this user can read, whoever prints or receives it.",
    )
    document_action_id = fields.Many2one(
        'ir.actions.report', string="Odoo Report", readonly=True, copy=False, index='btree_not_null', groups=ADMIN_GROUP,
    )

    @api.depends('is_document', 'replaced_action_id')
    def _compute_document_user_id(self):
        for report in self:
            if not report._is_official():
                report.document_user_id = False
            elif not report.document_user_id and self.env.uid != SUPERUSER_ID:
                report.document_user_id = self.env.user

    def _is_official(self):
        """ Return whether Odoo prints this report as the document of its records. """
        return bool(self.is_document or self.replaced_action_id)

    @api.constrains('is_document', 'replaced_action_id', 'document_user_id', 'model_id', 'definition', 'company_id', 'active')
    def _check_document(self):
        for report in self:
            if not report._is_official():
                continue
            if not report.model_id:
                raise ValidationError(self.env._("Only the reports with a data model can be documents of Odoo."))
            user = report.document_user_id
            if not user or user.id == SUPERUSER_ID or not user._is_internal():
                raise ValidationError(self.env._("Choose the internal user whose permissions are used to print the document."))
            if report.company_id and report.company_id not in user.company_ids:
                raise ValidationError(self.env._(
                    "%(user)s does not have access to the company %(company)s.", user=user.name, company=report.company_id.name,
                ))
            report._check_document_subreports()
            if action := report.replaced_action_id:
                if action.model != report.model or action.report_type != 'qweb-pdf' or action.report_name.startswith(DOCUMENT_PREFIX):
                    raise ValidationError(self.env._("“%s” is not a PDF of Odoo of the same data model.", action.name))
                if action.report_name in NOT_REPLACEABLE:
                    raise ValidationError(self.env._("“%s” cannot be replaced: Odoo prints it with several documents or files.", action.name))
                if report.active and self.search_count([
                    ('replaced_action_id', '=', action.id), ('company_id', '=', report.company_id.id), ('id', '!=', report.id), ('active', '=', True),
                ], limit=1):
                    raise ValidationError(self.env._("Another report already replaces “%s”.", action.name))

    # -------------------------------------------------------------------------
    # Access
    # -------------------------------------------------------------------------

    @api.model
    def _get_locked_ids(self):
        """ Return the documents, and the reports that they print inside, if the user cannot change them. """
        if self.env.su or self.env.user.has_group(ADMIN_GROUP):
            return []
        documents = self.sudo().with_context(active_test=False).search(
            Domain('is_document', '=', True) | Domain('replaced_action_id', '!=', False),
        )
        ids = set(documents.ids)
        for document in documents:
            ids.update(document._get_subreports().ids)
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
            return AccessError(self.env._(
                "Odoo prints “%s” as a document. Only the administrators can change it: duplicate it to prepare your changes.",
                locked[:1].sudo().name,
            ))
        return super()._make_access_error_message(operation, domain)

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        reports = super().create(vals_list)
        reports.sudo().filtered('is_document')._update_document_actions()
        return reports

    def write(self, vals):
        result = super().write(vals)
        if not vals.keys().isdisjoint(('is_document', 'name', 'active', 'model_id', 'company_id')):
            self._update_document_actions()
        return result

    def unlink(self):
        actions_sudo = self.sudo().document_action_id
        result = super().unlink()
        actions_sudo.unlink()
        return result

    def _update_document_actions(self):
        """ Create, update or remove the reports of Odoo that print these ones. """
        languages = [code for code, _name in self.env['res.lang'].get_installed()]
        for report in self.sudo():
            if not report.is_document or not report.active:
                report.document_action_id.unlink()
                continue
            if report.document_action_id.model not in (False, report.model):
                # Who had chosen it, as an email template, would print a record of another model
                report.document_action_id.unlink()
            standard = self.env['ir.actions.report']._get_standard_action(report.model)
            values = {
                'model': report.model,
                'print_report_name': standard.print_report_name or "object.display_name",
                'domain': str([('company_id', 'child_of', report.company_id.id)])
                if report.company_id and 'company_id' in self.env[report.model]._fields else False,
            }
            if 'is_invoice_report' in standard._fields:
                # Added by the invoicing: only these ones can be chosen as invoice template
                values['is_invoice_report'] = standard.is_invoice_report
            if report.document_action_id:
                report.document_action_id.write(values)
            else:
                report.document_action_id = self.env['ir.actions.report'].sudo().create({
                    **values, 'name': report.name, 'report_type': 'qweb-pdf', 'report_name': f'{DOCUMENT_PREFIX}{report.id}',
                })
            for code in languages:
                report.document_action_id.with_context(lang=code).name = report.with_context(lang=code).name

    # -------------------------------------------------------------------------
    # Printing
    # -------------------------------------------------------------------------

    def _get_for_document(self, record):
        """ Return which of these reports prints a record: the one of its company, of the nearest parent, or the shared one. """
        companies = record.company_id if 'company_id' in record._fields else self.env.company
        reports = self.filtered(lambda report: not report.company_id or report.company_id in companies.parent_ids)
        return reports.sorted(lambda report: len(report.company_id.parent_ids), reverse=True)[:1]

    def _render_official(self, record, file_format='pdf'):
        """ Return what Odoo prints as the document of a record.

        It is always the same, whoever asks for it: with the permissions of the user chosen by the administrator,
        the company of the document and the language of its contact.
        """
        self.ensure_one()
        # With the companies of whoever prints it, that can be others
        self._check_documents(record.ids)
        report_sudo, record_sudo = self.sudo(), record.sudo()
        reader = report_sudo.document_user_id
        company = record_sudo.company_id if 'company_id' in record._fields else record_sudo.env['res.company']
        if not company:
            company = report_sudo.company_id or self.env.company
            if company not in reader.company_ids:
                company = reader.company_id
        elif company not in reader.company_ids:
            raise AccessError(self.env._(
                "“%(report)s” is printed with the permissions of %(user)s, who does not have access to the company %(company)s.",
                report=report_sudo.name, user=reader.name, company=company.name,
            ))
        contact = record._fields.get('partner_id')
        lang = record_sudo.partner_id.lang if contact and contact.comodel_name == 'res.partner' else False
        report = self.with_user(reader).with_context(
            allowed_company_ids=company.ids, lang=lang or self.env.lang, tz=self.env.context.get('tz') or self.env.user.tz,
        )
        if not record.with_env(report.env).has_access('read'):
            raise UserError(self.env._(
                "“%(report)s” is printed with the permissions of %(user)s, who cannot read this document. "
                "An administrator can choose another user in the report.",
                report=report_sudo.name, user=reader.name,
            ))
        return report._render_document(record.id, user_name=self.env.user.name, file_format=file_format)
