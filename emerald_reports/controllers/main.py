# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
import logging

from werkzeug.exceptions import InternalServerError, NotFound

from odoo.exceptions import UserError
from odoo.http import Controller, request, route
from odoo.http.dispatcher import serialize_exception
from odoo.http.stream import content_disposition
from odoo.tools.misc import html_escape

from odoo.addons.emerald_reports.models.emerald_report import EXPORT_FORMATS

_logger = logging.getLogger(__name__)


class EmeraldReportsController(Controller):

    @route('/emerald_reports/export', type='http', auth='user', readonly=True)
    def export_reports(self, report_ids='', **kwargs):
        """ Download the design of some reports, to import them in another database.

        :param report_ids: separated by commas
        """
        reports = request.env['emerald.report'].browse(
            [int(report_id) for report_id in report_ids.split(',') if report_id.isdecimal()],
        ).exists()
        if not reports:
            raise NotFound
        name = reports.name if len(reports) == 1 else request.env._("Reports")
        content = json.dumps(reports._export_reports(), ensure_ascii=False, indent=1).encode()
        return request.make_response(content, headers=[
            ('Content-Type', 'application/json; charset=utf-8'),
            ('Content-Length', len(content)),
            ('Content-Disposition', content_disposition(f'{name}.json')),
            ('X-Content-Type-Options', 'nosniff'),
        ])

    @route('/emerald_reports/<int:report_id>/<string:file_format>', type='http', auth='user', readonly=True)
    def report_file(self, report_id, file_format, company_ids='', record_ids=None, parameters=None, **kwargs):
        """ Download a report.

        :param file_format: one of ``EXPORT_FORMATS``
        :param company_ids: active companies in the web client, separated by
            commas, to print the same records as the preview
        :param record_ids: records to print, separated by commas, all by default
        :param parameters: values of the parameters, as JSON
        """
        if file_format not in EXPORT_FORMATS:
            raise NotFound
        extension, mimetype = EXPORT_FORMATS[file_format]
        report = request.env['emerald.report'].browse(report_id)
        allowed_company_ids = [int(company_id) for company_id in company_ids.split(',') if company_id.isdecimal()]
        if allowed_company_ids:
            report = report.with_context(allowed_company_ids=allowed_company_ids)
        if not report.exists():
            raise NotFound
        try:
            try:
                values = json.loads(parameters) if parameters else None
            except ValueError:
                raise UserError(request.env._("The values of the parameters are not valid.")) from None
            ids = None if record_ids is None else [int(record_id) for record_id in record_ids.split(',') if record_id.isdecimal()]
            if ids is None or file_format != 'pdf':
                content = report._render(file_format, values, ids)
            else:
                content = report._render_pdf(ids, values)
            filename = f"{report.name}.{extension}"
        except Exception as error:
            _logger.warning("Error while printing the report %s", report_id, exc_info=True)
            # The download service of the web client shows this as an error dialog
            response = request.make_response(html_escape(json.dumps({
                'code': 0,
                'message': "Odoo Server Error",
                'data': serialize_exception(error),
            })))
            response.status_code = 500
            raise InternalServerError(response=response) from error
        return request.make_response(content, headers=[
            ('Content-Type', mimetype),
            ('Content-Length', len(content)),
            ('Content-Disposition', content_disposition(filename)),
            ('X-Content-Type-Options', 'nosniff'),
        ])
