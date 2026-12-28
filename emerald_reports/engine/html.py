# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""HTML output: the composed pages in a single file, without scripts."""

from markupsafe import escape

from odoo.tools.misc import get_lang

from .rows import clean_text

STYLE = """
body { margin: 0; padding: 16px; background: #E9ECEF; }
svg { display: block; margin: 0 auto 16px; background: #FFFFFF; box-shadow: 0 1px 4px rgba(0, 0, 0, .3); max-width: 100%%; height: auto; }
text { font-family: "Liberation Sans", Arial, Helvetica, sans-serif; white-space: pre; }
.symbols { position: absolute; width: 0; height: 0; }
@page { size: %(width)spt %(height)spt; margin: 0; }
@media print { body { padding: 0; background: none; } svg { margin: 0; box-shadow: none; break-after: page; } }
"""


def render_html(run):
    """ Return the pages of a :class:`ReportRun` as an HTML document. """
    size = {'width': run.page_width, 'height': run.page_height}
    parts = [(
        f'<!DOCTYPE html>\n<html lang="{escape(get_lang(run.env).iso_code)}">\n<head>\n<meta charset="utf-8">\n'
        f'<title>{_text(run.name)}</title>\n<style>{STYLE % size}</style>\n</head>\n<body>\n'
    )]
    symbols = set()
    for number, items in enumerate(run.iter_pages(), start=1):
        for key in {item['image'] for item in items if item['type'] == 'image'} - symbols:
            # Once in the file, even if every page has it
            symbols.add(key)
            parts.append(
                f'<svg class="symbols" aria-hidden="true"><symbol id="image_{key}" viewBox="0 0 1 1" preserveAspectRatio="none">'
                f'<image width="1" height="1" preserveAspectRatio="none" href="{escape(run.images[key].data_uri)}"/></symbol></svg>\n',
            )
        label = escape(run.env._("Page %(number)s of %(total)s", number=number, total=run.page_count))
        parts.append(
            f'<svg role="group" aria-label="{label}" width="{run.page_width}pt" height="{run.page_height}pt" '
            f'viewBox="0 0 {run.page_width} {run.page_height}">\n',
        )
        parts.extend(map(_draw, items))
        parts.append('</svg>\n')
    parts.append('</body>\n</html>\n')
    return ''.join(parts).encode()


def _draw(item):
    match item['type']:
        case 'rect':
            return f'<rect x="{item["x"]}" y="{item["y"]}" width="{item["width"]}" height="{item["height"]}" fill="{item["color"]}"/>\n'
        case 'path' if width := item.get('stroke_width'):
            return (
                f'<path d="{item["path"]}" fill="none" stroke="{item["color"]}" stroke-width="{width}" '
                'stroke-linejoin="round" stroke-linecap="round"/>\n'
            )
        case 'path':
            return f'<path d="{item["path"]}" fill="{item["color"]}"/>\n'
        case 'image':
            return f'<use href="#image_{item["image"]}" x="{item["x"]}" y="{item["y"]}" width="{item["width"]}" height="{item["height"]}"/>\n'
    look = (' font-weight="700"' if item['bold'] else '') + (' font-style="italic"' if item['italic'] else '')
    return (
        f'<text x="{item["x"]}" y="{item["y"]}" font-size="{item["font_size"]}" fill="{item["color"]}"{look}>'
        f'{_text(item["text"])}</text>\n'
    )


def _text(text):
    return escape(clean_text(text))
