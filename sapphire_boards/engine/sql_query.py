# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Run the query of a source with a PostgreSQL user that can only read what is allowed.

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
import re
from contextlib import closing

import psycopg2
from psycopg2 import errors

from odoo.exceptions import UserError
from odoo.sql_db import connection_info_for
from odoo.tools import config

from .values import convert

_logger = logging.getLogger(__name__)

CONFIG_SECTION = 'sapphire_boards'
# The values that a query can use, in the order of the statement below. The filters go after them
PARAMETERS = ('user_id', 'company_ids', 'lang', 'tz', 'date_from', 'date_until')
# What can contain a colon that is not a parameter goes first: texts, quoted names and comments
TOKEN_RE = re.compile(rf"""
      --[^\n]*
    | (?<![\w$])[eE]'(?:[^'\\]|\\.|'')*'
    | '[^']*'
    | "[^"]*"
    | (?<![\w$])\$(?P<tag>(?:[^\W\d]\w*)?)\$.*?\$(?P=tag)\$
    | (?P<comment>/\*)
    # Not preceded by a colon, as the casts, nor by a name, as the slices
    | (?<![:\w]):(?P<parameter>{'|'.join(PARAMETERS)}|filter_\w+)\b
""", re.DOTALL | re.VERBOSE)
COMMENT_LIMIT_RE = re.compile(r"/\*|\*/")
FILTER_RE = re.compile(r'filter_\w+', re.ASCII)

OPEN_CURSOR = """
    DO $sapphire$
    DECLARE
        rows refcursor := 'sapphire_rows';
    BEGIN
        OPEN rows FOR EXECUTE current_setting('sapphire.query') USING
            current_setting('sapphire.user_id')::int,
            string_to_array(current_setting('sapphire.company_ids'), ',')::int[],
            current_setting('sapphire.lang'),
            current_setting('sapphire.tz'),
            nullif(current_setting('sapphire.date_from'), '')::date,
            nullif(current_setting('sapphire.date_until'), '')::date
            %s;
    END
    $sapphire$
"""
# The values are read from a setting, so they cannot change the statement
FILTER_VALUE = """,
            CASE WHEN jsonb_typeof(current_setting('sapphire.filters')::jsonb -> '%(name)s') = 'array'
                 THEN ARRAY(SELECT v::int FROM jsonb_array_elements_text(current_setting('sapphire.filters')::jsonb -> '%(name)s') v)
            END::int[]"""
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


def _number_parameters(query, names):
    """ Return the query with the parameters as PostgreSQL expects them: ``$1``, ``$2``... """
    parts, position = [], 0
    for match in _iter_parameters(query):
        parts += query[position:match.start()], f"${names.index(match['parameter']) + 1}"
        position = match.end()
    return ''.join([*parts, query[position:]])


def run_query(env, query, values, limit, timeout, show_errors=False):
    """ Run a query and return its columns and rows.

    :param dict values: those of ``PARAMETERS`` and, by its name, a list of ids for each filter in use
    :param bool show_errors: whether the user can see details of the query
    :return: ``([(name, type)], [row])``
    :raise UserError: if the query cannot be run
    """
    credentials = get_credentials()
    if not credentials:
        raise UserError(env._("The SQL sources are not configured in this server. Ask your administrator."))
    filters = sorted(get_parameters(query) - set(PARAMETERS))
    if not all(FILTER_RE.fullmatch(name) for name in filters):
        raise UserError(env._("The names of the filters can only have letters without accents, digits and underscores."))
    settings = {
        'query': _number_parameters(query, [*PARAMETERS, *filters]),
        'filters': json.dumps({name: values.get(name) for name in filters}),
        **{name: str(values.get(name) or '') for name in PARAMETERS},
        'company_ids': ','.join(map(str, values['company_ids'])),
    }
    _name, info = connection_info_for(env.cr.dbname)
    info.update(user=credentials[0], password=credentials[1], connect_timeout=10)
    try:
        connection = psycopg2.connect(**info)
    except psycopg2.OperationalError as error:
        # Without the original error, here and below: Odoo sends it to the browser, with the server or the query
        _logger.warning("The user of the SQL sources cannot connect: %s", error)
        raise UserError(env._("The user of the SQL sources cannot connect to the database. Ask your administrator.")) from None
    # Closed without a commit. It is not reused, as a query can change its session
    with closing(connection):
        connection.set_session(readonly=True)
        cursor = connection.cursor()
        cursor.execute(UNSAFE_USER)
        if cursor.fetchone()[0]:
            raise UserError(env._("The PostgreSQL user of the SQL sources has too many privileges. Ask your administrator."))
        cursor.execute("SELECT set_config('statement_timeout', %s, true)", [str(timeout * 1000)])
        for name, value in settings.items():
            cursor.execute("SELECT set_config(%s, %s, true)", [f'sapphire.{name}', value])
        try:
            cursor.execute(OPEN_CURSOR % ''.join(FILTER_VALUE % {'name': name} for name in filters))
            cursor.execute("FETCH FORWARD %s FROM sapphire_rows", [limit])
            columns = [(column.name, TYPES_BY_OID.get(column.type_code, 'char')) for column in cursor.description]
            return columns, [[convert(value, values['lang']) for value in row] for row in cursor.fetchall()]
        except errors.QueryCanceled:
            raise UserError(env._("The source takes more than %s seconds, the limit set by the administrator.", timeout)) from None
        except psycopg2.Error as error:
            _logger.info("The query of a source has failed: %s", error)
            raise UserError(_get_message(env, error, show_errors)) from None
        except (ValueError, OverflowError):
            raise UserError(env._("The query returns a date that cannot be shown.")) from None


def _get_message(env, error, show_errors):
    if not show_errors:
        return env._("This source has failed. Ask its author to review it.")
    if isinstance(error, errors.InvalidCursorDefinition):
        return env._("The query must be a single SELECT.")
    message = error.diag.message_primary or str(error)
    if isinstance(error, errors.InsufficientPrivilege):
        return env._(
            "The query uses something that is not allowed. If it is a table, an administrator can add it in Configuration › SQL Tables.\n\n%s",
            message,
        )
    return env._("The query is not valid:\n\n%s", message)
