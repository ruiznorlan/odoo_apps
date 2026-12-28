# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Check the query of a source, for the servers where another PostgreSQL user cannot be created.

There the query runs with the user of Odoo, that can read the whole database. So it is read
first with the parser of PostgreSQL itself, and everything that is not listed here is refused:

* a single SELECT, without anything that writes, locks or creates;
* only the allowed tables, and only functions and types that do nothing but calculate;
* each table is replaced by a subquery with its allowed columns: the others do not exist.

The connection adds its own limits, see ``sql_query``: it is read-only, and it only finds by
their name the objects of the catalog, so a table that is not replaced here does not exist.
"""

try:
    import pglast
    from pglast import ast
except ImportError:
    pglast = None

from odoo.exceptions import UserError

# The parser calls itself for each level of an expression, and with tens of thousands of them it
# would end the whole server. A level takes two characters: this is far from that
MAX_LENGTH = 10000

ALLOWED_NODES = {
    'A_ArrayExpr', 'A_Const', 'A_Expr', 'A_Indices', 'A_Indirection', 'A_Star', 'Alias', 'BitString', 'BoolExpr', 'Boolean',
    'BooleanTest', 'CaseExpr', 'CaseWhen', 'CoalesceExpr', 'CollateClause', 'ColumnRef', 'CommonTableExpr', 'Float', 'FuncCall',
    'GroupingFunc', 'GroupingSet', 'Integer', 'JoinExpr', 'MinMaxExpr', 'NullTest', 'ParamRef', 'RangeFunction',
    'RangeSubselect', 'RangeVar', 'ResTarget', 'RowExpr', 'SQLValueFunction', 'SelectStmt', 'SortBy', 'String', 'SubLink',
    'TypeCast', 'TypeName', 'WindowDef', 'WithClause',
}
# Some functions run a query written in a text, read files, or change settings: only these ones are known to be safe
ALLOWED_FUNCTIONS = {
    'count', 'sum', 'avg', 'min', 'max', 'bool_and', 'bool_or', 'every', 'string_agg', 'array_agg', 'json_agg', 'jsonb_agg',
    'json_object_agg', 'jsonb_object_agg', 'stddev', 'stddev_pop', 'stddev_samp', 'variance', 'var_pop', 'var_samp', 'corr',
    'covar_pop', 'covar_samp', 'mode', 'percentile_cont', 'percentile_disc', 'regr_avgx', 'regr_avgy', 'regr_count',
    'regr_intercept', 'regr_r2', 'regr_slope', 'row_number', 'rank', 'dense_rank', 'percent_rank', 'cume_dist', 'ntile',
    'lag', 'lead', 'first_value', 'last_value', 'nth_value', 'abs', 'ceil', 'ceiling', 'floor', 'round', 'trunc', 'sign',
    'sqrt', 'cbrt', 'power', 'pow', 'exp', 'ln', 'log', 'mod', 'div', 'width_bucket', 'lower', 'upper', 'initcap', 'length',
    'char_length', 'character_length', 'left', 'right', 'substr', 'substring', 'btrim', 'ltrim', 'rtrim', 'replace',
    'split_part', 'concat', 'concat_ws', 'position', 'strpos', 'lpad', 'rpad', 'translate', 'reverse', 'format',
    'starts_with', 'overlay', 'like_escape', 'similar_to_escape', 'regexp_replace', 'regexp_match', 'regexp_matches',
    'regexp_count', 'regexp_substr', 'regexp_like', 'regexp_split_to_array', 'regexp_split_to_table', 'to_char', 'to_number',
    'to_date', 'to_timestamp', 'date_trunc', 'date_part', 'date_bin', 'extract', 'age', 'now', 'timezone', 'make_date',
    'make_time', 'make_timestamp', 'make_timestamptz', 'make_interval', 'justify_days', 'justify_hours', 'justify_interval',
    'overlaps', 'isfinite', 'jsonb_extract_path', 'jsonb_extract_path_text', 'json_extract_path', 'json_extract_path_text',
    'jsonb_typeof', 'json_typeof', 'jsonb_array_length', 'json_array_length', 'jsonb_array_elements',
    'jsonb_array_elements_text', 'json_array_elements', 'json_array_elements_text', 'jsonb_each', 'jsonb_each_text',
    'jsonb_object_keys', 'jsonb_build_object', 'jsonb_build_array', 'to_json', 'to_jsonb', 'unnest', 'array_length',
    'array_position', 'array_remove', 'array_append', 'array_cat', 'array_to_string', 'string_to_array', 'cardinality',
    'generate_series',
}
ALLOWED_TYPES = {
    'int2', 'int4', 'int8', 'smallint', 'integer', 'bigint', 'numeric', 'decimal', 'float4', 'float8', 'real', 'bool',
    'boolean', 'text', 'varchar', 'bpchar', 'char', 'date', 'time', 'timetz', 'timestamp', 'timestamptz', 'interval', 'json',
    'jsonb', 'uuid',
}
# What a column can be called although it is also a function: at worst, it runs one that only calculates
SAFE_NAMES = ALLOWED_FUNCTIONS | ALLOWED_TYPES | {'name'}
# Also the user, the role and the schema can be written this way
ALLOWED_VALUES = ('CURRENT_DATE', 'CURRENT_TIME', 'CURRENT_TIMESTAMP', 'LOCALTIME', 'LOCALTIMESTAMP')

# The operators and collations that are written with a schema
NAME_ATTRIBUTES = {'A_Expr': 'name', 'SubLink': 'operName', 'CollateClause': 'collname'}


def is_available():
    return pglast is not None


def check_query(env, query, tables, schema):
    """ Return the query to run in place of another, once it is known to be safe.

    :param str query: with its parameters as ``$1``, ``$2``...
    :param dict tables: the names of the allowed columns, by table
    :param str schema: where those tables are
    :raise UserError: if the query uses anything that is not allowed
    """
    if len(query) > MAX_LENGTH:
        raise UserError(env._("The query is too long: it can have %s characters.", MAX_LENGTH))
    if '\0' in query:
        raise UserError(env._("The query must be a single SELECT."))
    try:
        statements = pglast.parse_sql(query)
    except pglast.Error as error:
        raise UserError(env._("The query is not valid:\n\n%s", error.args[0] if error.args else error)) from None
    if len(statements) != 1 or type(statements[0].stmt).__name__ != 'SelectStmt':
        raise UserError(env._("The query must be a single SELECT."))
    [statement] = statements
    nodes = list(_iter_nodes(statement.stmt))
    for node in nodes:
        if type(node).__name__ not in ALLOWED_NODES:
            raise UserError(env._("The query must be a single SELECT, that only reads. This is not allowed: %s", type(node).__name__))
    names = {node.ctename for node in nodes if isinstance(node, ast.CommonTableExpr)}
    used = set()
    for node in nodes:
        _check_node(env, node, tables, names)
        if isinstance(node, ast.RangeVar) and node.relname in tables:
            used.add(node.relname)
    _check_columns(env, nodes, tables, names)
    start = statement.stmt_location or 0
    text = query[start:start + statement.stmt_len] if statement.stmt_len else query[start:]
    if not used:
        return text
    # The names of the query find these subqueries before the tables. The line break ends a possible comment
    return "WITH %s\nSELECT * FROM (\n%s\n) AS sapphire_query" % (
        ', '.join(
            f"{_quote(table)} AS NOT MATERIALIZED"
            f" (SELECT {', '.join(map(_quote, tables[table]))} FROM {_quote(schema)}.{_quote(table)})"
            for table in sorted(used)
        ),
        text,
    )


def _iter_nodes(root):
    pending = [root]
    while pending:
        item = pending.pop()
        if isinstance(item, (tuple, list)):
            pending.extend(item)
        elif isinstance(item, ast.Node):
            yield item
            pending.extend(getattr(item, name) for name in item)


def _check_node(env, node, tables, names):
    if isinstance(node, ast.RangeVar):
        if node.catalogname or node.schemaname:
            raise UserError(env._("Write the tables without their schema: %s", node.relname))
        if node.relname not in tables and node.relname not in names:
            raise UserError(env._(
                "The table “%s” is not allowed. An administrator can add it in Configuration › SQL Tables.", node.relname,
            ))
    elif isinstance(node, ast.CommonTableExpr):
        if node.ctename.startswith('pg_'):
            # Out of its scope, the name would be that of a table of the catalog
            raise UserError(env._("The names that start with “pg_” are not allowed: %s", node.ctename))
    elif isinstance(node, ast.FuncCall):
        if not _is_allowed(node.funcname, ALLOWED_FUNCTIONS):
            raise UserError(env._("This function is not allowed: %s", _get_name(node.funcname)))
    elif isinstance(node, ast.TypeName):
        if node.setof or node.pct_type or not _is_allowed(node.names, ALLOWED_TYPES):
            raise UserError(env._("This type is not allowed: %s", _get_name(node.names)))
    elif isinstance(node, (ast.A_Expr, ast.SubLink, ast.CollateClause)):
        names = getattr(node, NAME_ATTRIBUTES[type(node).__name__]) or ()
        if len(names) > 1 and [name.sval for name in names[:-1]] != ['pg_catalog']:
            raise UserError(env._("Write it without its schema: %s", _get_name(names)))
    elif isinstance(node, ast.SortBy):
        if node.useOp:
            raise UserError(env._("This operator is not allowed: %s", _get_name(node.useOp)))
    elif isinstance(node, ast.SQLValueFunction):
        if not any(node.op.name.removeprefix('SVFOP_').removesuffix('_N') == name for name in ALLOWED_VALUES):
            raise UserError(env._("This function is not allowed: %s", node.op.name.removeprefix('SVFOP_').lower()))
    elif isinstance(node, ast.ColumnRef):
        if len(node.fields) > 2:
            raise UserError(env._("Write the columns with the name of their table only: %s", _get_name(node.fields)))
    elif isinstance(node, ast.A_Indirection):
        # PostgreSQL reads (value).name also as name(value), whatever the function is
        if any(isinstance(item, ast.String) for item in node.indirection):
            raise UserError(env._("A name after a parenthesis is not allowed: (…).%s", _get_name(node.indirection)))


def _check_columns(env, nodes, tables, names):
    """ Refuse the columns that could be functions.

    PostgreSQL reads ``t.name`` as ``name(t)`` if ``t`` has no such column. So a name that is also the one of a function or
    of a type is only accepted if it is surely a column: every ``t`` of the query, whatever its scope is, is an allowed table
    that has it.
    """
    columns = {}
    for node in nodes:
        if isinstance(node, ast.ColumnRef) and len(node.fields) == 2 and isinstance(node.fields[1], ast.String):
            table, column = (field.sval for field in node.fields)
            if column not in SAFE_NAMES:
                columns.setdefault(column, set()).add(table)
    env.cr.execute("""
        SELECT proname FROM pg_proc WHERE pronamespace = 'pg_catalog'::regnamespace AND proname = ANY(%(names)s)
         UNION
        SELECT typname FROM pg_type WHERE typnamespace = 'pg_catalog'::regnamespace AND typname = ANY(%(names)s)
    """, {'names': list(columns)})
    functions = [name for [name] in env.cr.fetchall()]
    if not functions:
        return
    # What each name stands for: the columns of an allowed table, or nothing if it is something else
    known, table_aliases = {}, set()
    for node in nodes:
        if isinstance(node, ast.RangeVar):
            has_columns = node.relname in tables and node.relname not in names and not (node.alias and node.alias.colnames)
            known.setdefault(node.alias.aliasname if node.alias else node.relname, []).append(
                set(tables[node.relname]) if has_columns else set(),
            )
            table_aliases.add(id(node.alias))
    for node in nodes:
        if isinstance(node, ast.Alias) and id(node) not in table_aliases:
            known.setdefault(node.aliasname, []).append(set())
    for name in functions:
        for table in columns[name]:
            if not known.get(table) or not all(name in options for options in known[table]):
                raise UserError(env._("“%s” is also a function of PostgreSQL. Give that column another name.", f'{table}.{name}'))


def _is_allowed(names, allowed):
    names = [name.sval for name in names or ()]
    if len(names) == 2 and names[0] == 'pg_catalog':
        names = names[1:]
    return len(names) == 1 and names[0] in allowed


def _get_name(names):
    return '.'.join(getattr(name, 'sval', '*') for name in names or ())


def _quote(name):
    return '"%s"' % name.replace('"', '""')
