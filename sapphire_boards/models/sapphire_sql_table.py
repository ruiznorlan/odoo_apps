# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL
from odoo.tools.sql import TableKind, table_kind

from odoo.addons.sapphire_boards.engine import sql_query

# Models with credentials or with contents that their own access rules protect
FORBIDDEN_MODELS = {
    'auth.oauth.provider', 'auth.passkey.key', 'auth_totp.device', 'bus.bus', 'certificate.key', 'fetchmail.server',
    'ir.attachment', 'ir.config_parameter', 'ir.logging', 'ir.mail_server', 'l10n_eg_edi.thumb.drive', 'mail.mail',
    'mail.message', 'mail.message.translation', 'mail.push', 'mail.push.device', 'mail.scheduled.message',
    'payment.provider', 'payment.token', 'res.device', 'res.device.log', 'res.session', 'res.users.apikeys',
    'res.users.deletion', 'res.users.identitycheck', 'res.users.log', 'res.users.settings',
}
ALLOWED_COLUMNS = {
    'res.users': {'id', 'partner_id', 'company_id', 'active'},
}
SECRET_NAME_RE = re.compile(
    r'passw|secret|token|api_?key|private_key|consumer_key|credential|signature|certificate|webhook|session_id'
    r'|(^|_)pin$|^uuid$',
)


class SapphireSqlTable(models.Model):
    _name = 'sapphire.sql.table'
    _description = "SQL Table Allowed in the Sources"
    _order = 'model, id'
    _rec_name = 'model_id'

    model_id = fields.Many2one(
        'ir.model', string="Model", required=True, ondelete='cascade',
        domain=[('transient', '=', False), ('abstract', '=', False)],
    )
    model = fields.Char(related='model_id.model', string="Model Name", store=True)
    table_name = fields.Char(string="Table", compute='_compute_columns')
    hidden_columns = fields.Char(
        compute='_compute_columns',
        help="Queries cannot read these columns: Odoo only shows them to certain groups, or they can contain secrets.",
    )

    _model_uniq = models.UniqueIndex('(model_id)', "This table is already allowed.")

    @api.depends('model_id')
    def _compute_columns(self):
        for table in self:
            model = self.env.get(table.model_id.model)
            if model is None or not table.model_id:
                table.table_name = table.hidden_columns = False
                continue
            table.table_name = model._table
            allowed = table._get_column_names(model)
            table.hidden_columns = ', '.join(sorted(
                name for name, field in model._fields.items() if field.store and field.column_type and name not in allowed
            )) or False

    @api.constrains('model_id')
    def _check_model(self):
        for table in self:
            model = self.env.get(table.model_id.model)
            if model is None or model._abstract or model._transient or table.model_id.model in FORBIDDEN_MODELS:
                raise ValidationError(self.env._("The table of “%s” cannot be used in the sources.", table.model_id.name))
            kind = table_kind(self.env.cr, model._table)
            if kind is None:
                raise ValidationError(self.env._("“%s” has no table in the database.", table.model_id.name))
            if kind != TableKind.Regular:
                # A view reads with the privileges of its owner, even the tables that are never allowed
                raise ValidationError(self.env._(
                    "“%s” is a view with data of other tables. Allow those tables and use them in the query.", table.model_id.name,
                ))

    def _register_hook(self):
        super()._register_hook()
        if self.pool.updated_modules:
            # They can have new columns, or columns that now are only for certain groups
            self._apply_privileges()

    @api.model_create_multi
    def create(self, vals_list):
        tables = super().create(vals_list)
        self._apply_privileges()
        return tables

    def write(self, vals):
        result = super().write(vals)
        self._apply_privileges()
        return result

    def unlink(self):
        result = super().unlink()
        self._apply_privileges()
        return result

    def action_apply_privileges(self):
        """ Allow also the columns added by the modules that were updated or installed. """
        self.check_access('write')
        if not self._apply_privileges() and sql_query.get_credentials():
            raise UserError(self.env._("The PostgreSQL user of the configuration file does not exist, or it is the one of Odoo."))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'type': 'success', 'message': self.env._("The permissions of the tables are up to date.")},
        }

    @staticmethod
    def _get_column_names(model):
        allowed = ALLOWED_COLUMNS.get(model._name)
        return {
            name for name, field in model._fields.items()
            if field.store and field.column_type and not field.groups and not SECRET_NAME_RE.search(name)
            and (allowed is None or name in allowed)
        }

    @api.model
    def _apply_privileges(self):
        """ Let the user of the SQL sources read the allowed tables, and nothing else.

        :return: whether that user exists
        """
        credentials = sql_query.get_credentials()
        cr = self.env.cr
        role = credentials and credentials[0]
        cr.execute("SELECT oid FROM pg_roles WHERE rolname = %s AND rolname != current_user", [role])
        if not cr.rowcount:
            return False
        [role_oid] = cr.fetchone()
        role = SQL.identifier(role)
        self._revoke_privileges(role, role_oid)
        for table, columns in self._get_allowed_columns().items():
            cr.execute(SQL(
                "GRANT SELECT (%s) ON %s TO %s", SQL(', ').join(map(SQL.identifier, columns)), SQL.identifier(table), role,
            ))
        return True

    @api.model
    def _get_allowed_columns(self):
        """ Return the columns that the queries can read, by table, with the tables that link two allowed models. """
        models_by_name = {
            table.model: self.env[table.model]
            for table in self.sudo().search([])
            if table.model in self.env and table.model not in FORBIDDEN_MODELS
        }
        model_tables = {model._table for model in self.env.values()}
        # None for all the columns
        names = {
            field.relation: None
            for model in models_by_name.values()
            for field in model._fields.values()
            if field.type == 'many2many' and field.store and field.relation and not field.groups
            and field.comodel_name in models_by_name and field.relation not in model_tables
        }
        names.update((model._table, self._get_column_names(model)) for model in models_by_name.values())
        # Without the views: they read the tables that are never allowed
        self.env.cr.execute("""
            SELECT c.relname, a.attname
              FROM pg_class c
              JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
             WHERE c.relname = ANY(%s) AND c.relkind = 'r' AND c.relnamespace = current_schema()::regnamespace
             ORDER BY c.relname, a.attnum
        """, [list(names)])
        columns = {}
        for table, column in self.env.cr.fetchall():
            if names[table] is None or column in names[table]:
                columns.setdefault(table, []).append(column)
        return columns

    def _revoke_privileges(self, role, role_oid):
        cr = self.env.cr
        cr.execute("""
            SELECT c.relname
              FROM pg_class c
             WHERE c.relnamespace = current_schema()::regnamespace
               AND (EXISTS (SELECT 1 FROM aclexplode(c.relacl) a WHERE a.grantee = %(role)s)
                    OR EXISTS (
                        SELECT 1 FROM pg_attribute t, aclexplode(t.attacl) a
                         WHERE t.attrelid = c.oid AND a.grantee = %(role)s
                    ))
        """, {'role': role_oid})
        for [name] in cr.fetchall():
            cr.execute(SQL("REVOKE ALL ON %s FROM %s", SQL.identifier(name), role))
