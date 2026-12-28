# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Fields inside of a text: ``Dear {partner_id.name}, page {:page_number}``, formulas: ``{@name}``,
parameters: ``{?name}``, and running totals: ``{#name}``.

``{{`` and ``}}`` are printed as braces.
"""

import re

REFERENCE_RE = re.compile(r'\{\{|\}\}|\{(:?)([A-Za-z_]\w*(?:\.\w+)*|[@#][A-Za-z]\w*|\?[A-Za-z]\w*(?:\.(?:from|to))?)\}', re.ASCII)


def is_field(path):
    """ Whether a path is a field of the source: not a formula, a parameter nor a running total. """
    return path[:1] not in ('@', '?', '#')


def escape_text(text):
    return text.replace('{', '{{').replace('}', '}}')


def escape_names(text, prefixes):
    """ Return a text written when names like ``{@name}`` were still printed as they are. """
    return re.sub(
        rf'\{{\{{|\}}\}}|\{{[{prefixes}][A-Za-z]\w*(?:\.(?:from|to))?\}}',
        lambda match: match[0] if len(match[0]) == 2 else f'{{{match[0]}}}', text,
    )


def parse_references(text):
    """ Return the ``(is special, name)`` of the fields of a text. """
    return [(bool(match[1]), match[2]) for match in REFERENCE_RE.finditer(text) if match[2]]


def fill_text(text, get_value):
    """ Return the text with its fields replaced by ``get_value(is special, name)``. """
    def replace(match):
        return get_value(bool(match[1]), match[2]) if match[2] else match[0][0]
    return REFERENCE_RE.sub(replace, text)
