# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import copy
from functools import partial

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command, Domain
from odoo.tools.misc import get_lang

from odoo.addons.emerald_reports.engine import (
    ELEMENT_CONDITIONS,
    MAX_QUERY_LENGTH,
    RECORD_TARGET,
    SECTION_CONDITIONS,
    Column,
    FormulaSet,
    ParameterSet,
    ReportRun,
    SqlSource,
    attachment_ids,
    can_link,
    check_columns,
    check_definition_fields,
    default_definition,
    detect_columns,
    get_credentials,
    get_field_type,
    get_parameters,
    merge_column,
    normalize_definition,
    render_csv,
    render_docx,
    render_html,
    render_pdf,
    render_xlsx,
    render_xlsx_data,
    resolve_path,
    subreport_elements,
    translate_definition,
)

DEFAULT_MAX_RECORDS = 50000
MAX_GROUPS_IN_OUTLINE = 5000
MAX_MATCHES = 1000
MAX_SEARCH_LENGTH = 200
# {format: (extension, MIME type)}
EXPORT_FORMATS = {
    'pdf': ('pdf', 'application/pdf'),
    'xlsx': ('xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
    'xlsx_data': ('xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
    'csv': ('csv', 'text/csv; charset=utf-8'),
    'docx': ('docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
    'html': ('html', 'text/html; charset=utf-8'),
}
SQL_GROUP = 'emerald_reports.emerald_reports_group_sql_designer'


class EmeraldReport(models.Model):
    _name = 'emerald.report'
    _description = "Emerald Report"
    _order = 'name, id'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    description = fields.Text(translate=True)
    source_type = fields.Selection(
        [('model', "Data model"), ('sql', "SQL query")], string="Source", required=True, default='model',
    )
    model_id = fields.Many2one(
        'ir.model', string="Data Model", ondelete='cascade', index=True,
        domain=[('transient', '=', False), ('abstract', '=', False)],
        help="The detail section is printed once per record of this model. In an SQL report, "
             "the model of the documents that it prints, if the query uses :record_id.",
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

    # Copied in copy_data: the other designers cannot read them
    sql_query = fields.Text(string="Query", copy=False, groups=SQL_GROUP)
    sql_column_ids = fields.One2many('emerald.report.column', 'report_id', string="Columns", copy=False, groups=SQL_GROUP)
    sql_sample_id = fields.Many2oneReference(
        string="Sample Document", model_field='model', copy=False, groups=SQL_GROUP,
        help="Document printed in the preview.",
    )
    sql_warning = fields.Text(compute='_compute_sql_warning', groups=SQL_GROUP)
    group_ids = fields.Many2many(
        'res.groups', string="Allowed Groups", copy=False, groups=SQL_GROUP,
        help="Who can open an SQL report. They see every row of the query, whatever their access rights are.",
    )

    show_in_print_menu = fields.Boolean(
        string="In the Print Menu",
        help="Print the selected records from the Print menu of the data model.",
    )
    print_action_id = fields.Many2one(
        'ir.actions.server', string="Print Action", readonly=True, copy=False, index='btree_not_null',
        groups='base.group_system',
    )

    @api.depends('source_type', 'sql_query', 'sql_column_ids.name', 'definition', 'group_ids')
    def _compute_sql_warning(self):
        for report in self:
            warnings = []
            if report.source_type == 'sql':
                if not get_credentials():
                    warnings.append(self.env._(
                        "The SQL reports are not configured in this server: follow the guide of the module to create their PostgreSQL user.",
                    ))
                if not get_parameters(report.sql_query) & {'company_ids', 'record_id'}:
                    warnings.append(self.env._("The query does not use :company_ids. It can show data of all the companies."))
                if not report.group_ids:
                    warnings.append(self.env._("Without allowed groups, only the SQL designers can open this report."))
                if report.sql_column_ids:
                    try:
                        report._check_sql_columns()
                    except ValidationError as error:
                        warnings.append(str(error))
            report.sql_warning = '\n'.join(warnings)

    def _check_sql_columns(self):
        check_columns(self.env, normalize_definition(self.env, self.definition), {column.name: column.type for column in self.sudo().sql_column_ids})

    @api.constrains('source_type', 'model_id', 'sql_query', 'show_in_print_menu')
    def _check_source(self):
        for report in self.sudo():
            if report.source_type == 'model':
                if not report.model_id:
                    raise ValidationError(self.env._("Choose the data model of the report."))
                continue
            if not (report.sql_query or '').strip():
                raise ValidationError(self.env._("Write the query of the report."))
            if len(report.sql_query) > MAX_QUERY_LENGTH:
                raise ValidationError(self.env._("The query is too long."))
            uses_record = 'record_id' in get_parameters(report.sql_query)
            if report.model_id and not uses_record:
                raise ValidationError(self.env._(
                    "A report of documents must use :record_id in its query. Otherwise it would print data of other documents.",
                ))
            if uses_record and not report.model_id:
                raise ValidationError(self.env._("The query uses :record_id: choose the model of the documents that it prints."))
            if report.show_in_print_menu and not report.model_id:
                raise ValidationError(self.env._("Only the SQL reports of documents can be in the Print menu."))

    @api.constrains('definition', 'model_id')
    def _check_definition_fields(self):
        for report in self:
            if report.source_type == 'sql':
                # Until the query is tested, its columns are unknown
                if report.sudo().sql_column_ids:
                    report._check_sql_columns()
                continue
            if report.model_id and report.model not in self.env:
                raise ValidationError(self.env._("The data model of this report is not available."))
            if report.model_id:  # otherwise, see _check_source
                check_definition_fields(self.env[report.model], normalize_definition(self.env, report.definition))

    @api.constrains('definition')
    def _check_subreports(self):
        # The constraints run as superuser
        Report = self.with_env(self.env(su=False, user=self.env.uid))
        for report in self:
            ids = {element['report_id'] for element in subreport_elements(report.definition) if element['report_id']}
            if not ids:
                continue
            if report.id in ids:
                raise ValidationError(self.env._("A report cannot contain itself."))
            subreports = Report.browse(ids)
            if subreports.exists() != subreports or subreports._filtered_access('read') != subreports:
                raise ValidationError(self.env._("One of the subreports does not exist, or you cannot open it."))
            get_type = None
            if report.source_type != 'sql' or report.sql_column_ids:  # otherwise, they are still unknown
                get_type = report._make_formulas(normalize_definition(self.env, report.definition)).get_type
            for element in subreport_elements(report.definition):
                if element['report_id']:
                    subreports.browse(element['report_id'])._check_links(element['links'], get_type)

    def _get_subreports(self):
        """ Return the reports that this one prints. """
        self.ensure_one()
        return self.browse({element['report_id'] for element in subreport_elements(self.definition) if element['report_id']}).exists()

    @api.readonly
    def get_available_subreports(self):
        """ Return the reports that can be placed in this one, with what they can be linked by. """
        self.ensure_one()
        self.check_access('write')
        return [{
            'id': report.id,
            'name': report.name,
            'model': report.model if report.source_type == 'model' else '',
            'uses_document': report.source_type == 'sql' and bool(report.model_id),
            'parameters': [
                {'name': parameter['name'], 'label': parameter['label']}
                for parameter in report.definition.get('parameters', []) if not parameter['range'] and not parameter['multiple']
            ],
        } for report in self.search([('id', '!=', self.id)]) if not subreport_elements(report.definition)]

    def _check_links(self, links, get_type=None):
        """ Check that the report can be printed inside another one, and what it is linked by.

        :param get_type: function that returns the type of a value of the other report, if they are known
        """
        report = self.sudo()
        if subreport_elements(report.definition):
            raise ValidationError(self.env._("“%s” already contains subreports. It cannot be placed in another report.", report.name))
        parameters = {parameter['name']: parameter for parameter in report.definition.get('parameters', [])}
        uses_document = report.source_type == 'sql' and bool(report.model_id)
        for link in links:
            target, target_type = link['target'], None
            if target == RECORD_TARGET:
                is_valid = uses_document
            elif target.startswith('?'):
                parameter = parameters.get(target[1:])
                is_valid = bool(parameter) and not parameter['range'] and not parameter['multiple']
                if is_valid:
                    target_type = 'many2one' if parameter['type'] == 'record' else get_field_type(parameters, target[1:])
            else:
                is_valid = report.source_type == 'model'
                if is_valid:
                    path = resolve_path(self.env[report.model], target)
                    is_valid = all(field.store or field.search for field in path)
                    target_type = path[-1].type
            if not is_valid:
                raise ValidationError(self.env._("“%(report)s” cannot be linked by “%(target)s”.", report=report.name, target=target))
            if get_type and not can_link(target, target_type, get_type(link['value'])):
                raise ValidationError(self.env._(
                    "“%(value)s” cannot be linked with “%(target)s” of “%(report)s”: they are of different types.",
                    value=link['value'], target=target, report=report.name,
                ))
        if uses_document and RECORD_TARGET not in [link['target'] for link in links]:
            raise ValidationError(self.env._("“%s” prints a document: link its document with a field of this report.", report.name))

    def _prepare_create_values(self, vals_list):
        # Once completed with the default values, that may come from the context
        vals_list = [self._normalize_vals(vals) for vals in super()._prepare_create_values(vals_list)]
        for vals in vals_list:
            definition = vals.get('definition')
            if definition and not definition['lang'] and not definition['translations']:
                # Whoever creates it writes its texts. With translations, it comes from somewhere else
                vals['definition'] = {**definition, 'lang': get_lang(self.env).code}
        return vals_list

    @api.model_create_multi
    def create(self, vals_list):
        reports = super().create(vals_list)
        reports.filtered('show_in_print_menu')._update_print_actions()
        return reports

    def write(self, vals):
        if 'source_type' in vals and any(report.source_type != vals['source_type'] for report in self):
            # Also keeps the designers from turning their reports into SQL ones
            raise UserError(self.env._("The source of a report cannot be changed. Create another one."))
        if 'model_id' in vals and 'sql_sample_id' not in vals:
            # The sample is a document of the previous model
            self.sudo().filtered(
                lambda report: report.sql_sample_id and report.model_id.id != vals['model_id'],
            ).sql_sample_id = False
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
            if not report.show_in_print_menu or not report.active or not report.model_id:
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
            'params': {
                'report_id': self.id, 'name': self.name, 'record_ids': list(record_ids),
                'has_parameters': bool(self.sudo().definition.get('parameters')),
            },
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
        if self.env.user.has_group(SQL_GROUP):
            for report, vals in zip(self, vals_list, strict=True):
                if report.source_type == 'sql':
                    vals.setdefault('sql_query', report.sql_query)
                    vals.setdefault('group_ids', [Command.set(report.group_ids.ids)])
                    vals.setdefault('sql_column_ids', [
                        # Odoo would add “(copy)” to the name
                        Command.create(column.copy_data({'name': column.name})[0]) for column in report.sql_column_ids
                    ])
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

    def _read_definition(self, definition=None):
        """ Return the stored definition or, for those who could save it, the given one, in the language of the user. """
        self.ensure_one()
        self.check_access('read' if definition is None else 'write')
        definition = normalize_definition(self.env, self.sudo().definition if definition is None else definition)
        return translate_definition(definition, get_lang(self.env).code)

    @api.readonly
    def get_parameters(self, values=None, definition=None):
        """ Return what has to be asked for before opening the report.

        :param dict values: the ones already chosen. Those that are not valid are ignored
        """
        return ParameterSet(self.env, self._read_definition(definition), values, is_draft=True).describe()

    @api.readonly
    def get_page(self, number=1, definition=None, parameters=None, with_groups=False, record_ids=None):
        """ Return one composed page and the size of the report.

        :param int number: page to compose, moved to the last one if there are fewer
        :param dict definition: unsaved definition to use instead of the stored one,
            only for the users that could save it
        :param dict parameters: values of the parameters, the initial ones by default
        :param bool with_groups: also return the groups, with their page, and the alerts
        :param list record_ids: records to print, all of them by default
        """
        run = self._prepare_preview(definition, parameters, record_ids)
        run.is_interactive = True
        # The rows of a query are not records
        run.has_links = self.source_type == 'model'
        number = min(max(int(number), 1), run.page_count)
        return {
            'number': number,
            'model': run.model_name,
            'page_count': run.page_count,
            'record_count': run.record_count,
            'width': run.page_width,
            'height': run.page_height,
            'items': run.compose_page(number),
            'images': {key: image.data_uri for key, image in run.images.items()},
            **({
                'groups': run.get_outline(MAX_GROUPS_IN_OUTLINE),
                'alerts': [{**alert, 'ids': alert['ids'] if run.has_links else []} for alert in run.get_alerts()],
            } if with_groups else {}),
        }

    def _prepare_preview(self, definition, parameters, record_ids=None):
        self.ensure_one()
        if definition is not None:
            self.check_access('write')
        return self._prepare_run(definition, self._clean_record_ids(record_ids), parameters=parameters)

    def _clean_record_ids(self, record_ids):
        if record_ids is not None and not (
            isinstance(record_ids, list) and all(type(record_id) is int and 0 < record_id < 2**31 for record_id in record_ids)
        ):
            raise UserError(self.env._("The records to print are not valid."))
        return record_ids

    @api.readonly
    def find_text(self, text, definition=None, parameters=None, record_ids=None):
        """ Return where a text is printed, as in :meth:`ReportRun.find_text`. The other arguments are the ones of :meth:`get_page`. """
        text = str(text or '').strip()[:MAX_SEARCH_LENGTH]
        return self._prepare_preview(definition, parameters, record_ids).find_text(text, MAX_MATCHES) if text else []

    @api.readonly
    def get_group_action(self, number, definition=None, parameters=None, record_ids=None):
        """ Return the action that opens the records of a group, the ones that its totals add up.

        :param int number: group of the links of :meth:`get_page`; the first one is the whole report
        """
        self.ensure_one()
        if self.source_type != 'model':
            raise UserError(self.env._("The rows of a query cannot be opened."))
        run = self._prepare_preview(definition, parameters, record_ids)
        name, ids = run.get_group_ids(int(number))
        return {
            'type': 'ir.actions.act_window',
            'name': name or self.name,
            'res_model': run.model_name,
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('id', 'in', ids)],
            'context': {'active_test': False, 'create': False},
        }

    @api.readonly
    def get_subreport_action(self, element_id, index, definition=None, parameters=None, record_ids=None):
        """ Return the action that opens a subreport on demand.

        :param str element_id: object of the report
        :param int index: position of the record that prints it
        """
        run = self._prepare_preview(definition, parameters, record_ids)
        report_id, values, ids = run.get_subreport_options(element_id, int(index))
        report = self.browse(report_id)
        report._check_subreport_access()
        return {
            **report.action_open_viewer(),
            'params': {'parameters': values, 'record_ids': ids},
        }

    def _render(self, file_format, parameters=None, record_ids=None):
        """ Return the content of a file with the report, with the data the current user can read.

        :param str file_format: one of ``EXPORT_FORMATS``
        :param dict parameters: values of the parameters, the initial ones by default
        :param list record_ids: records to print, all of them by default
        """
        self.ensure_one()
        return self._render_run(self._prepare_run(record_ids=record_ids, parameters=parameters), file_format)

    def _render_run(self, run, file_format):
        match file_format:
            case 'pdf':
                return render_pdf([run])
            case 'xlsx':
                return render_xlsx(run)
            case 'docx':
                return render_docx(run)
            case 'html':
                return render_html(run)
        labels = {column.name: column.label for column in self.sudo().sql_column_ids}
        return (render_csv if file_format == 'csv' else render_xlsx_data)(run, labels)

    def _render_pdf(self, record_ids=None, parameters=None):
        """ Return the PDF as bytes, with the data the current user can read.

        :param list record_ids: records to print, among those of the report
        :param dict parameters: values of the parameters, the initial ones by default
        """
        self.ensure_one()
        if self.source_type == 'sql':
            return render_pdf(self._iter_sql_runs(record_ids, parameters))
        return render_pdf([self._prepare_run(record_ids=record_ids, parameters=parameters)])

    def _render_document(self, record_id, reader=None, file_format='pdf'):
        """ Return the PDF, or the web page, of one document, for whoever can read it.

        The access to the report is not checked: the caller has decided to print with it,
        as when it is what Odoo prints for that model.

        :param reader: user whose access is applied to the data, the current one by default. Whoever wrote the
            report could otherwise print what only the one who opens it can read
        """
        self.ensure_one()
        self._check_documents([record_id])
        report = self.with_user(reader) if reader else self
        if reader and not report.env[self.sudo().model].browse(record_id).has_access('read'):
            raise UserError(self.env._(
                "“%(report)s” is printed with the permissions of %(user)s, who cannot read this document. "
                "An administrator can choose another user in the report.",
                report=self.sudo().name, user=reader.sudo().name,
            ))
        run = report._prepare_run(record_ids=[record_id], check_report=False, user_name=self.env.user.name)
        if not run.record_count:
            # Otherwise the customer would get a blank page
            raise UserError(self.env._(
                "“%(report)s” has nothing to print for %(document)s. Review the filter or the query of the report.",
                report=run.name, document=self.env[self.sudo().model].browse(record_id).display_name,
            ))
        return render_html(run) if file_format == 'html' else render_pdf([run])

    def _iter_sql_runs(self, record_ids, parameters=None):
        """ Yield one run per document, each one with its own page numbers. """
        self.check_access('read')
        if not self.model_id or record_ids is None:
            yield self._prepare_run(parameters=parameters)
            return
        if not record_ids:
            raise UserError(self.env._("Select the documents to print."))
        # All of them before printing the first one
        self._check_documents(record_ids)
        for record_id in record_ids:
            yield self._prepare_run(record_ids=[record_id], parameters=parameters)

    def _check_documents(self, record_ids):
        """ The query ignores the access rights, so they are checked on the documents. """
        documents = self.env[self.sudo().model].browse(record_ids)
        if documents.exists() != documents:
            raise UserError(self.env._("Some of the documents to print no longer exist."))
        documents.check_access('read')

    def _prepare_run(self, definition=None, record_ids=None, check_report=True, parameters=None, user_name=None):
        if check_report:
            self.check_access('read')
        definition = normalize_definition(self.env, self.sudo().definition if definition is None else definition)
        open_subreport = self._open_subreport if check_report else partial(
            self._open_subreport, document=self.env[self.sudo().model].browse(record_ids),
        )
        return self._make_run(definition, record_ids, check_report, parameters, open_subreport=open_subreport, user_name=user_name)

    def _make_run(self, definition, record_ids, check_report, parameters, **options):
        # Only for the report itself: its data are read as the user
        report_sudo = self.sudo()
        max_records = self.env['ir.config_parameter'].sudo().get_int(
            'emerald_reports.max_records', DEFAULT_MAX_RECORDS,
        )
        definition = translate_definition(definition, get_lang(self.env).code)
        parameters = ParameterSet(self.env, definition, parameters)
        source = self._make_sql_source(max_records, record_ids, parameters) if report_sudo.source_type == 'sql' else None
        return ReportRun(
            self.env, report_sudo.name, report_sudo.model, definition, max_records,
            None if source else record_ids, source, image_owner=None if check_report else report_sudo,
            parameters=parameters, **options,
        )

    def _check_subreport_access(self):
        if not self.exists():
            raise UserError(self.env._("A subreport of this report no longer exists."))
        if not self.has_access('read'):
            raise UserError(self.env._("You cannot open one of the subreports of this report. Ask for access to it."))

    def _get_document_target(self, model_name, targets):
        """ Return what links this subreport with the document of a template, so it only prints what belongs to it.

        :raise ValidationError: if none of the ``targets`` does
        """
        report = self.sudo()
        for target in targets:
            if report.source_type == 'sql':
                if target == RECORD_TARGET and report.model == model_name:
                    return target
                continue
            field = self.env[report.model]._fields.get(target)
            if field and field.store and (
                (target == 'id' and report.model == model_name) or (field.type == 'many2one' and field.comodel_name == model_name)
            ):
                return target
        raise ValidationError(self.env._(
            "The subreport “%s” is not linked with the document of the template. It could show data of other documents.", report.name,
        ))

    def _check_document_subreports(self):
        """ Check that the subreports of a template only print what belongs to its document. """
        self.ensure_one()
        for element in subreport_elements(self.definition):
            if element['report_id'] and not element['on_demand']:
                self.browse(element['report_id'])._get_document_target(self.model, [link['target'] for link in element['links']])

    def _open_subreport(self, report_id, parent, domain, link_paths, parameters, record_id, document=None):
        """ Return the :class:`ReportRun` of a report that is printed inside this one. See :class:`Subreport`.

        :param document: record that is being printed with a template, for whoever can read it. They do not need
            access to the subreport, and they could be printing it as superuser: it never leaves the document
        """
        report = self.browse(report_id)
        if document is None:
            report._check_subreport_access()
        elif not report.exists():
            raise UserError(self.env._("A subreport of this report no longer exists."))
        report_sudo = report.sudo()
        definition = normalize_definition(self.env, report_sudo.definition)
        # It could have changed since it was placed
        if subreport_elements(definition):
            raise UserError(self.env._("“%s” already contains subreports. It cannot be placed in another report.", report_sudo.name))
        if document is not None:
            target = report._get_document_target(document._name, [RECORD_TARGET] if record_id else link_paths)
            if target != RECORD_TARGET:
                domain &= Domain(target, '=', document.id)
            elif record_id != document.id:
                raise UserError(self.env._("The subreport “%s” is not of the document that is being printed.", report_sudo.name))
        record_ids = None
        if report_sudo.source_type == 'sql' and report_sudo.model_id:
            # Never the sample, although it was not of documents when it was placed
            record_ids = [record_id] if record_id else []
        return report._make_run(
            definition, record_ids, document is None, parameters,
            parent=parent, domain=domain if link_paths else None, link_paths=link_paths,
        )

    # -------------------------------------------------------------------------
    # Formulas
    # -------------------------------------------------------------------------

    def _make_formulas(self, definition):
        self.ensure_one()
        self.check_access('write')
        if self.source_type == 'sql':
            types = {column.name: column.type for column in self.sql_column_ids}

            def get_type(path):
                if path not in types:
                    raise ValidationError(self.env._("The query does not return the column “%s”.", path))
                return types[path]
        else:
            def get_type(path):
                return resolve_path(self.env[self.model], path)[-1].type
        return FormulaSet(self.env, definition, get_type, is_lazy=True)

    @api.readonly
    def check_formula(self, definition, text, name='', condition=False):
        """ Check a formula that is being written in the designer.

        :param dict definition: the one of the designer, maybe without saving
        :param str name: name of the formula, even if it is a new one
        :param str condition: property that depends on the formula, instead of a name
        :return: ``{'type'}``, or ``{'error', 'position'}``
        """
        definition = normalize_definition(self.env, definition)
        if not isinstance(text, str) or not isinstance(name, str) or (
            condition and condition not in {*ELEMENT_CONDITIONS, *SECTION_CONDITIONS, 'running', 'alert'}
        ):
            raise ValidationError(self.env._("The formula is not valid."))
        return self._make_formulas(definition).check(text, name, condition, definition)

    @api.readonly
    def get_formula_types(self):
        """ Return the type of each formula as a field, or ``False`` if it has mistakes. """
        definition = normalize_definition(self.env, self.definition)
        formulas = self._make_formulas(definition)
        types = {}
        for formula in definition['formulas']:
            try:
                types[formula['name']] = formulas.get_type('@' + formula['name'])
            except ValidationError:
                types[formula['name']] = False
        return types

    # -------------------------------------------------------------------------
    # SQL reports
    # -------------------------------------------------------------------------

    def _make_sql_source(self, max_records, record_ids=None, parameters=None):
        # Who can open the report can run its query, but not read it
        report_sudo = self.sudo()
        record_id = None
        if report_sudo.model_id:
            if record_ids is not None and not record_ids:
                raise UserError(self.env._("There is no document to print."))
            record_id = record_ids[0] if record_ids else report_sudo.sql_sample_id
            if not record_id:
                raise UserError(self.env._("Open a document and print this report from its Print menu, or choose a sample document."))
            self._check_documents([record_id])
        columns = {
            column.name: Column(column.name, column.type, column.currency_column or '')
            for column in report_sudo.sql_column_ids
        }
        return SqlSource(self.env, report_sudo.sql_query, columns, max_records, record_id, parameters.get_sql_values() if parameters else ())

    def _check_sql_designer(self):
        self.ensure_one()
        self.check_access('write')
        if self.source_type != 'sql' or not self.env.user.has_group(SQL_GROUP):
            raise AccessError(self.env._("Only the SQL designers can do this."))

    def action_test_query(self):
        """ Run the query and update the columns, keeping what was chosen for those that stay. """
        self._check_sql_designer()
        if self.model_id and not self.sql_sample_id:
            self.sql_sample_id = self.env[self.model].search([], limit=1).id
        if self.model_id:
            if not self.sql_sample_id:
                raise UserError(self.env._("There is no document to test the query with."))
            self._check_documents([self.sql_sample_id])
        parameters = ParameterSet(self.env, normalize_definition(self.env, self.definition), is_draft=True)
        found, count = detect_columns(self.env, self.sql_query, self.sql_sample_id if self.model_id else None, parameters.get_sql_values())
        types = dict(found)
        # First, as the others are updated one by one
        self.sql_column_ids.filtered(
            lambda column: column.currency_column and types.get(column.currency_column) != 'integer',
        ).currency_column = False
        columns = {column.name: column for column in self.sql_column_ids}
        names = [name for name, _type in found]
        commands = [Command.unlink(column.id) for name, column in columns.items() if name not in names]
        for sequence, (name, found_type) in enumerate(found):
            if column := columns.get(name):
                kept = merge_column(name, found_type, Column(name, column.type))
                commands.append(Command.update(column.id, {'sequence': sequence, 'type': kept.type}))
            else:
                commands.append(Command.create({
                    'sequence': sequence, 'name': name, 'type': found_type,
                    'label': name.replace('_', ' ').strip().capitalize() or name,
                }))
        self.sql_column_ids = commands
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': self.env._(
                    "The query works: %(columns)s columns and %(rows)s rows.",
                    columns=len(found), rows=self.env._("100 or more") if count >= 100 else count,
                ),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def get_sql_fields(self):
        """ Return the columns of the query for the designer, as definitions of fields. """
        self._check_sql_designer()
        return [
            {'name': column.name, 'string': column.label, 'type': column.type}
            for column in self.sql_column_ids
        ]
