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

from odoo import api, fields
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
# The methods of some model that are also a common field, or a method of the texts, the lists, the dictionaries or the
# dates. The ones that write fail in a connection that only reads
HARMLESS_METHODS = {'add', 'barcode', 'copy', 'get', 'month', 'ref', 'remove', 'update', 'year'}


def _is_refused(env, name):
    """ Return whether an attribute must not be used, of whatever object it is.

    The type of the object is not known before the code runs: any method of any model counts.
    """
    if name.startswith('_') or name in FORBIDDEN_ATTRIBUTES:
        return True
    if name in READING_METHODS or name in HARMLESS_METHODS:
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
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Name) and node.id == 'env' and id(node) not in allowed_names:
            names = ['env']
        elif isinstance(node, ast.Attribute):
            names = [node.attr]
        elif isinstance(node, ast.MatchClass):
            # case object(env=found)
            names = node.kwd_attrs
        name = next((name for name in names if name == 'env' or _is_refused(env, name)), None)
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
    check_code(env, code)
    with env.registry.cursor(readonly=True) as cr:
        cr.execute("SELECT set_config('statement_timeout', %s, true)", [str(timeout * 1000)])
        context = {
            'env': api.Environment(cr, env.uid, dict(env.context)),
            'datetime': safe_eval.datetime,
            'dateutil': safe_eval.dateutil,
            'time': safe_eval.time,
            **values,
        }
        try:
            safe_eval.safe_eval(code.strip(), context, mode='exec')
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
