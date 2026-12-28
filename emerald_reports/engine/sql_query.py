# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Run the query of a report with a PostgreSQL user that can only read what is allowed.

An SQL query knows nothing about the access rights of Odoo, so it never runs in the
connection of Odoo. Changing the role of that connection would not be enough: the query
itself can restore it. What protects the database is, in this order:

* another PostgreSQL user, without any privilege but reading the allowed columns;
* a read-only transaction that is always rolled back, in a connection used only once;
* a cursor, that PostgreSQL only opens for a single statement that returns rows;
* a limit of time and of rows.
"""

import configparser
import json
import logging
import math
import re
from contextlib import closing
from datetime import UTC, date, datetime

import psycopg2
from psycopg2 import errors

from odoo.exceptions import UserError
from odoo.sql_db import connection_info_for
from odoo.tools import config
from odoo.tools.misc import get_lang

_logger = logging.getLogger(__name__)

CONFIG_SECTION = 'emerald_reports'
DEFAULT_TIMEOUT = 30  # seconds
MAX_QUERY_LENGTH = 50000

# Values that a query can use, in the order of the statement below
PARAMETERS = ('user_id', 'company_ids', 'lang', 'tz', 'record_id')
# What can contain a colon that is not a parameter goes first: texts, quoted names and comments
TOKEN_RE = re.compile(rf"""
      --[^\n]*
    | (?<![\w$])[eE]'(?:[^'\\]|\\.|'')*'
    | '[^']*'
    | "[^"]*"
    | (?<![\w$])\$(?P<tag>(?:[^\W\d]\w*)?)\$.*?\$(?P=tag)\$
    | (?P<comment>/\*)
    # Not preceded by a colon, as the casts, nor by a name, as the slices
    | (?<![:\w]):(?P<parameter>{'|'.join(PARAMETERS)}|p_\w+)\b
""", re.DOTALL | re.VERBOSE)
COMMENT_LIMIT_RE = re.compile(r"/\*|\*/")

# The parameters of the report go after these ones, see _make_cursor
OPEN_CURSOR = """
    DO $emerald$
    DECLARE
        rows refcursor := 'emerald_rows';
    BEGIN
        OPEN rows FOR EXECUTE current_setting('emerald.query') USING
            current_setting('emerald.user_id')::int,
            string_to_array(current_setting('emerald.company_ids'), ',')::int[],
            current_setting('emerald.lang'),
            current_setting('emerald.tz'),
            nullif(current_setting('emerald.record_id'), '')::int
            %s;
    END
    $emerald$
"""
# Anything else means that the user was not created as it should
UNSAFE_USER = """
    SELECT r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls
        OR EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member = r.oid)
        OR EXISTS (
            SELECT 1 FROM pg_class c
             WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
               AND c.relnamespace NOT IN ('pg_catalog'::regnamespace, 'information_schema'::regnamespace)
               AND (c.relowner = r.oid
                    OR has_table_privilege(c.oid, 'DELETE, TRUNCATE')
                    OR has_any_column_privilege(c.oid, 'INSERT, UPDATE'))
        )
      FROM pg_roles r
     WHERE r.rolname = session_user
"""
TYPES_BY_OID = {
    16: 'boolean',
    **dict.fromkeys((20, 21, 23, 26), 'integer'),
    **dict.fromkeys((700, 701, 1700), 'float'),
    1082: 'date',
    **dict.fromkeys((1114, 1184), 'datetime'),
}


def get_credentials():
    """ Return the user and the password of the configuration file, or ``None``. """
    parser = configparser.RawConfigParser()
    try:
        parser.read([config['config']])
    except configparser.Error:
        return None
    user = parser.get(CONFIG_SECTION, 'sql_user', fallback='')
    password = parser.get(CONFIG_SECTION, 'sql_password', fallback='')
    return (user, password) if user and password else None


def get_parameters(query):
    """ Return the names of the values used by a query, except those in texts and comments. """
    return {match['parameter'] for match in _iter_parameters(query or '')}


def _iter_parameters(query):
    position = 0
    while match := TOKEN_RE.search(query, position):
        position = match.end()
        if match['parameter']:
            yield match
        elif match['comment']:
            # PostgreSQL allows comments inside comments
            depth = 1
            while depth and (limit := COMMENT_LIMIT_RE.search(query, position)):
                depth += 1 if limit[0] == '/*' else -1
                position = limit.end()
            if depth:
                return


def _number_parameters(env, query, names):
    """ Return the query with the parameters as PostgreSQL expects them: ``$1``, ``$2``... """
    parts, position = [], 0
    for match in _iter_parameters(query):
        if match['parameter'] not in names:
            raise UserError(env._("The query uses :%s, but the report has no parameter with that name.", match['parameter']))
        parts += query[position:match.start()], f"${names.index(match['parameter']) + 1}"
        position = match.end()
    return ''.join([*parts, query[position:]])


def _make_cursor(parameters):
    """ Return the statement that opens the query.

    The names and the types are checked by the definition of the report. The values never
    get here: they are read from a setting, so they cannot change the statement.
    """
    values = []
    for name, sql_type, _value in parameters:
        if not re.fullmatch(r'p_\w+', name, re.ASCII) or not re.fullmatch(r'[a-z]+(\[\])?', sql_type):
            raise ValueError(name)
        source = "current_setting('emerald.parameters')::jsonb"
        if sql_type.endswith('[]'):
            values.append(f", (SELECT array_agg(v) FROM jsonb_array_elements_text({source} -> '{name}') v)::{sql_type}")
        else:
            values.append(f", ({source} ->> '{name}')::{sql_type}")
    return OPEN_CURSOR % '\n            '.join(values)


def run_query(env, query, limit, record_id=None, parameters=()):
    """ Run a query and return its columns and rows.

    :param int limit: maximum number of rows to return
    :param int record_id: document to print
    :param list parameters: ``(name, type, value)`` of the parameters of the report
    :return: ``([(name, type)], [row])``
    :raise UserError: if the query cannot be run
    """
    credentials = get_credentials()
    if not credentials:
        raise UserError(env._("The SQL reports are not configured in this server. Ask your administrator."))
    timeout = max(1, env['ir.config_parameter'].sudo().get_int('emerald_reports.sql_timeout', DEFAULT_TIMEOUT))
    values = {
        'query': _number_parameters(env, query, [*PARAMETERS, *(name for name, _type, _value in parameters)]),
        'parameters': json.dumps({name: value for name, _type, value in parameters}, default=str),
        'user_id': str(env.uid),
        'company_ids': ','.join(map(str, env.companies.ids)),
        'lang': get_lang(env).code,
        'tz': env.user.tz or 'UTC',
        'record_id': str(record_id or ''),
    }
    _name, info = connection_info_for(env.cr.dbname)
    info.update(user=credentials[0], password=credentials[1], connect_timeout=10)
    try:
        connection = psycopg2.connect(**info)
    except psycopg2.OperationalError as error:
        # Without the original error, here and below: Odoo sends it to the browser, with the server or the query
        _logger.warning("The user of the SQL reports cannot connect: %s", error)
        raise UserError(env._("The user of the SQL reports cannot connect to the database. Ask your administrator.")) from None
    # Closed without a commit. It is not reused, as a query can change its session
    with closing(connection):
        connection.set_session(readonly=True)
        cursor = connection.cursor()
        cursor.execute(UNSAFE_USER)
        if cursor.fetchone()[0]:
            raise UserError(env._("The PostgreSQL user of the SQL reports has too many privileges. Ask your administrator."))
        cursor.execute("SELECT set_config('statement_timeout', %s, true)", [str(timeout * 1000)])
        for name, value in values.items():
            cursor.execute("SELECT set_config(%s, %s, true)", [f'emerald.{name}', value])
        try:
            cursor.execute(_make_cursor(parameters))
            cursor.execute("FETCH FORWARD %s FROM emerald_rows", [limit])
            columns = [(column.name, TYPES_BY_OID.get(column.type_code, 'char')) for column in cursor.description]
            rows = cursor.fetchall()
        except errors.QueryCanceled:
            raise UserError(env._("The query takes more than %s seconds, the limit set by the administrator.", timeout)) from None
        except psycopg2.Error as error:
            _logger.info("The query of an SQL report has failed: %s", error)
            raise UserError(_get_message(env, error)) from None
        except (ValueError, OverflowError):
            raise UserError(env._("The query returns a date that cannot be printed.")) from None
    if len({name for name, _type in columns}) != len(columns):
        raise UserError(env._("The query returns two columns with the same name. Rename one of them with AS."))
    lang = values['lang']
    return columns, [tuple(_convert(value, lang) for value in row) for row in rows]


def _get_message(env, error):
    if not env.user.has_group('emerald_reports.emerald_reports_group_sql_designer'):
        # It would show details of the query
        return env._("The query of this report has failed. Ask its author to review it.")
    if isinstance(error, errors.InvalidCursorDefinition):
        return env._("The query must be a single SELECT.")
    message = error.diag.message_primary or str(error)
    if isinstance(error, errors.InsufficientPrivilege):
        return env._(
            "The query uses something that is not allowed. If it is a table, add its model in Configuration › SQL Tables.\n\n%s",
            message,
        )
    return env._("The query is not valid:\n\n%s", message)


def _convert(value, lang):
    """ Return a value of PostgreSQL as the reports expect it. """
    match value:
        case float() if not math.isfinite(value):
            return None
        case None | bool() | int() | float() | str():
            return value
        case datetime():
            return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value
        case date():
            return value
        case dict():
            # The translated fields
            return next((str(value[code]) for code in (lang, 'en_US') if value.get(code)), str(value) if value else '')
        case list():
            return ', '.join(str(item) for item in value)
        case memoryview():
            return ''
    return str(value)
