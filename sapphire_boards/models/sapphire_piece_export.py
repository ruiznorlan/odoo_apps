# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import io

import xlsxwriter

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_datetime

from .sapphire_piece import OWN_TYPES, PAIR_TYPES
from .sapphire_piece_filter import NO_DATE, STEPS

NUMBER_FORMATS = {'integer': '#,##0', 'float': '#,##0.00', 'monetary': '#,##0.00'}


class SapphirePiece(models.Model):
    _inherit = 'sapphire.piece'

    @api.readonly
    def get_excel(self, query=None):
        """ Return the data of a piece as an Excel file, in base64.

        They are read again, with the access rights of who asks for them: nothing that the browser sends is written in it.
        """
        self.ensure_one()
        if not self.env.user.has_group('base.group_allow_export'):
            raise AccessError(self.env._("You are not allowed to export data. Ask your administrator."))
        if self.piece_type in OWN_TYPES:
            raise UserError(self.env._("This piece has no data to export."))
        data = self.get_data(query)
        if data['status'] == 'no_access':
            raise AccessError(self.env._("You do not have access to these data."))
        if data['status'] != 'ok':
            raise UserError(data.get('message') or self.env._("The data could not be loaded."))
        content = io.BytesIO()
        # A text that starts with “=” is a text, and not a formula
        with xlsxwriter.Workbook(content, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False}) as workbook:
            self._write_data_sheet(workbook, data)
            self._write_notes_sheet(workbook, data, query or {})
        return base64.b64encode(content.getvalue()).decode()

    def _write_data_sheet(self, workbook, data):
        sheet = workbook.add_worksheet(self.env._("Data")[:31])
        bold = workbook.add_format({'bold': True})
        formats = {name: workbook.add_format({'num_format': pattern}) for name, pattern in NUMBER_FORMATS.items()}
        labels, measures = self._get_excel_columns(data)
        for index, title in enumerate([title for title, _key in labels] + [title for title, _key, _type in measures]):
            sheet.write_string(0, index, title, bold)
        rows = data.get('rows', [data])
        if 'rows' in data and data.get('previous'):
            rows = [{**row, 'previous': value} for row, value in zip(rows, data['previous'], strict=True)]
        for number, row in enumerate(rows, 1):
            for index, (_title, key) in enumerate(labels):
                sheet.write_string(number, index, str(row[key]))
            for index, (_title, key, value_type) in enumerate(measures, len(labels)):
                if row[key] is not None:
                    sheet.write_number(number, index, row[key], formats.get(value_type))
        sheet.set_column(0, max(len(labels) + len(measures) - 1, 0), 24)
        sheet.freeze_panes(1, 0)

    def _get_excel_columns(self, data):
        """ Return the columns with the texts, as title and key, and those with the numbers, also with their type. """
        currency = self.env['res.currency'].browse(data.get('currency_id')).name

        def get_title(title, value_type):
            return f'{title} ({currency})' if currency and value_type == 'monetary' else title

        title, title2 = self._get_measure_titles()
        measures = [(get_title(title, data['type']), 'value' if 'rows' in data else 'total', data['type'])]
        if 'rows' not in data:
            if data.get('goal') is not None:
                measures.append((get_title(self.env._("Goal"), data['type']), 'goal', data['type']))
            if data.get('comparable', data['total']) != data['total']:
                # The previous figure is only of the days that have passed
                measures.append((f"{get_title(title, data['type'])}: {self.env._('until today')}", 'comparable', data['type']))
        if 'previous' in data:
            measures.append((f"{get_title(title, data['type'])}: {data['previous_label']}", 'previous', data['type']))
        if 'rows' not in data:
            return [], measures
        labels = [(data['group_label'], 'label')]
        if self.piece_type in PAIR_TYPES:
            labels.append((data['group_label2'], 'label2'))
        if self.piece_type == 'scatter':
            measures.append((get_title(title2, data['type2']), 'value2', data['type2']))
        return labels, measures

    def _get_measure_titles(self):
        """ Return the names of the two measures of a piece. The second one is only used if it has it. """
        catalog_id = next((
            entry['id'] for entry in self._get_catalog() if (entry['model'], entry.get('domain', '[]')) == (self.model, self.domain)
        ), None)
        description = self.sudo().describe_model(self.model, catalog_id) or {'measures': []}
        names = {measure['id']: measure['label'] for measure in description['measures']}
        return [names.get(measure, self.name) for measure in (self.measure, self.measure2)]

    def _write_notes_sheet(self, workbook, data, query):
        """ What the figures are of: without it, a file that someone receives means little. """
        follows_period = self.date_field != NO_DATE and not data.get('ignores_period')
        start, stop, _step = self._resolve_period(query.get('period') if follows_period else None)
        lines = [
            (self.env._("Board"), self.board_id.name),
            (self.env._("Piece"), self.name),
            (self.env._("Period"), self._format_days(start, stop)),
            (self.env._("Exported by"), self.env.user.name),
            (self.env._("Exported on"), format_datetime(self.env, fields.Datetime.now())),
        ]
        used = len(query.get('filters') or []) - len(data.get('ignored') or [])
        if used:
            lines.append((self.env._("Filters of the board"), self.env._("%s in use", used)))
        if data.get('ignored') or data.get('ignores_period'):
            lines.append((self.env._("Careful"), self.env._("Some filters or the period do not apply to these data.")))
        if data.get('truncated'):
            lines.append((self.env._("Careful"), self.env._("Not every group is here: the piece shows only %s.", len(data['rows']))))
        sheet = workbook.add_worksheet(self.env._("About")[:31])
        sheet.set_column(0, 1, 32)
        for number, (title, value) in enumerate(lines):
            sheet.write_string(number, 0, title)
            sheet.write_string(number, 1, value or '')

    def _format_days(self, start, stop):
        if start and stop:
            return self._format_range(start, stop)
        if start:
            return self.env._("Since %s", self._format_range(start, start + STEPS['day']))
        if stop:
            return self.env._("Until %s", self._format_range(stop - STEPS['day'], stop))
        return self.env._("All dates")
