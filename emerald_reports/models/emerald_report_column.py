# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain


class EmeraldReportColumn(models.Model):
    _name = 'emerald.report.column'
    _description = "Column of an SQL Report"
    _order = 'sequence, id'

    report_id = fields.Many2one('emerald.report', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Column", required=True, readonly=True)
    label = fields.Char(required=True, translate=True)
    type = fields.Selection([
        ('char', "Text"),
        ('integer', "Integer"),
        ('float', "Decimal"),
        ('monetary', "Amount"),
        ('date', "Date"),
        ('datetime', "Date and time"),
        ('boolean', "Yes or no"),
    ], required=True, default='char')
    currency_column = fields.Char(
        help="Column with the id of the currency of an amount. Leave it empty to use the currency of the company.",
    )

    _name_uniq = models.Constraint('UNIQUE(report_id, name)', "The query returns two columns with the same name.")

    @api.constrains('currency_column', 'type', 'report_id')
    def _check_currency_column(self):
        for column in self.report_id.sql_column_ids.filtered('currency_column'):
            if column.currency_column not in column.report_id.sql_column_ids.mapped('name'):
                raise ValidationError(self.env._("The query does not return the column “%s”.", column.currency_column))
            if any(
                other.type != 'integer' for other in column.report_id.sql_column_ids if other.name == column.currency_column
            ):
                raise ValidationError(self.env._("The column “%s” must be the id of a currency.", column.currency_column))

    @api.model
    def _access_domain(self, operation):
        """ The columns tell the type and the currency of what a document prints. """
        domain = super()._access_domain(operation)
        if operation != 'read' and (locked_ids := self.env['emerald.report']._get_locked_ids()):
            domain &= Domain('report_id', 'not in', locked_ids)
        return domain

    def write(self, vals):
        result = super().write(vals)
        if 'report_id' in vals:
            # Neither can they be moved to a document
            self.check_access('write')
        return result
