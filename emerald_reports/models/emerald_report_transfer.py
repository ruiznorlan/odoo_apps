# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Reports in a file, to take them to another database.

What only means something in its database is left out: the companies, the groups, the sample
document and the records chosen as initial values of the parameters. The rest goes through
the same checks as a report made by hand.
"""

import base64
import binascii
import copy

from odoo import api, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tools import BinaryBytes
from odoo.tools.mimetypes import guess_mimetype

from .emerald_report import SQL_GROUP
from odoo.addons.emerald_reports.engine import normalize_definition

FORMAT_NAME = 'emerald_reports'
FORMAT_VERSION = 1
MAX_REPORTS = 200
IMAGE_TYPES = ('image/png', 'image/jpeg', 'image/gif', 'image/webp')


class EmeraldReport(models.Model):
    _inherit = 'emerald.report'

    def action_export(self):
        """ Download a file with the reports and the ones that they print inside. """
        self.check_access('write')
        return {
            'type': 'ir.actions.act_url',
            'url': f"/emerald_reports/export?report_ids={','.join(map(str, self.ids))}",
            'target': 'download',
        }

    def _export_reports(self):
        """ Return the reports as data for a JSON file, the subreports first. """
        # Reading them is not enough: the design tells what the users do not see
        self.check_access('write')
        reports = self.browse()
        for report in self:
            reports |= report._get_subreports() | report
        reports.check_access('write')
        if len(reports) > MAX_REPORTS:
            raise UserError(self.env._("A file cannot have more than %s reports. Export them in several parts.", MAX_REPORTS))
        # A report of the selection can also be a subreport of a later one
        reports = reports.sorted(lambda report: bool(report._get_subreports()))
        images = {}
        return {
            'format': FORMAT_NAME, 'version': FORMAT_VERSION,
            'reports': [report._export_report(images) for report in reports],
            'images': images,
        }

    def _export_report(self, images):
        definition = copy.deepcopy(normalize_definition(self.env, self.definition))
        for parameter in definition['parameters']:
            if parameter['type'] == 'record':
                parameter['default'] = [] if parameter['multiple'] else None
        subreport_ids = self._get_subreports().ids
        for section in definition['sections']:
            for element in section['elements']:
                if element.get('report_id') and element['report_id'] not in subreport_ids:
                    # It was deleted
                    element.update({'report_id': None, 'links': []})
                if attachment_id := element.get('attachment_id'):
                    attachment = self.env['ir.attachment'].browse(attachment_id).exists()
                    if attachment.res_model == self._name and attachment.res_id == self.id and attachment.raw:
                        images[str(attachment_id)] = attachment.raw.to_base64()
                    else:
                        element['attachment_id'] = None
        result = {
            'id': self.id,
            'name': self.name,
            'description': self.description or '',
            'source_type': self.source_type,
            'model': self.model or '',
            'definition': definition,
        }
        if self.source_type == 'sql':
            result['sql_query'] = self.sql_query
            result['columns'] = [
                {'name': column.name, 'label': column.label, 'type': column.type, 'currency_column': column.currency_column or ''}
                for column in self.sql_column_ids
            ]
        return result

    @api.model
    def _import_reports(self, data):
        """ Create the reports of a file, for who could create them by hand.

        :param dict data: as returned by :meth:`_export_reports`, but it can come from anywhere
        """
        self.browse().check_access('create')
        try:
            self._check_file(data)
            images = {key: self._read_image(content) for key, content in data['images'].items()}
            reports = self.browse()
            new_ids = {}
            for values in data['reports']:
                report = self._import_report(values, images, new_ids)
                new_ids[values['id']] = report.id
                reports |= report
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise UserError(self.env._("The file with the reports is damaged.")) from error
        return reports

    @api.model
    def _check_file(self, data):
        if data['format'] != FORMAT_NAME or not 0 < len(data['reports']) <= MAX_REPORTS:
            raise ValueError
        if data['version'] != FORMAT_VERSION:
            raise UserError(self.env._("The file was exported by a newer version of the module. Update it first."))

    @api.model
    def _read_image(self, content):
        try:
            image = base64.b64decode(content, validate=True)
        except binascii.Error as error:
            raise ValueError from error
        # Never what the file says: an SVG can have scripts
        if guess_mimetype(image) not in IMAGE_TYPES:
            raise UserError(self.env._("An image of the file is not valid."))
        return image

    @api.model
    def _import_report(self, values, images, new_ids):
        name = values['name']
        if not all(isinstance(values[key], str) for key in ('name', 'description', 'model')):
            raise TypeError
        is_query = values['source_type'] == 'sql'
        if is_query and not self.env.user.has_group(SQL_GROUP):
            raise AccessError(self.env._("“%s” is an SQL report. Only the SQL designers can import it.", name))
        model = self.env['ir.model'].search([('model', '=', values['model']), ('transient', '=', False), ('abstract', '=', False)])
        if not model and (values['model'] or not is_query):
            raise UserError(self.env._(
                "“%(report)s” uses the model %(model)s, that this database does not have. Install its application first.",
                report=name, model=values['model'],
            ))
        # Its version can be older than the one of the module
        definition = normalize_definition(self.env, values['definition'])
        used = {}
        for section in definition['sections']:
            for element in section['elements']:
                if element.get('attachment_id'):
                    used[element['id']] = images[str(element['attachment_id'])]
                    element['attachment_id'] = None
                if element.get('report_id'):
                    # The subreports go before
                    element['report_id'] = new_ids[element['report_id']]
        columns = values['columns'] if is_query else []
        report = self.create({
            'name': name,
            'description': values['description'],
            'source_type': values['source_type'],
            'model_id': model.id,
            'definition': definition,
            **({
                'sql_query': values['sql_query'],
                'sql_column_ids': [Command.create({
                    'sequence': sequence, 'name': column['name'], 'label': column['label'], 'type': column['type'],
                    'currency_column': column['currency_column'],
                }) for sequence, column in enumerate(columns)],
            } if is_query else {}),
        })
        if used:
            attachments = self.env['ir.attachment'].create([
                {'name': element_id, 'raw': BinaryBytes(image), 'res_model': self._name, 'res_id': report.id}
                for element_id, image in used.items()
            ])
            new_attachments = dict(zip(used, attachments.ids, strict=True))
            for section in definition['sections']:
                for element in section['elements']:
                    if element['id'] in new_attachments:
                        element['attachment_id'] = new_attachments[element['id']]
            report.definition = definition
        return report
