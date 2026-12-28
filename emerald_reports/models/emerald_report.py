# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.emerald_reports.engine import (
    ReportRun,
    default_definition,
    field_paths,
    normalize_definition,
    render_pdf,
)
from odoo.addons.emerald_reports.engine.datasource import resolve_path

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

    @api.constrains('definition', 'model_id')
    def _check_definition_fields(self):
        for report in self:
            if report.model not in self.env:
                raise ValidationError(self.env._("The data model of this report is not available."))
            for path in field_paths(report.definition):
                resolve_path(self.env[report.model], path)

    def _prepare_create_values(self, vals_list):
        # Once completed with the default values, that may come from the context
        return [self._normalize_vals(vals) for vals in super()._prepare_create_values(vals_list)]

    def write(self, vals):
        return super().write(self._normalize_vals(vals))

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
        }

    def _render_pdf(self):
        """ Return the PDF as bytes, with the data the current user can read. """
        self.ensure_one()
        return render_pdf(self._prepare_run())

    def _prepare_run(self, definition=None):
        self.check_access('read')
        definition = normalize_definition(self.env, self.definition if definition is None else definition)
        max_records = self.env['ir.config_parameter'].sudo().get_int(
            'emerald_reports.max_records', DEFAULT_MAX_RECORDS,
        )
        return ReportRun(self.env, self.name, self.model, definition, max_records)
