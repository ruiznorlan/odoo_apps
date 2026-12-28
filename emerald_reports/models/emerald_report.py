# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import copy

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command

from odoo.addons.emerald_reports.engine import (
    ReportRun,
    attachment_ids,
    check_definition_fields,
    default_definition,
    normalize_definition,
    render_pdf,
)

DEFAULT_MAX_RECORDS = 50000


class EmeraldReport(models.Model):
    _name = 'emerald.report'
    _description = "Emerald Report"
    _order = 'name, id'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    description = fields.Text(translate=True)
    model_id = fields.Many2one(
        'ir.model', string="Data Model", required=True, ondelete='cascade', index=True,
        domain=[('transient', '=', False), ('abstract', '=', False)],
        help="The detail section is printed once per record of this model.",
    )
    model = fields.Char(related='model_id.model', string="Model Name")
    company_id = fields.Many2one(
        'res.company', string="Company", index='btree_not_null',
        help="Leave empty to share the report among all companies.",
    )
    definition = fields.Json(
        required=True,
        default=lambda self: normalize_definition(self.env, default_definition()),
    )

    show_in_print_menu = fields.Boolean(
        string="In the Print Menu",
        help="Print the selected records from the Print menu of the data model.",
    )
    print_action_id = fields.Many2one(
        'ir.actions.server', string="Print Action", readonly=True, copy=False, index='btree_not_null',
        groups='base.group_system',
    )

    @api.constrains('definition', 'model_id')
    def _check_definition_fields(self):
        for report in self:
            if report.model not in self.env:
                raise ValidationError(self.env._("The data model of this report is not available."))
            check_definition_fields(self.env[report.model], report.definition)

    def _prepare_create_values(self, vals_list):
        # Once completed with the default values, that may come from the context
        return [self._normalize_vals(vals) for vals in super()._prepare_create_values(vals_list)]

    @api.model_create_multi
    def create(self, vals_list):
        reports = super().create(vals_list)
        reports.filtered('show_in_print_menu')._update_print_actions()
        return reports

    def write(self, vals):
        result = super().write(self._normalize_vals(vals))
        if not vals.keys().isdisjoint(('show_in_print_menu', 'name', 'active', 'model_id')):
            self._update_print_actions()
        return result

    def unlink(self):
        actions_sudo = self.sudo().print_action_id
        result = super().unlink()
        actions_sudo.unlink()
        return result

    def copy(self, default=None):
        new_reports = super().copy(default)
        for report, new_report in zip(self, new_reports, strict=True):
            new_report._copy_images(report)
        return new_reports

    def _copy_images(self, origin):
        """ Give the report its own copy of the images uploaded to another one. """
        attachments = self.env['ir.attachment'].browse(attachment_ids(origin.definition)).exists()
        if not attachments:
            return
        new_ids = {
            attachment.id: attachment.copy({'res_id': self.id, 'res_model': self._name}).id
            for attachment in attachments
        }
        definition = copy.deepcopy(self.definition)
        for section in definition['sections']:
            for element in section['elements']:
                if element.get('attachment_id'):
                    element['attachment_id'] = new_ids.get(element['attachment_id'])
        self.definition = definition

    def _update_print_actions(self):
        """ Create, update or remove the actions of the Print menu.

        As superuser: designers cannot manage actions. The code only has the id of the report.
        """
        languages = [code for code, _name in self.env['res.lang'].get_installed()]
        for report in self.sudo():
            if not report.show_in_print_menu or not report.active:
                report.print_action_id.unlink()
                continue
            values = {
                'name': report.name,
                'model_id': report.model_id.id,
                'binding_model_id': report.model_id.id,
            }
            if report.print_action_id:
                report.print_action_id.write(values)
            else:
                report.print_action_id = self.env['ir.actions.server'].sudo().create({
                    **values,
                    'state': 'code',
                    'code': f"action = env['emerald.report'].browse({report.id}).action_print(records.ids)",
                    'binding_type': 'report',
                    # Also needed to run it without write access to the records
                    'group_ids': [Command.link(self.env.ref('emerald_reports.emerald_reports_group_user').id)],
                })
            for code in languages:
                report.print_action_id.with_context(lang=code).name = report.with_context(lang=code).name

    def action_print(self, record_ids):
        """ Download the report with only the given records. """
        self.ensure_one()
        self.check_access('read')
        return {
            'type': 'ir.actions.client',
            'tag': 'emerald_reports.print',
            'params': {'report_id': self.id, 'record_ids': list(record_ids)},
        }

    def _normalize_vals(self, vals):
        if 'definition' not in vals:
            return vals
        return {**vals, 'definition': normalize_definition(self.env, vals['definition'])}

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        if 'name' not in (default or {}):
            for report, vals in zip(self, vals_list, strict=True):
                vals['name'] = self.env._("%s (copy)", report.name)
        return vals_list

    def action_open_designer(self):
        return self._open_client_action('emerald_reports.emerald_report_action_designer')

    def action_open_viewer(self):
        return self._open_client_action('emerald_reports.emerald_report_action_viewer')

    def _open_client_action(self, xml_id):
        self.ensure_one()
        return {
            **self.env['ir.actions.client']._for_xml_id(xml_id),
            'name': self.name,
            'display_name': self.name,
            'context': {'active_id': self.id, 'active_model': self._name},
        }

    @api.readonly
    def get_page(self, number=1, definition=None):
        """ Return one composed page and the size of the report.

        :param int number: page to compose, moved to the last one if there are fewer
        :param dict definition: unsaved definition to use instead of the stored one,
            only for the users that could save it
        """
        self.ensure_one()
        if definition is not None:
            self.check_access('write')
        run = self._prepare_run(definition)
        number = min(max(int(number), 1), run.page_count)
        return {
            'number': number,
            'page_count': run.page_count,
            'record_count': run.record_count,
            'width': run.page_width,
            'height': run.page_height,
            'items': run.compose_page(number),
            'images': {key: image.data_uri for key, image in run.images.items()},
        }

    def _render_pdf(self, record_ids=None):
        """ Return the PDF as bytes, with the data the current user can read.

        :param list record_ids: records to print, among those of the report
        """
        self.ensure_one()
        return render_pdf(self._prepare_run(record_ids=record_ids))

    def _prepare_run(self, definition=None, record_ids=None):
        self.check_access('read')
        definition = normalize_definition(self.env, self.definition if definition is None else definition)
        max_records = self.env['ir.config_parameter'].sudo().get_int(
            'emerald_reports.max_records', DEFAULT_MAX_RECORDS,
        )
        return ReportRun(self.env, self.name, self.model, definition, max_records, record_ids)
