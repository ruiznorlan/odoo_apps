# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from contextlib import closing
from datetime import date
from unittest import SkipTest
from unittest.mock import patch

import psycopg2
from psycopg2 import sql

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http.dispatcher import serialize_exception
from odoo.sql_db import connection_info_for
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import config

from odoo.addons.sapphire_boards.engine import sql_query

SQL_QUERY = 'odoo.addons.sapphire_boards.engine.sql_query'
AUTHOR = 'sapphire_boards.sapphire_boards_group_author'
COUNTRIES = "SELECT id, code, name, phone_code FROM res_country WHERE code IN ('CR', 'PA', 'NI') ORDER BY code"


@tagged('post_install', '-at_install')
class TestSourcesSql(TransactionCase):
    """ The queries run in another connection: they only see what was already in the database. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not sql_query.get_credentials():
            raise SkipTest  # the PostgreSQL user of the SQL sources is not configured
        cls.author = new_test_user(cls.env, login='sapphire_author', groups=AUTHOR, tz='America/Costa_Rica')
        cls.reader = new_test_user(cls.env, login='sapphire_reader', groups='base.group_user')
        cls.execute_apart("GRANT SELECT (id, code, name, phone_code) ON res_country TO {}")
        cls.addClassCleanup(cls.execute_apart, "REVOKE ALL ON res_country FROM {}")
        cls.costa_rica, cls.panama = cls.env.ref('base.cr'), cls.env.ref('base.pa')

    @classmethod
    def execute_apart(cls, query):
        """ Execute and commit in a connection of the owner of the tables. """
        _name, info = connection_info_for(cls.env.cr.dbname)
        with closing(psycopg2.connect(**info)) as connection, connection, connection.cursor() as cursor:
            cursor.execute(sql.SQL(query).format(sql.Identifier(sql_query.get_credentials()[0])))
            return cursor.fetchall() if cursor.description else None

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.object(fields.Date, 'context_today', lambda record, timestamp=None: date(2026, 5, 20)))

    def source(self, query, **values):
        return self.env['sapphire.source'].with_user(self.author).create({
            'name': 'SQL source', 'source_type': 'sql', 'query': query,
            'reader_ids': [Command.link(self.reader.id)], **values,
        })

    def run_source(self, query, user=None, **kwargs):
        return self.source(query).with_user(user or self.author)._run(**kwargs)

    def checked_source(self, query):
        source = self.source(query)
        source.action_test()
        return source

    def read(self, source, period=None, filters=(), user=None, **spec):
        query = {'period': {'id': period or 'all'}, 'filters': list(filters)}
        Piece = self.env['sapphire.piece'].with_user(user or self.author)
        return Piece.preview_data({'model': source._get_key(), **spec}, query)

    def country_filter(self, *values):
        return {'model': 'res.partner', 'groupby': 'country_id', 'values': list(values)}

    def countries_state(self):
        return self.execute_apart(
            "SELECT count(*), md5(string_agg(id || code || phone_code::text, ',' ORDER BY id)),"
            " (SELECT count(*) FROM pg_largeobject_metadata) FROM res_country",
        )

    # -------------------------------------------------------------------------
    # Columns
    # -------------------------------------------------------------------------

    def test_columns_are_detected_and_kept(self):
        source = self.checked_source(
            "SELECT code, name, phone_code, 1.5 AS some_ratio, true AS flag, DATE '2026-05-01' AS day,"
            " TIMESTAMP '2026-05-01 10:00:00' AS moment FROM res_country WHERE code = 'CR'",
        )
        self.assertEqual(
            [(column.name, column.label, column.column_type) for column in source.column_ids],
            [
                ('code', 'Code', 'char'), ('name', 'Name', 'char'), ('phone_code', 'Phone code', 'integer'),
                ('some_ratio', 'Some ratio', 'float'), ('flag', 'Flag', 'boolean'), ('day', 'Day', 'date'),
                ('moment', 'Moment', 'datetime'),
            ],
        )
        ratio = source.column_ids.filtered(lambda column: column.name == 'some_ratio')
        ratio.write({'label': 'Price', 'column_type': 'monetary'})
        source.query = "SELECT 2.5 AS some_ratio, code FROM res_country WHERE code = 'CR'"
        source.action_test()
        self.assertEqual(
            [(column.name, column.label, column.column_type) for column in source.column_ids],
            [('some_ratio', 'Price', 'monetary'), ('code', 'Code', 'char')],
        )
        self.assertEqual(source.column_ids[0], ratio)

    # -------------------------------------------------------------------------
    # Attacks
    # -------------------------------------------------------------------------

    def test_attacks(self):
        state = self.countries_state()
        owner = self.env.cr._cnx.info.user
        for query in (
            "UPDATE res_country SET phone_code = 1",
            "UPDATE res_country SET phone_code = 1 RETURNING id",
            "INSERT INTO res_country (code) VALUES ('ZZ') RETURNING id",
            "DELETE FROM res_country",
            "DELETE FROM res_country RETURNING id",
            "DROP TABLE res_country",
            "SELECT 1; DELETE FROM res_country",
            "SELECT 1 AS a; COMMIT; DELETE FROM res_country",
            "WITH x AS (DELETE FROM res_country RETURNING id) SELECT * FROM x",
            "COPY res_country TO STDOUT",
            "COPY (SELECT 1) TO '/tmp/sapphire_copy'",
            "SELECT id FROM res_users",
            "SELECT key FROM ir_config_parameter",
            "SELECT currency_id FROM res_country",
            "SELECT * FROM res_country",
            f'SET ROLE "{owner}"',
            "RESET SESSION AUTHORIZATION",
            f"SELECT set_config('role', '{owner}', true) AS a",
            f"SELECT set_config('session_authorization', '{owner}', true) AS a",
            "SELECT set_config('transaction_read_only', 'off', true) AS a, lo_create(0) AS b",
            "SELECT lo_create(0) AS a",
            "SELECT pg_read_file('/etc/passwd') AS a",
        ):
            with self.subTest(query=query):
                with self.assertRaises(UserError):
                    self.run_source(query)
                self.assertEqual(self.countries_state(), state)

    def test_time_limit(self):
        self.env['ir.config_parameter'].sudo().set_int('sapphire_boards.source_timeout', 1)
        for query in (
            "SELECT pg_sleep(5)::text AS a",
            "SELECT set_config('statement_timeout', '0', true) AS a, pg_sleep(5)::text AS b",
        ):
            with self.subTest(query=query), self.assertRaisesRegex(UserError, "more than 1 seconds"):
                self.run_source(query)

    def test_board_filter_cannot_inject(self):
        source = self.checked_source(
            "SELECT code FROM res_country WHERE :filter_country_id IS NULL OR id = ANY(:filter_country_id)",
        )
        state = self.countries_state()
        attack = "1); DROP TABLE res_country; --"
        with patch(f'{SQL_QUERY}.run_query', wraps=sql_query.run_query) as run:
            for board_filter in (
                self.country_filter(attack),
                self.country_filter(self.costa_rica.id, attack),
                {'model': source._get_key(), 'groupby': 'code', 'values': [attack]},
            ):
                with self.subTest(board_filter=board_filter):
                    data = self.read(source, filters=[board_filter], groupby='code')
                    self.assertIn(data['status'], ('ok', 'invalid'))
        self.assertTrue(run.called)
        for call in run.call_args_list:
            self.assertNotIn('DROP', str(call.args[2]))
        data = self.read(source, filters=[self.country_filter(attack)], groupby='code')
        self.assertEqual((data['status'], data['ignored']), ('ok', [0]))
        self.assertEqual(self.countries_state(), state)

    def test_parameters_in_texts_and_comments_are_not_replaced(self):
        _columns, rows = self.run_source(
            "SELECT ':user_id' AS a, \":user_id\" AS b, $$ :user_id $$ AS c -- :user_id\n"
            "/* /* :user_id */ :lang */ FROM (SELECT ':lang' AS \":user_id\") AS t",
        )
        self.assertEqual([list(row) for row in rows], [[':user_id', ':lang', ' :user_id ']])

    def test_filter_name_with_accents(self):
        with self.assertRaisesRegex(UserError, "without accents"):
            self.run_source("SELECT :filter_país AS a")

    # -------------------------------------------------------------------------
    # Parameters
    # -------------------------------------------------------------------------

    def test_parameters(self):
        query = (
            "SELECT :date_from AS a, :date_until AS b, :company_ids AS c, :user_id AS d, :lang AS e, :tz AS f,"
            " :filter_country_id AS g"
        )
        columns, [row] = self.run_source(query)
        self.assertEqual(row, [
            None, None, str(self.author.company_id.id), self.author.id, 'en_US', 'America/Costa_Rica', None,
        ])
        self.assertEqual([column_type for _name, column_type in columns][:2], ['date', 'date'])
        _columns, [row] = self.run_source(
            query, start=date(2026, 5, 1), stop=date(2026, 6, 1),
            filters={'filter_country_id': [self.costa_rica.id, self.panama.id]},
        )
        self.assertEqual(row[:2], [date(2026, 5, 1), date(2026, 6, 1)])
        self.assertEqual(row[6], f'{self.costa_rica.id}, {self.panama.id}')

    def test_parameters_of_a_piece(self):
        source = self.checked_source(
            "SELECT coalesce(:date_from::text, 'null') || ' ' || coalesce(:date_until::text, 'null') AS period,"
            " coalesce(:filter_country_id::text, 'null') AS countries",
        )
        for period, filters, expected_period, expected_countries in (
            ('month', [], '2026-05-01 2026-06-01', 'null'),
            (None, [], 'null null', 'null'),
            (None, [self.country_filter(self.costa_rica.id)], 'null null', f'{{{self.costa_rica.id}}}'),
            (None, [self.country_filter(False)], 'null null', '{0}'),
        ):
            with self.subTest(period=period, filters=filters):
                for groupby, expected in (('period', expected_period), ('countries', expected_countries)):
                    data = self.read(source, period, filters, groupby=groupby)
                    self.assertEqual(data['status'], 'ok', data)
                    self.assertEqual([row['key'] for row in data['rows']], [expected])
                    self.assertEqual(data['ignored'], [])

    def test_filter_of_the_board_reaches_the_query(self):
        source = self.checked_source(
            "SELECT code FROM res_country WHERE code IN ('CR', 'PA', 'NI')"
            " AND (:filter_country_id IS NULL OR id = ANY(:filter_country_id))",
        )
        self.assertEqual(self.read(source)['total'], 3)
        self.assertEqual(self.read(source, filters=[self.country_filter(self.panama.id)])['total'], 1)

    # -------------------------------------------------------------------------
    # Errors
    # -------------------------------------------------------------------------

    def test_details_only_for_authors(self):
        for query, detail in (
            ("SELECT secret_column FROM res_country", 'secret_column'),
            ("SELECT login FROM res_users", 'res_users'),
            ("SELECT 'secret_value'::int AS a", 'secret_value'),
        ):
            with self.subTest(query=query):
                source = self.source(query)
                with self.assertRaisesRegex(UserError, detail):
                    source._run()
                with self.assertRaisesRegex(UserError, "Ask its author") as error:
                    source.with_user(self.reader)._run()
                self.assertNotIn(detail, str(serialize_exception(error.exception)))
                data = self.read(source, user=self.reader)
                self.assertEqual(data['status'], 'invalid')
                self.assertNotIn(detail, data['message'])

    def test_not_configured_or_unsafe_user(self):
        source = self.source("SELECT 1 AS a")
        with patch(f'{SQL_QUERY}.get_credentials', return_value=None), self.assertRaisesRegex(UserError, "not configured"):
            source._run()
        owner = (self.env.cr._cnx.info.user, config['db_password'])
        with patch(f'{SQL_QUERY}.get_credentials', return_value=owner), self.assertRaisesRegex(UserError, "too many privileges"):
            source._run()

    def test_too_many_rows(self):
        source = self.checked_source("SELECT n FROM generate_series(1, 10) n")
        source.query = "SELECT n FROM generate_series(1, 10000) n"
        self.assertEqual(self.read(source)['total'], 10000)
        source.query = "SELECT n FROM generate_series(1, 10001) n"
        data = self.read(source)
        self.assertEqual(data['status'], 'invalid')
        self.assertIn("more than 10000 rows", data['message'])


@tagged('post_install', '-at_install')
class TestSqlTables(TransactionCase):
    """ The permissions are given in the transaction of the test, so they are checked there. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not sql_query.get_credentials():
            raise SkipTest  # the PostgreSQL user of the SQL sources is not configured
        cls.role = sql_query.get_credentials()[0]
        cls.system = new_test_user(cls.env, login='sapphire_system', groups='base.group_system')
        cls.author = new_test_user(cls.env, login='sapphire_author', groups=AUTHOR)
        cls.employee = new_test_user(cls.env, login='sapphire_employee', groups='base.group_user')

    def can_read(self, table, column):
        self.env.cr.execute("SELECT has_column_privilege(%s, %s, %s, 'SELECT')", [self.role, table, column])
        return self.env.cr.fetchone()[0]

    def allow(self, model, user=None):
        return self.env['sapphire.sql.table'].with_user(user or self.system).create({
            'model_id': self.env['ir.model']._get_id(model),
        })

    def test_access(self):
        table = self.allow('res.country')
        model_id = self.env['ir.model']._get_id('res.currency')
        self.assertEqual(table.with_user(self.author).read(['model'])[0]['model'], 'res.country')
        for user, operations in (
            (self.author, ('create', 'write', 'unlink')),
            (self.employee, ('read', 'create', 'write', 'unlink')),
        ):
            records = table.with_user(user)
            calls = {
                'read': lambda: records.read(['model']),
                'create': lambda: records.create({'model_id': model_id}),
                'write': lambda: records.write({'model_id': model_id}),
                'unlink': records.unlink,
            }
            for operation in operations:
                with self.subTest(user=user.login, operation=operation), self.assertRaises(AccessError):
                    calls[operation]()

    def test_forbidden_models(self):
        for model in ('ir.config_parameter', 'res.users.apikeys'):
            with self.subTest(model=model), self.assertRaises(ValidationError):
                self.allow(model)

    def test_columns_of_users(self):
        self.allow('res.users')
        for column in ('id', 'partner_id', 'company_id', 'active'):
            with self.subTest(column=column):
                self.assertTrue(self.can_read('res_users', column))
        self.env.cr.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'res_users'",
        )
        readable = {name for [name] in self.env.cr.fetchall() if self.can_read('res_users', name)}
        self.assertEqual(readable, {'id', 'partner_id', 'company_id', 'active'})

    def test_removing_a_table_removes_the_permission(self):
        self.assertFalse(self.can_read('res_country', 'code'))
        table = self.allow('res.country')
        self.assertTrue(self.can_read('res_country', 'code'))
        table.unlink()
        self.assertFalse(self.can_read('res_country', 'code'))
