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

from odoo.addons.sapphire_boards.engine import sql_check, sql_query

SQL_QUERY = 'odoo.addons.sapphire_boards.engine.sql_query'
AUTHOR = 'sapphire_boards.sapphire_boards_group_author'
COUNTRIES = "SELECT id, code, name, phone_code FROM res_country WHERE code IN ('CR', 'PA', 'NI') ORDER BY code"


class SqlSourcesMixin:
    """ What has to be the same in the two ways to run a query. """
    allow_inherited_tests_method = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.author = new_test_user(cls.env, login='sapphire_author', groups=AUTHOR, tz='America/Costa_Rica')
        cls.reader = new_test_user(cls.env, login='sapphire_reader', groups='base.group_user')
        cls.costa_rica, cls.panama = cls.env.ref('base.cr'), cls.env.ref('base.pa')

    @classmethod
    def execute_apart(cls, query):
        """ Execute and commit in a connection of the owner of the tables. """
        _name, info = connection_info_for(cls.env.cr.dbname)
        with closing(psycopg2.connect(**info)) as connection, connection, connection.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchall() if cursor.description else None

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.object(fields.Date, 'context_today', lambda record, timestamp=None: date(2026, 5, 20)))

    slow_queries = ()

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
            "SELECT count(*) AS a FROM generate_series(1, 100000) x, generate_series(1, 100000) y",
            *self.slow_queries,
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

    def test_too_many_rows(self):
        source = self.checked_source("SELECT n FROM generate_series(1, 10) n")
        source.query = "SELECT n FROM generate_series(1, 10000) n"
        self.assertEqual(self.read(source)['total'], 10000)
        source.query = "SELECT n FROM generate_series(1, 10001) n"
        data = self.read(source)
        self.assertEqual(data['status'], 'invalid')
        self.assertIn("more than 10000 rows", data['message'])


@tagged('post_install', '-at_install')
class TestSourcesSqlUser(SqlSourcesMixin, TransactionCase):
    """ With another PostgreSQL user. Its connection only sees what was already in the database. """
    slow_queries = (
        "SELECT pg_sleep(5)::text AS a",
        "SELECT set_config('statement_timeout', '0', true) AS a, pg_sleep(5)::text AS b",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not sql_query.get_credentials():
            raise SkipTest  # the PostgreSQL user of the SQL sources is not configured
        role = sql.Identifier(sql_query.get_credentials()[0])
        cls.execute_apart(sql.SQL("GRANT SELECT (id, code, name, phone_code) ON res_country TO {}").format(role))
        cls.addClassCleanup(cls.execute_apart, sql.SQL("REVOKE ALL ON res_country FROM {}").format(role))

    def test_every_column(self):
        with self.assertRaises(UserError):
            self.run_source("SELECT * FROM res_country")

    def test_unsafe_user(self):
        source = self.source("SELECT 1 AS a")
        owner = (self.env.cr._cnx.info.user, config['db_password'])
        with patch(f'{SQL_QUERY}.get_credentials', return_value=owner), self.assertRaisesRegex(UserError, "too many privileges"):
            source._run()


@tagged('post_install', '-at_install')
class TestSourcesSqlChecked(SqlSourcesMixin, TransactionCase):
    """ With the user of Odoo, that can read everything: only the check of the query protects the database. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not sql_check.is_available():
            raise SkipTest  # the library pglast is not installed

    def setUp(self):
        super().setUp()
        self.startPatcher(patch(f'{SQL_QUERY}.get_credentials', return_value=None))
        self.env['ir.config_parameter'].sudo().set_bool(sql_query.CHECK_PARAMETER, True)
        columns = {'res_country': ['id', 'code', 'name', 'phone_code']}
        self.startPatcher(patch.object(self.registry['sapphire.sql.table'], '_get_allowed_columns', lambda records: columns))
        self.enterContext(self.registry_test_mode())

    def test_not_configured(self):
        source = self.source("SELECT 1 AS a")
        self.assertTrue(source.is_sql_configured)
        with patch.object(sql_check, 'pglast', None):
            self.assert_not_ready(source)
        self.env['ir.config_parameter'].sudo().set_bool(sql_query.CHECK_PARAMETER, False)
        self.assert_not_ready(source)

    def assert_not_ready(self, source):
        source.invalidate_recordset(['is_sql_configured'])
        self.assertFalse(source.is_sql_configured)
        with patch(f'{SQL_QUERY}._fetch') as fetch, self.assertRaisesRegex(UserError, "are not ready"):
            source._run()
        fetch.assert_not_called()

    def test_only_the_allowed_columns(self):
        columns, _rows = self.run_source("SELECT * FROM res_country WHERE code = 'CR'")
        self.assertEqual([name for name, _type in columns], ['id', 'code', 'name', 'phone_code'])
        for query in (
            "SELECT c::text AS a FROM res_country c WHERE code = 'CR'",
            "SELECT to_jsonb(c) AS a FROM res_country c WHERE code = 'CR'",
        ):
            with self.subTest(query=query):
                _columns, [[value]] = self.run_source(query)
                self.assertIn('506', str(value))
                self.assertNotIn('create_uid', str(value))

    def test_attacks_to_the_check(self):
        for query in (
            # Other schemas and the catalog
            "SELECT code FROM public.res_country",
            "SELECT public.res_country.code FROM res_country",
            "SELECT login FROM public.res_users",
            "SELECT rolname FROM pg_roles",
            "SELECT passwd FROM pg_catalog.pg_shadow",
            "SELECT query FROM pg_stat_activity",
            "SELECT table_name FROM information_schema.tables",
            "TABLE res_users",
            "WITH pg_authid AS (SELECT 1 AS a) SELECT a FROM pg_authid",
            "SELECT (WITH pg_roles AS (SELECT 1 AS a) SELECT a FROM pg_roles) AS a, rolname FROM pg_roles",
            'SELECT login FROM "res_users"',
            'SELECT login FROM U&"res\\005fusers"',
            "SELECT a FROM (SELECT login AS a FROM res_users) t",
            "SELECT 1 AS a WHERE EXISTS (SELECT 1 FROM res_users WHERE login = 'admin')",
            "SELECT code FROM res_country UNION SELECT login FROM res_users",
            "SELECT code FROM res_country ORDER BY (SELECT max(login) FROM res_users)",
            "SELECT 1 AS a LIMIT (SELECT count(*) FROM res_users)",
            # Functions that read or do something else
            "SELECT query_to_xml('SELECT login FROM res_users', true, false, '')::text AS a",
            "SELECT pg_catalog.query_to_xml('SELECT login FROM res_users', true, false, '')::text AS a",
            "SELECT table_to_xml('res_users', true, false, '')::text AS a",
            "SELECT * FROM ts_stat('SELECT login::tsvector FROM res_users')",
            "SELECT current_setting('sapphire.query') AS a",
            "SELECT set_config('search_path', 'public', true) AS a",
            "SELECT pg_terminate_backend(1) AS a",
            "SELECT pg_advisory_lock(1)::text AS a",
            "SELECT pg_sleep(1)::text AS a",
            "SELECT nextval('res_users_id_seq') AS a",
            "SELECT public.sum(1) AS a",
            "SELECT * FROM ROWS FROM (pg_ls_dir('.')) AS a",
            # Written as a column
            "SELECT ('sapphire.query'::text).current_setting AS a",
            "SELECT (1).pg_terminate_backend AS a",
            "SELECT (SELECT 1).pg_sleep AS a",
            # The same with the name of a table, that has no such column
            "SELECT t.current_setting FROM unnest(ARRAY['data_directory']) AS t",
            "SELECT t.pg_read_file FROM unnest(ARRAY['PG_VERSION']) AS t",
            "SELECT t.pg_ls_dir FROM unnest(ARRAY['.']) t",
            "SELECT t.ts_stat FROM unnest(ARRAY['SELECT 1']) AS t",
            "SELECT t.pg_terminate_backend FROM generate_series(1, 2) AS t",
            "SELECT pg_catalog.unnest.pg_read_file FROM unnest(ARRAY['PG_VERSION'])",
            "SELECT unnest.pg_read_file FROM unnest(ARRAY['PG_VERSION'])",
            "SELECT t.regclass FROM unnest(ARRAY['res_users']) AS t",
            "SELECT t.a.pg_sleep FROM (SELECT 1 AS a) t",
            "SELECT c.pg_typeof FROM res_country c",
            "SELECT 1 AS a FROM unnest(ARRAY['.']) AS t ORDER BY t.pg_ls_dir",
            "SELECT t.pg_read_file FROM unnest(ARRAY['PG_VERSION']) AS t, (SELECT 1 AS pg_read_file) AS u",
            "SELECT (SELECT max(t.pg_read_file) FROM (SELECT 'a' AS pg_read_file) t), t.pg_read_file FROM unnest(ARRAY['PG_VERSION']) t",
            "WITH t AS (SELECT 'a' AS pg_read_file) SELECT (SELECT t.pg_read_file FROM unnest(ARRAY['PG_VERSION']) t) FROM t",
            "SELECT j.pg_sleep FROM (SELECT 1 AS id) a JOIN (SELECT 1 AS id) b USING (id) AS j",
            "SELECT \"t\".\"pg_read_file\" FROM unnest(ARRAY['PG_VERSION']) AS \"t\"",
            # Types, operators and values
            "SELECT 'res_users'::regclass::text AS a",
            "SELECT '(1)'::public.res_users AS a",
            "SELECT 1 OPERATOR(public.+) 1 AS a",
            "SELECT 1 OPERATOR(public.=) ANY (SELECT 1) AS a",
            "SELECT 'a' COLLATE public.other AS a",
            "SELECT current_user::text AS a",
            "SELECT session_user::text AS a",
            "SELECT current_schema::text AS a",
            # More than reading
            "SELECT code INTO sapphire_copy FROM res_country",
            "CREATE TEMP TABLE sapphire_copy AS SELECT 1",
            "SELECT code FROM res_country FOR UPDATE",
            "DO $$ BEGIN PERFORM 1; END $$",
            "EXPLAIN SELECT 1",
            "SELECT 1 AS a) t; SELECT (2",
            "SELECT 1 AS a) t, (SELECT login FROM res_users",
            "SELECT xmlelement(name a)::text AS a",
            "SELECT 1 AS a --\n; DELETE FROM res_country",
            "",
            "-- nothing",
        ):
            with self.subTest(query=query), patch(f'{SQL_QUERY}._fetch') as fetch:
                with self.assertRaises(UserError):
                    self.run_source(query)
                # It is the check who refuses them, not an error of PostgreSQL
                fetch.assert_not_called()

    def test_columns_named_like_functions(self):
        """ Only if they are surely columns of a table. """
        tables = {'some_table': ['id', 'name', 'version'], 'other_table': ['id']}
        for query in (
            "SELECT t.version FROM some_table t",
            "SELECT some_table.version, some_table.name FROM some_table",
            "SELECT t.version FROM some_table t WHERE EXISTS (SELECT 1 FROM some_table t WHERE t.version = 'a')",
        ):
            with self.subTest(query=query):
                self.assertIn(query, sql_check.check_query(self.env, query, tables, 'public'))
        for query in (
            "SELECT t.version FROM other_table t",
            "SELECT t.version FROM some_table AS t (a, b, c)",
            "WITH some_table AS (SELECT 1 AS id) SELECT some_table.version FROM some_table",
            "SELECT t.version FROM other_table t WHERE EXISTS (SELECT 1 FROM some_table t)",
            "SELECT t.version FROM (some_table a CROSS JOIN other_table b) AS t",
        ):
            with self.subTest(query=query), self.assertRaisesRegex(UserError, "also a function"):
                sql_check.check_query(self.env, query, tables, 'public')

    def test_second_barrier(self):
        """ Without the check, the tables of Odoo cannot be found by their name. """
        with self.assertRaisesRegex(UserError, "does not exist"):
            # A name that is only valid in another part of the query
            self.run_source(
                "SELECT (WITH res_users AS (SELECT 1 AS login) SELECT login FROM res_users) AS a, login AS b FROM res_users",
            )
        with patch.object(sql_check, 'check_query', lambda env, query, *args: query):
            for query in ("SELECT code FROM res_country", "SELECT login FROM res_users"):
                with self.subTest(query=query), self.assertRaisesRegex(UserError, "does not exist"):
                    self.run_source(query)
            with self.assertRaisesRegex(UserError, "single SELECT|read-only"):
                self.run_source("DELETE FROM public.res_country RETURNING id")

    def test_length(self):
        self.assertEqual(self.run_source("SELECT 1" + "+1" * 500 + " AS a")[1], [[501]])
        with self.assertRaisesRegex(UserError, "stack depth"):
            # The parser reads the deepest one that is allowed, and PostgreSQL refuses it without closing
            self.run_source("SELECT 1" + "+1" * 4990)
        with self.assertRaisesRegex(UserError, "too long"):
            self.run_source("SELECT 1" + "+1" * 30000)

    def test_queries_of_an_author(self):
        for query, expected in (
            ("SELECT count(*) AS a FROM res_country WHERE code IN ('CR', 'PA');", [[2]]),
            ("SELECT 'ñandú' AS a; -- é", [['ñandú']]),
            ("SELECT code AS a FROM res_country WHERE code = 'CR' -- the last line", [['CR']]),
            ("WITH c AS (SELECT code, phone_code FROM res_country WHERE code = 'CR') SELECT c.phone_code FROM c", [[506]]),
            ("WITH res_country AS (SELECT code FROM res_country WHERE code = 'CR') SELECT code FROM res_country", [['CR']]),
            ("SELECT a.code FROM res_country a JOIN res_country b USING (id) WHERE b.code = 'CR'", [['CR']]),
            ("SELECT name->>'en_US' AS a FROM res_country WHERE code = 'CR'", [['Costa Rica']]),
            ("SELECT extract(year FROM DATE '2026-05-01')::int AS a", [[2026]]),
            ("SELECT date_trunc('month', TIMESTAMP '2026-05-09' AT TIME ZONE 'UTC' AT TIME ZONE :tz)::date AS a", [[date(2026, 5, 1)]]),
            ("SELECT (current_date - current_date) + coalesce(NULL, 3) AS a", [[3]]),
            ("SELECT sum(n) OVER (ORDER BY n) AS a FROM generate_series(1, 2) n", [[1], [3]]),
            ("SELECT trim(' a ') || upper(substring('bcd' FROM 1 FOR 1)) AS a", [['aB']]),
            ("SELECT CASE WHEN 'abc' ILIKE 'A%' THEN 1 ELSE 2 END AS a", [[1]]),
            ("SELECT count(*) FILTER (WHERE n > 1) AS a FROM (VALUES (1), (2)) AS t(n)", [[1]]),
            ("SELECT (string_to_array('a,b', ','))[2] AS a", [['b']]),
            ("SELECT DATE '2026-05-01' + INTERVAL '1 month' < DATE '2026-07-01' AS a", [[True]]),
        ):
            with self.subTest(query=query):
                self.assertEqual([list(row) for row in self.run_source(query)[1]], expected)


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


@tagged('post_install', '-at_install')
class TestSqlAllowedColumns(TransactionCase):
    """ What the queries can read, whatever the way to run them is. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.system = new_test_user(cls.env, login='sapphire_system', groups='base.group_system')

    def allow(self, model):
        return self.env['sapphire.sql.table'].with_user(self.system).create({'model_id': self.env['ir.model']._get_id(model)})

    def test_forbidden_models(self):
        for model in ('ir.config_parameter', 'res.users.apikeys'):
            with self.subTest(model=model), self.assertRaises(ValidationError):
                self.allow(model)

    def test_allowed_columns(self):
        Table = self.env['sapphire.sql.table']
        self.assertEqual(Table._get_allowed_columns(), {})
        self.allow('res.users')
        self.assertEqual({name: set(columns) for name, columns in Table._get_allowed_columns().items()}, {
            'res_users': {'id', 'partner_id', 'company_id', 'active'},
        })
        self.allow('res.company')
        # The table that links two allowed models
        self.assertEqual(set(Table._get_allowed_columns()['res_company_users_rel']), {'cid', 'user_id'})

    def test_check_is_off_until_an_administrator_turns_it_on(self):
        parameter = self.env.ref('sapphire_boards.sql_without_user')
        self.assertEqual((parameter.key, parameter.value), (sql_query.CHECK_PARAMETER, 'False'))
        author = new_test_user(self.env, login='sapphire_author', groups=AUTHOR)
        with self.assertRaises(AccessError):
            parameter.with_user(author).value = 'True'
        with patch(f'{SQL_QUERY}.get_credentials', return_value=None):
            self.assertFalse(sql_query.is_configured(self.env))
            parameter.with_user(self.system).value = 'True'
            self.assertEqual(sql_query.is_configured(self.env), sql_check.is_available())

    def test_query_with_the_allowed_columns(self):
        """ From the list of tables to the rows, without replacing anything. """
        if not sql_check.is_available():
            self.skipTest("the library pglast is not installed")
        self.allow('res.users')
        self.env['ir.config_parameter'].sudo().set_bool(sql_query.CHECK_PARAMETER, True)
        source = self.env['sapphire.source'].create({'name': 'SQL source', 'query': "SELECT * FROM res_users"})
        with patch(f'{SQL_QUERY}.get_credentials', return_value=None), self.registry_test_mode():
            columns, rows = source._run()
            self.assertEqual({name for name, _type in columns}, {'id', 'partner_id', 'company_id', 'active'})
            self.assertTrue(rows)
            for query in ("SELECT password FROM res_users", "SELECT u.login FROM res_users u", "SELECT value FROM ir_config_parameter"):
                source.query = query
                with self.subTest(query=query), self.assertRaises(UserError):
                    source._run()

    def test_allowed_functions_only_calculate(self):
        """ A volatile function could write or change something, also in other versions of PostgreSQL. """
        self.env.cr.execute("""
            SELECT proname FROM pg_proc
             WHERE pronamespace = 'pg_catalog'::regnamespace AND proname = ANY(%s) AND provolatile = 'v'
        """, [list(sql_check.ALLOWED_FUNCTIONS)])
        self.assertEqual(self.env.cr.fetchall(), [])
