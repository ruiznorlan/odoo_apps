# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io
import json
from contextlib import closing
from unittest import SkipTest
from unittest.mock import patch

import psycopg2
from psycopg2 import sql

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http.dispatcher import serialize_exception
from odoo.sql_db import connection_info_for
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools.pdf import PdfFileReader

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import (
    get_credentials,
    get_parameters,
    normalize_definition,
)
from odoo.addons.emerald_reports.engine.sql_query import run_query
from odoo.addons.emerald_reports.models.emerald_report_sql_table import SECRET_NAME_RE

SQL_QUERY = 'odoo.addons.emerald_reports.engine.sql_query'
COUNTRIES = "SELECT id, code, name, phone_code, currency_id FROM res_country WHERE code IN ('CR', 'PA', 'NI') ORDER BY code"


class SqlCommon(EmeraldReportsCommon):
    """ The queries run in another connection: they only see what was already in the database. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sql_designer = new_test_user(
            cls.env, 'emerald_sql', groups='emerald_reports.emerald_reports_group_sql_designer',
        )
        if not get_credentials():
            raise SkipTest  # the PostgreSQL user of the SQL reports is not configured
        cls.execute_apart("GRANT SELECT (id, code, name, phone_code, currency_id, write_date) ON res_country TO {}")
        cls.addClassCleanup(cls.execute_apart, "REVOKE ALL ON res_country FROM {}")
        cls.costa_rica = cls.env.ref('base.cr')
        cls.panama = cls.env.ref('base.pa')

    @classmethod
    def execute_apart(cls, query):
        """ Execute and commit in a connection of the owner of the tables. """
        _name, info = connection_info_for(cls.env.cr.dbname)
        with closing(psycopg2.connect(**info)) as connection, connection, connection.cursor() as cursor:
            cursor.execute(sql.SQL(query).format(sql.Identifier(get_credentials()[0])))

    @classmethod
    def create_sql_report(cls, query=COUNTRIES, sections=None, **values):
        report = cls.env['emerald.report'].with_user(cls.sql_designer).create({
            'name': "SQL Report", 'source_type': 'sql', 'sql_query': query, **values,
        })
        report.action_test_query()
        report.definition = cls.definition(**(sections or {
            'detail': (12, [cls.element('n', 'field', field='code')]),
        }))
        return report

    @classmethod
    def create_document_report(cls, **values):
        return cls.create_sql_report(
            "SELECT code, n FROM res_country, generate_series(1, 3) n WHERE id = :record_id",
            {
                'detail': (12, [cls.element('n', 'field', field='code')]),
                'page_footer': (12, [cls.element('p', 'special', special='page_n_of_m')]),
            },
            model_id=cls.env['ir.model']._get_id('res.country'), sql_sample_id=cls.costa_rica.id, **values,
        )


@tagged('post_install', '-at_install')
class TestSqlQuery(SqlCommon):

    def run_query(self, query, limit=10, record_id=None):
        return run_query(self.env(user=self.sql_designer), query, limit, record_id)

    def test_types_and_values(self):
        columns, [row] = self.run_query("""
            SELECT 1 AS i, 1.5 AS f, true AS b, 'x'::varchar AS c, DATE '2026-02-01' AS d,
                   TIMESTAMPTZ '2026-02-01 10:00:00-06' AS t, NULL AS n, ARRAY[1, 2] AS a,
                   '{"en_US": "Yes", "es_CR": "Sí"}'::jsonb AS j
        """)
        self.assertEqual([column_type for _name, column_type in columns], [
            'integer', 'float', 'boolean', 'char', 'date', 'datetime', 'char', 'char', 'char',
        ])
        self.assertEqual(row[:4], (1, 1.5, True, 'x'))
        self.assertEqual(str(row[5]), '2026-02-01 16:00:00')
        self.assertEqual(row[6:], (None, '1, 2', 'Yes'))

    def test_parameters(self):
        _columns, rows = self.run_query("""
            SELECT :user_id AS u, :company_ids AS c, :lang AS l, :tz AS t, :record_id AS r,
                   '1'::int AS cast_value, ':user_id' AS literal, (ARRAY[1, 2, 3])[1:2] AS slice
        """, record_id=7)
        self.assertEqual(rows[0][0], self.sql_designer.id)
        self.assertEqual(rows[0][1], str(self.sql_designer.company_id.id))
        self.assertEqual(rows[0][4:6], (7, 1))
        self.assertEqual(rows[0][6:], (':user_id', '1, 2'))
        # A value is never part of the text of the query
        self.sql_designer.tz = 'America/Costa_Rica'
        with patch(f'{SQL_QUERY}.get_lang') as get_lang:
            get_lang.return_value.code = "x'; DROP TABLE res_country; --"
            self.assertEqual(self.run_query("SELECT :lang AS l")[1], [("x'; DROP TABLE res_country; --",)])

    def test_parameters_of_a_query(self):
        self.assertEqual(get_parameters("SELECT :lang, a::tz -- :record_id\n /* :user_id */ WHERE x = ANY(:company_ids)"), {
            'lang', 'company_ids',
        })
        for text in (
            "'ref :record_id'", "'it''s :record_id'", r"E'it\'s :record_id'", '"a :record_id"', "$$ :record_id $$",
            "$a$ $$ :record_id $a$", "/* /* */ :record_id */ 1", "/* :record_id", "a::record_id",
        ):
            with self.subTest(text=text):
                self.assertFalse(get_parameters(f"SELECT {text}"))
        for text in ("'--', :record_id", "'/*', :record_id", "/* ' */ :record_id", "E'\\\\', :record_id", "$1$ :record_id"):
            with self.subTest(text=text):
                self.assertEqual(get_parameters(f"SELECT {text}"), {'record_id'})

    def test_strange_values(self):
        _columns, [row] = self.run_query("SELECT 'NaN'::float8 AS a, '-inf'::float8 AS b, 'NaN'::numeric AS c")
        self.assertEqual(row, (None, None, None))
        with self.assertRaisesRegex(UserError, "a date that cannot be printed"):
            self.run_query("SELECT DATE '0044-03-15 BC' AS a")

    def test_abuse(self):
        for query in (
            "DELETE FROM res_country",
            "UPDATE res_country SET code = 'XX' RETURNING id",
            "WITH x AS (DELETE FROM res_country RETURNING id) SELECT * FROM x",
            "CREATE TABLE emerald_abuse (id int)",
            "SELECT 1 AS a; SELECT 2 AS b",
            "SELECT 1 AS a; COMMIT; DELETE FROM res_country",
            "SELECT 1 AS a) x; DROP TABLE res_country; --",
            "COMMIT",
            "COPY res_country TO PROGRAM 'id'",
            "DO $$ BEGIN END $$",
            "SELECT set_config('role', '%s', true) AS a" % self.env.cr._cnx.info.user,
            "SELECT set_config('session_authorization', '%s', true) AS a" % self.env.cr._cnx.info.user,
            "SELECT set_config('transaction_read_only', 'off', true) AS a",
            "SELECT pg_read_file('/etc/passwd') AS a",
            "SELECT lo_import('/etc/passwd') AS a",
            "SELECT lo_creat(-1) AS a",
            "SELECT rolpassword FROM pg_authid",
            "SELECT password FROM res_users",
            "SELECT id FROM res_users",
            "SELECT value FROM ir_config_parameter",
            "SELECT address_format FROM res_country",
            "SELECT * FROM res_country",
            "SELECT nextval('res_country_id_seq') AS a",
            "SELECT query_to_xml('SELECT password FROM res_users', true, true, '') AS a",
        ):
            with self.subTest(query=query), self.assertRaises(UserError):
                self.run_query(query)
        self.assertTrue(self.costa_rica.exists())

    def test_limits(self):
        self.env['ir.config_parameter'].set_int('emerald_reports.sql_timeout', 1)
        for query in (
            "SELECT pg_sleep(20)::text AS a",
            "SELECT set_config('statement_timeout', '0', true) AS a, pg_sleep(20)::text AS b",
            "WITH RECURSIVE r AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM r) SELECT max(n) AS n FROM r",
        ):
            with self.subTest(query=query), self.assertRaisesRegex(UserError, "more than 1 seconds"):
                self.run_query(query)
        self.assertEqual(len(self.run_query("SELECT n FROM generate_series(1, 1000000) n", limit=5)[1]), 5)
        self.env['ir.config_parameter'].set_int('emerald_reports.max_records', 2)
        report = self.create_sql_report()
        with self.assertRaisesRegex(UserError, "more than 2 records"):
            report.get_page()

    def test_unsafe_users(self):
        with patch(f'{SQL_QUERY}.get_credentials', return_value=None), self.assertRaisesRegex(UserError, "not configured"):
            self.run_query("SELECT 1 AS a")
        info = self.env.cr._cnx.info
        with (
            patch(f'{SQL_QUERY}.get_credentials', return_value=(info.user, info.password or 'x')),
            self.assertRaisesRegex(UserError, "too many privileges|cannot connect"),
        ):
            self.run_query("SELECT 1 AS a")

    def test_details_only_for_designers(self):
        with self.assertRaises(UserError) as error:
            run_query(self.env(user=self.report_user), "SELECT secret_name FROM res_country", 1)
        # Odoo also sends the traceback to the browser
        self.assertNotIn('secret_name', str(serialize_exception(error.exception)))
        with (
            patch(f'{SQL_QUERY}.psycopg2.connect', side_effect=psycopg2.OperationalError("secret_host")),
            self.assertLogs(SQL_QUERY, 'WARNING'), self.assertRaises(UserError) as error,
        ):
            run_query(self.env(user=self.report_user), "SELECT 1 AS a", 1)
        self.assertNotIn('secret_host', str(serialize_exception(error.exception)))


@tagged('post_install', '-at_install')
class TestSqlTables(SqlCommon):

    def can_read(self, table, column):
        self.env.cr.execute("SELECT has_column_privilege(%s, %s, %s, 'SELECT')", [get_credentials()[0], table, column])
        return self.env.cr.fetchone()[0]

    def test_privileges(self):
        tables = self.env['emerald.report.sql.table'].with_user(self.sql_designer)
        self.env.cr.execute(f'GRANT SELECT ON res_lang TO "{get_credentials()[0]}"')
        partner_table = tables.create({'model_id': self.env['ir.model']._get_id('res.partner')})
        self.assertTrue(self.can_read('res_partner', 'name'))
        self.assertFalse(self.can_read('res_partner_category', 'name'))
        self.assertFalse(self.can_read('res_partner_res_partner_category_rel', 'partner_id'))
        self.assertFalse(self.can_read('res_lang', 'code'), "Only what is in the list")
        tables.create([{'model_id': self.env['ir.model']._get_id(name)} for name in ('res.partner.category', 'res.users')])
        self.assertTrue(self.can_read('res_partner_res_partner_category_rel', 'partner_id'))
        self.assertTrue(self.can_read('res_users', 'partner_id'))
        self.assertFalse(self.can_read('res_users', 'login'))
        self.assertFalse(self.can_read('res_users', 'password'))
        partner_table.unlink()
        self.assertFalse(self.can_read('res_partner', 'name'))
        self.assertTrue(self.can_read('res_users', 'partner_id'))

    def test_hidden_columns(self):
        field = self.env['res.partner']._fields['ref']
        self.patch(field, 'groups', 'base.group_system')
        table = self.env['emerald.report.sql.table'].create({'model_id': self.env['ir.model']._get_id('res.partner')})
        self.assertIn('ref', table.hidden_columns.split(', '))
        self.assertFalse(self.can_read('res_partner', 'ref'))

    def test_forbidden_models(self):
        for model in ('ir.config_parameter', 'ir.attachment', 'res.users.apikeys', 'ir.mail_server'):
            with self.subTest(model=model), self.assertRaises(ValidationError):
                self.env['emerald.report.sql.table'].create({'model_id': self.env['ir.model']._get_id(model)})

    def test_views(self):
        self.env.cr.execute("ALTER TABLE res_partner_industry RENAME TO emerald_industry")
        values = {'model_id': self.env['ir.model']._get_id('res.partner.industry')}
        with self.assertRaisesRegex(ValidationError, "has no table"):
            self.env['emerald.report.sql.table'].create(values)
        self.env.cr.execute("CREATE VIEW res_partner_industry AS SELECT * FROM emerald_industry")
        with self.assertRaisesRegex(ValidationError, "is a view"):
            self.env['emerald.report.sql.table'].create(values)

    def test_secret_names(self):
        for name in ('webhook_url', 'pin', 'device_pin', 'uuid', 'access_token', 'session_identifier'):
            self.assertTrue(SECRET_NAME_RE.search(name), name)
        for name in ('name', 'shipping_id', 'opinion', 'l10n_mx_edi_cfdi_uuid'):
            self.assertFalse(SECRET_NAME_RE.search(name), name)

    def test_updated_modules(self):
        """ After an update, the permissions follow the fields. """
        tables = self.env['emerald.report.sql.table']
        tables.create({'model_id': self.env['ir.model']._get_id('res.partner')})
        self.assertTrue(self.can_read('res_partner', 'ref'))
        self.patch(self.env['res.partner']._fields['ref'], 'groups', 'base.group_system')
        self.patch(self.registry, 'updated_modules', [])
        tables._register_hook()
        self.assertTrue(self.can_read('res_partner', 'ref'))
        self.patch(self.registry, 'updated_modules', ['base'])
        tables._register_hook()
        self.assertFalse(self.can_read('res_partner', 'ref'))

    def test_access(self):
        for user in (self.report_user, self.designer):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.env['emerald.report.sql.table'].with_user(user).create({
                    'model_id': self.env['ir.model']._get_id('res.partner'),
                })


@tagged('post_install', '-at_install')
class TestSqlReport(SqlCommon):

    def test_report(self):
        elements = [
            self.element('c', 'field', field='code'), self.element('t', text="+{phone_code}", x=100),
        ]
        report = self.create_sql_report(sections={
            'detail': (12, elements),
            'report_footer': (12, [self.element('s', 'summary', field='phone_code', operation='sum')]),
        })
        self.assertEqual(self.texts(report.get_page()), ["CR", "+506", "NI", "+505", "PA", "+507", "1,518"])
        report.definition = self.grouped_definition(
            [{'field': 'code', 'direction': 'desc'}],
            {('group_header', 'g1'): (12, [self.element('g', 'special', special='group_name')])},
        )
        self.assertEqual(self.texts(report.get_page()), ["PA", "NI", "CR"])
        report.definition = self.grouped_definition(
            [], {'detail': (12, elements[:1])}, order=[{'field': 'phone_code', 'direction': 'asc'}],
        )
        self.assertEqual(self.texts(report.get_page()), ["NI", "CR", "PA"])
        self.assertTrue(report._render_pdf().startswith(b'%PDF'))

    def test_amounts(self):
        report = self.create_sql_report(
            "SELECT 1000.5 AS amount, id AS currency FROM res_country CROSS JOIN LATERAL (SELECT currency_id) c WHERE code = 'CR'",
            {'detail': (0, [])},
        )
        self.assertEqual(report.sql_column_ids.mapped('type'), ['float', 'integer'])
        report.sql_query = "SELECT 1000.5 AS amount, currency_id AS currency FROM res_country WHERE code IN ('CR', 'PA') ORDER BY code"
        report.sql_column_ids[0].write({'type': 'monetary', 'currency_column': 'currency'})
        report.definition = self.definition(
            report_footer=(30, [self.element('s', 'summary', field='amount', operation='sum')]),
        )
        self.assertEqual(len(self.texts(report.get_page())), len((self.costa_rica + self.panama).currency_id))
        report.sql_column_ids[0].currency_column = False
        [total] = self.texts(report.get_page())
        self.assertIn("2,001", total)
        with self.assertRaises(ValidationError):
            report.sql_column_ids[0].currency_column = 'other'
        report.sql_column_ids[0].currency_column = 'currency'
        with self.assertRaisesRegex(ValidationError, "id of a currency"):
            report.sql_column_ids[1].type = 'char'
        # Another query, not tested yet
        report.sql_query = "SELECT 1000.5 AS amount, 'CRC' AS currency"
        with self.assertRaisesRegex(UserError, "id of a currency"):
            report.get_page()
        report.action_test_query()
        self.assertFalse(report.sql_column_ids[0].currency_column)

    def test_amounts_check_each_currency_once(self):
        report = self.create_sql_report(
            "SELECT n + 0.5 AS amount, c.currency_id AS currency FROM res_country c, generate_series(1, 40) n WHERE code = 'CR'",
            {'detail': (12, [self.element('n', 'field', field='amount')])},
        )
        report.sql_column_ids[0].write({'type': 'monetary', 'currency_column': 'currency'})
        source = report._make_sql_source(100)
        source.format('amount', (1, self.costa_rica.currency_id.id))
        with self.assertQueryCount(0):
            for number in range(20):
                source.format('amount', (number, self.costa_rica.currency_id.id))

    def test_day_of_a_moment(self):
        """ In the time zone of the user, as when the hour is printed. """
        self.sql_designer.tz = 'America/Costa_Rica'
        report = self.create_sql_report(
            "SELECT TIMESTAMP '2026-02-02 02:00:00' AS moment", {'detail': (12, [self.element('n', 'field', field='moment')])},
        )
        report.sql_column_ids.type = 'date'
        self.assertEqual(self.texts(report.get_page()), ["02/01/2026"])

    def test_names_of_the_columns(self):
        for query in ('SELECT 1 AS "Año"', 'SELECT 1 AS "Total Amount"', "SELECT 1"):
            with self.subTest(query=query), self.assertRaisesRegex(UserError, "Rename the column"):
                self.create_sql_report(query)

    def test_sample_of_another_model(self):
        report = self.create_document_report()
        report.model_id = self.env['ir.model']._get('res.partner')
        self.assertFalse(report.sql_sample_id)

    def test_test_query_keeps_the_choices(self):
        report = self.create_sql_report()
        self.assertEqual(report.sql_column_ids.mapped('label'), ["Id", "Code", "Name", "Phone code", "Currency id"])
        report.sql_column_ids[3].write({'label': "Telephone", 'type': 'char'})
        report.sql_query = "SELECT phone_code, 1 AS other FROM res_country"
        report.action_test_query()
        self.assertEqual(report.sql_column_ids.mapped(lambda column: (column.name, column.label, column.type)), [
            ('phone_code', "Telephone", 'char'), ('other', "Other", 'integer'),
        ])
        # The report still uses a column that disappeared
        self.assertIn("“code”", report.sql_warning)
        with self.assertRaisesRegex(ValidationError, "“code”"):
            report.get_page()

    def test_copy(self):
        report = self.create_sql_report(group_ids=self.env.ref('base.group_user').ids)
        new_report = report.copy()
        self.assertEqual(new_report.sql_query, report.sql_query)
        self.assertEqual(new_report.group_ids, report.group_ids)
        self.assertEqual(new_report.sql_column_ids.mapped('name'), report.sql_column_ids.mapped('name'))
        self.assertEqual(self.texts(new_report.get_page()), ["CR", "NI", "PA"])

    def test_warnings(self):
        report = self.create_sql_report()
        self.assertIn(":company_ids", report.sql_warning)
        self.assertIn("groups", report.sql_warning)
        report.write({
            'sql_query': "SELECT code FROM res_country WHERE 1 = ANY(:company_ids)",
            'group_ids': self.env.ref('base.group_user'),
        })
        self.assertFalse(report.sql_warning)

    def test_validation(self):
        country = self.env['ir.model']._get_id('res.country')
        for values in (
            {'source_type': 'model'},
            {'source_type': 'sql', 'sql_query': " "},
            {'source_type': 'sql', 'sql_query': "SELECT 1 AS a", 'model_id': country},
            {'source_type': 'sql', 'sql_query': "SELECT 1 AS a -- :record_id", 'model_id': country},
            {'source_type': 'sql', 'sql_query': "SELECT :record_id AS a"},
            {'source_type': 'sql', 'sql_query': "SELECT 1 AS a", 'show_in_print_menu': True},
        ):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                self.env['emerald.report'].create({'name': "Test", **values})
        report = self.create_sql_report()
        image = self.element('i', 'image', source='field', field='code')
        for definition in (
            self.definition(detail=(12, [self.element('n', 'field', field='other')])),
            self.definition(detail=(50, [image])),
            self.definition(report_footer=(12, [self.element('s', 'summary', field='code', operation='sum')])),
            self.grouped_definition([{'field': 'code', 'interval': 'month'}], {}),
        ):
            with self.subTest(definition=definition), self.assertRaises(ValidationError):
                report.definition = definition

    # -------------------------------------------------------------------------
    # Access
    # -------------------------------------------------------------------------

    def test_only_sql_designers_write_queries(self):
        report = self.create_sql_report(group_ids=self.env.ref('base.group_user').ids)
        as_designer = report.with_user(self.designer)
        self.assertEqual(as_designer.name, "SQL Report")
        definition = normalize_definition(self.env, report.definition)
        for name, operation in (
            ('write', lambda: as_designer.write({'name': "Changed"})),
            ('write query', lambda: as_designer.write({'sql_query': "SELECT 1 AS a"})),
            ('read query', lambda: as_designer.read(['sql_query'])),
            ('search query', lambda: as_designer.search([('sql_query', 'like', 'a')])),
            ('columns', as_designer.get_sql_fields),
            ('test', as_designer.action_test_query),
            ('preview', lambda: as_designer.get_page(1, definition)),
            ('copy', as_designer.copy),
            ('unlink', as_designer.unlink),
            ('create', lambda: as_designer.create({'name': "x", 'source_type': 'sql', 'sql_query': "SELECT 1 AS a"})),
            ('create without query', lambda: as_designer.create({'name': "x", 'source_type': 'sql'})),
            ('default', lambda: as_designer.with_context(default_source_type='sql').create({'name': "x"})),
        ):
            with self.subTest(operation=name), self.assertRaises((AccessError, ValidationError)):
                operation()
        own = self.create_report().with_user(self.designer)
        own.name = "Mine"
        with self.assertRaises(UserError):
            own.source_type = 'sql'

    def test_groups_of_the_report(self):
        report = self.create_sql_report()
        for user in (self.report_user, self.designer):
            with self.subTest(user=user.login):
                self.assertNotIn(report, self.env['emerald.report'].with_user(user).search([]))
                with self.assertRaises(AccessError):
                    report.with_user(user).get_page()
                with self.assertRaises(AccessError):
                    report.with_user(user)._render_pdf()
        report.group_ids = self.env.ref('emerald_reports.emerald_reports_group_user')
        self.assertEqual(self.texts(report.with_user(self.report_user).get_page()), ["CR", "NI", "PA"])
        with self.assertRaises(AccessError):
            report.with_user(self.internal_user).get_page()

    # -------------------------------------------------------------------------
    # Documents
    # -------------------------------------------------------------------------

    def test_documents(self):
        group = self.env.ref('emerald_reports.emerald_reports_group_user')
        report = self.create_document_report(group_ids=group.ids, show_in_print_menu=True)
        self.assertEqual(self.texts(report.get_page()), ["CR", "CR", "CR", "Page 1 of 1"])
        report = report.with_user(self.report_user)
        runs = list(report._iter_sql_runs([self.panama.id, self.costa_rica.id]))
        self.assertEqual([self.texts({'items': run.compose_page(1)}) for run in runs], [
            ["PA", "PA", "PA", "Page 1 of 1"], ["CR", "CR", "CR", "Page 1 of 1"],
        ])
        pdf = PdfFileReader(io.BytesIO(report._render_pdf([self.panama.id, self.costa_rica.id])))
        self.assertEqual(len(pdf.pages), 2)
        with self.assertRaises(UserError):
            report._render_pdf([])
        with self.assertRaises(UserError):
            report._render_pdf([self.panama.id, 2**31 - 1])
        bindings = self.env['ir.actions.actions'].with_user(self.report_user).get_bindings('res.country')
        self.assertIn("SQL Report", [action['name'] for action in bindings['report']])

    def test_formulas_of_missing_columns(self):
        report = self.create_sql_report("SELECT 1 AS a, 2.5 AS b UNION ALL SELECT 2, NULL", {'detail': (0, [])})
        definition = self.grouped_definition([{'field': 'a'}], {
            'detail': (12, [self.element('t', 'field', field='@total')]),
            ('group_footer', 'g1'): (12, [self.element('s', 'summary', field='b', operation='sum')]),
        })
        definition['formulas'] = [{'name': 'total', 'text': '{a} + {b}'}]
        report.definition = definition
        self.assertEqual(self.texts(report.get_page()), ["3.50", "2.50", "0.00"])
        report.sql_query = "SELECT 1 AS a"
        with self.assertRaisesRegex(ValidationError, "does not return"):
            report.get_page()

    def test_documents_without_access(self):
        report = self.create_document_report(group_ids=self.env.ref('base.group_user').ids).with_user(self.report_user)
        self.env['ir.access'].create({
            'name': "Hide", 'model_id': self.env['ir.model']._get_id('res.country'), 'operation': 'crud',
            'domain': f"[('id', '!=', {self.costa_rica.id})]",
        })
        self.assertTrue(report._render_pdf([self.panama.id]))
        with self.assertRaises(AccessError):
            report._render_pdf([self.panama.id, self.costa_rica.id])
        # Neither the sample
        with self.assertRaises(AccessError):
            report.get_page()

    def test_document_of_odoo(self):
        """ Odoo gives the id of the document to the query, whatever its model is. """
        report = self.create_sql_report(
            "SELECT name, :record_id::int AS doc_entry, :tz AS zone FROM res_country WHERE id = :record_id",
            {'detail': (20, [self.element('t', text="<{doc_entry} {zone}>", width=300)])},
            model_id=self.env['ir.model']._get_id('res.country'),
        )
        reader = new_test_user(self.env, 'emerald_reader', groups='base.group_user')
        report.with_user(self.env.ref('base.user_admin')).write({'is_document': True, 'document_user_id': reader.id})
        actions = self.env['ir.actions.report'].with_user(self.internal_user).with_context(tz='America/Costa_Rica')
        content, _type = actions._render_qweb_pdf(report.sudo().document_action_id.report_name, self.costa_rica.ids)
        self.assertIn(f"<{self.costa_rica.id} America/Costa_Rica>", PdfFileReader(io.BytesIO(content)).pages[0].extract_text())


@tagged('post_install', '-at_install')
class TestSqlDesigner(HttpCase, SqlCommon):

    def test_sql_tour(self):
        self.start_tour('/odoo/emerald-reports', 'emerald_reports_sql', login='emerald_sql')
        report = self.env['emerald.report'].search([('name', '=', "Countries by SQL")])
        self.assertEqual(report.sql_column_ids.mapped('label'), ["Code", "Phone code"])
        self.assertEqual([group['field'] for group in report.definition['groups']], ['code'])
        [detail] = [section for section in report.definition['sections'] if section['type'] == 'detail']
        self.assertEqual([element['field'] for element in detail['elements']], ['phone_code'])

    def test_subreport_of_a_document(self):
        """ The query is executed for the document of each record, that the user must be able to read. """
        partners = self.env['res.partner'].create([{'name': name, 'ref': "sub"} for name in ("Ana", "Beto")])
        self.env.cr.flush()
        document = self.create_sql_report(
            "SELECT :record_id AS document", {'detail': (12, [self.element('d', text="Document {document}", width=200)])},
            model_id=self.env['ir.model']._get_id('res.partner'), sql_sample_id=partners[0].id,
        )
        links = [{'target': ':record_id', 'value': 'id'}]
        main = self.create_report(detail=(30, [
            self.element('n', 'field', field='name'), self.element('s', 'subreport', y=14, width=300, report_id=document.id, links=links),
        ]))
        main.definition = {**main.definition, 'data': {'domain': "[('ref', '=', 'sub')]", 'order': []}}
        texts = [text.replace(',', '') for text in self.texts(main.get_page())]
        self.assertEqual(texts, ["Ana", f"Document {partners[0].id}", "Beto", f"Document {partners[1].id}"])
        # Only for who can open the SQL report
        with self.assertRaisesRegex(UserError, "cannot open one of the subreports"):
            main.with_user(self.designer).get_page()
        with self.assertRaisesRegex(ValidationError, "link its document"):
            main.definition = self.definition(detail=(30, [self.element('s', 'subreport', width=300, report_id=document.id)]))
        with self.assertRaisesRegex(ValidationError, "different types"):
            main.definition = self.definition(detail=(30, [
                self.element('s', 'subreport', width=300, report_id=document.id, links=[{'target': ':record_id', 'value': 'name'}]),
            ]))
        # Never the sample if a record has no document
        links = [{'target': ':record_id', 'value': 'parent_id'}]
        main.definition = {**self.definition(detail=(30, [
            self.element('n', 'field', field='name'),
            self.element('s', 'subreport', y=14, width=300, report_id=document.id, links=links),
            self.element('o', 'subreport', y=14, width=300, report_id=document.id, links=links, on_demand=True, text="Open"),
        ])), 'data': {'domain': "[('ref', '=', 'sub')]", 'order': []}}
        self.assertEqual(self.texts(main.get_page()), ["Ana", "Open", "Beto", "Open"])
        action = main.get_subreport_action('o', 0)
        self.assertEqual(action['params']['record_ids'], [])
        with self.assertRaisesRegex(UserError, "no document"):
            document.get_page(record_ids=[])
        links[0]['value'] = 'color'  # 0
        main.definition = {**self.definition(detail=(30, [
            self.element('s', 'subreport', width=300, report_id=document.id, links=links),
        ])), 'data': {'domain': "[('ref', '=', 'sub')]", 'order': []}}
        self.assertEqual(self.texts(main.get_page()), [])

    def test_export_and_import(self):
        report = self.create_sql_report(group_ids=self.env.ref('base.group_user').ids)
        report.sql_column_ids.filtered(lambda column: column.name == 'code').label = "ISO code"
        with self.assertRaises(AccessError):
            report.with_user(self.designer)._export_reports()
        data = json.loads(json.dumps(report._export_reports()))
        imported = report._import_reports(data)
        self.assertEqual((imported.source_type, imported.sql_query), ('sql', report.sql_query))
        self.assertEqual(
            [(column.name, column.label, column.type) for column in imported.sql_column_ids],
            [(column.name, column.label, column.type) for column in report.sql_column_ids],
        )
        self.assertFalse(imported.group_ids)
        with self.assertRaisesRegex(AccessError, "Only the SQL designers"):
            self.env['emerald.report'].with_user(self.designer)._import_reports(data)
