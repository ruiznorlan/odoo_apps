# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Run the Python code of a source, that leaves a list of dictionaries in ``result``.

It runs with the access rights of who looks at the board, in a connection of its own that
cannot write. ``safe_eval`` is not a complete isolation, so only a trusted group writes
code. What it could use to get other rights, or the database without them, is refused.
Of the records it has their fields and the methods that read. Any other method could run
code that is not checked here, as the server actions do.
"""

import ast
import logging

import psycopg2

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import safe_eval

from .values import convert

_logger = logging.getLogger(__name__)

# What the code can use of the environment. Not to call it: env(su=True). Nor its user, that has all the
# access rights, and gives them to everything that is reached from it
ENV_ATTRIBUTES = {'company', 'companies', 'context', 'lang', 'ref', 'tz', 'uid'}
# The formats of the texts can read any attribute: '{0.env.cr}'.format(record)
FORBIDDEN_ATTRIBUTES = {
    'cr', 'env', 'format', 'format_map', 'pool', 'registry', 'sudo', 'transaction', 'with_env', 'with_user',
}
# The methods of the records that a source can use
READING_METHODS = {
    'browse', 'concat', 'exists', 'fetch', 'filtered', 'filtered_domain', 'formatted_read_group', 'grouped', 'has_access',
    'ids', 'mapped', 'read', 'search', 'search_count', 'search_fetch', 'search_read', 'sorted', 'union', 'with_company',
    'with_context',
}
# The methods of some model that are also a common field, or a method of the lists, the dictionaries or the dates.
# Whose they are is only known when the code runs: see _get_attribute
AMBIGUOUS_METHODS = {'add', 'barcode', 'copy', 'get', 'month', 'ref', 'remove', 'update', 'year'}

# The name of _get_attribute in the code
GETTER = 'sapphire_get_attribute'


def _get_attribute(value, name):
    """ Return an ambiguous attribute, unless it is a method of a record: some open a connection that writes. """
    if isinstance(value, models.BaseModel) and not isinstance(getattr(type(value), name, None), fields.Field):
        raise UserError(value.env._("“%s” cannot be used on the records of a source.", name))
    return getattr(value, name)


class _AmbiguousAttributes(ast.NodeTransformer):
    """ Read the ambiguous attributes with _get_attribute. """

    def visit_Attribute(self, node):
        self.generic_visit(node)
        if node.attr not in AMBIGUOUS_METHODS or not isinstance(node.ctx, ast.Load):
            return node
        return ast.Call(ast.Name(GETTER, ast.Load()), [node.value, ast.Constant(node.attr)], [])


def _is_refused(env, name):
    """ Return whether an attribute must not be used, of whatever object it is.

    The type of the object is not known before the code runs: any method of any model counts.
    """
    if name.startswith('_') or name in FORBIDDEN_ATTRIBUTES:
        return True
    if name in READING_METHODS or name in AMBIGUOUS_METHODS:
        return False
    values = (getattr(Model, name, None) for Model in env.registry.values())
    return any(value is not None and not isinstance(value, fields.Field) for value in values)


def check_code(env, code):
    """ :raise UserError: if the code is not valid, or uses what is not allowed """
    try:
        tree = ast.parse((code or '').strip(), mode='exec')
    except (SyntaxError, ValueError) as error:
        raise UserError(env._("The code is not valid: %s", error)) from None
    allowed_names = {
        id(node.value) for node in ast.walk(tree)
        if isinstance(node, ast.Subscript) or (isinstance(node, ast.Attribute) and node.attr in ENV_ATTRIBUTES)
    }
    # Not in the text: Python takes some different letters as the same name
    if GETTER in ast.unparse(tree):
        raise UserError(env._("“%s” is a reserved name.", GETTER))
    for node in ast.walk(tree):
        name = None
        if isinstance(node, ast.Name) and node.id == 'env' and id(node) not in allowed_names:
            name = 'env'
        elif isinstance(node, ast.Attribute) and _is_refused(env, node.attr):
            name = node.attr
        elif isinstance(node, ast.MatchClass) and node.kwd_attrs:
            # case object(env=found)
            name = node.kwd_attrs[0]
        if name:
            raise UserError(env._("Line %(line)s: “%(name)s” cannot be used in this way in a source.", line=node.lineno, name=name))
    return tree


def get_names(code):
    """ Return the names and the texts used by some code, to know which values it takes into account. """
    try:
        tree = ast.parse((code or '').strip(), mode='exec')
    except (SyntaxError, ValueError):
        return set()
    return {
        node.id if isinstance(node, ast.Name) else node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) or (isinstance(node, ast.Constant) and isinstance(node.value, str))
    }


def run_code(env, code, values, timeout, show_errors=False):
    """ Run some code and return what it leaves in ``result``.

    :raise UserError: if the code fails
    :raise AccessError: if it reads what the user cannot
    """
    checked_code = ast.unparse(_AmbiguousAttributes().visit(check_code(env, code)))
    with env.registry.cursor(readonly=True) as cr:
        cr.execute("SELECT set_config('statement_timeout', %s, true)", [str(timeout * 1000)])
        context = {
            'env': api.Environment(cr, env.uid, dict(env.context)),
            'datetime': safe_eval.datetime,
            'dateutil': safe_eval.dateutil,
            'time': safe_eval.time,
            **values,
            GETTER: _get_attribute,
        }
        try:
            safe_eval.safe_eval(checked_code, context, mode='exec')
            # Before the connection is closed, that some values can need
            return _read_result(context.get('result'), env.lang)
        except AccessError:
            raise
        except psycopg2.errors.QueryCanceled:
            raise UserError(env._("The source takes more than %s seconds, the limit set by the administrator.", timeout)) from None
        except Exception as error:  # noqa: BLE001
            _logger.info("The code of a source has failed: %r", error)
            if not show_errors:
                raise UserError(env._("This source has failed. Ask its author to review it.")) from None
            # safe_eval adds the whole code after its message
            raise UserError(env._("The code has failed: %s", str(error).partition('while evaluating')[0].strip())) from None
        finally:
            cr.rollback()


def _read_result(result, lang):
    if not isinstance(result, (list, tuple)) or not all(isinstance(row, dict) for row in result):
        raise TypeError("“result” must be a list of dictionaries")  # noqa: EM101
    names = list(dict.fromkeys(name for row in result for name in row))
    if not all(isinstance(name, str) for name in names):
        raise TypeError("the keys of the dictionaries must be texts")  # noqa: EM101
    return names, [[convert(row.get(name), lang) for name in names] for row in result]
