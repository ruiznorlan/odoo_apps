# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Word output: the sections of the report as rows of a table, that can be edited.

The file is written directly, as Odoo has no library for it.
"""

import io
import zipfile

from markupsafe import escape

from .rows import Grid, clean_text

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\
<Default Extension="xml" ContentType="application/xml"/>\
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>\
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>\
<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>\
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>"""
RELATIONSHIPS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>"""
OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE = 'http://schemas.openxmlformats.org/package/2006/relationships'
WORD = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{WORD}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/>\
<w:sz w:val="18"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr></w:pPrDefault></w:docDefaults></w:styles>"""
CORE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" \
xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title><dc:creator>%s</dc:creator></cp:coreProperties>"""
CELL_MARGIN = 40  # twentieths of a point
MAX_BORDER_WIDTH = 96  # eighths of a point


def render_docx(run):
    """ Return a :class:`ReportRun` as a Word document. """
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', CONTENT_TYPES)
        archive.writestr('_rels/.rels', RELATIONSHIPS % (
            f'<Relationship Id="rId1" Type="{OFFICE}/officeDocument" Target="word/document.xml"/>'
            f'<Relationship Id="rId2" Type="{PACKAGE}/metadata/core-properties" Target="docProps/core.xml"/>'
        ))
        archive.writestr('docProps/core.xml', CORE % (_text(run.name), _text(run.env.company.name)))
        archive.writestr('word/_rels/document.xml.rels', RELATIONSHIPS % (
            f'<Relationship Id="rId1" Type="{OFFICE}/styles" Target="styles.xml"/>'
            f'<Relationship Id="rId2" Type="{OFFICE}/footer" Target="footer1.xml"/>'
        ))
        archive.writestr('word/styles.xml', STYLES)
        archive.writestr('word/footer1.xml', _make_footer(run))
        with archive.open('word/document.xml', 'w') as document:
            for part in _iter_document(run):
                document.write(part.encode())
    return output.getvalue()


def _make_footer(run):
    # The number of each page is only known by Word
    field = '<w:fldSimple w:instr="{}"><w:r><w:t>1</w:t></w:r></w:fldSimple>'
    number, total = '\1', '\2'
    label = str(_text(run.env._("Page %(number)s of %(total)s", number='{number}', total='{total}')))
    label = label.replace('{number}', number).replace('{total}', total)
    parts = []
    for name, value in (('PAGE', number), ('NUMPAGES', total)):
        before, _found, label = label.partition(value)
        parts.append(f'<w:r><w:t xml:space="preserve">{before}</w:t></w:r>' + field.format(name))
    parts.append(f'<w:r><w:t xml:space="preserve">{label}</w:t></w:r>')
    return (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:ftr xmlns:w="{WORD}"><w:p><w:pPr><w:jc w:val="right"/></w:pPr>'
        f'{"".join(parts)}</w:p></w:ftr>'
    )


def _iter_document(run):
    grid = Grid(run)
    widths = [_twips(width) for width in grid.widths]
    table_start = (
        f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblInd w:w="{_twips(grid.starts[0])}" w:type="dxa"/>'
        f'<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="{CELL_MARGIN}" w:type="dxa"/><w:right w:w="{CELL_MARGIN}" w:type="dxa"/>'
        f'</w:tblCellMar></w:tblPr><w:tblGrid>{"".join(f"""<w:gridCol w:w="{width}"/>""" for width in widths)}</w:tblGrid>'
    )
    # Between two tables, or Word would join them, and after the last one
    separator = '<w:p><w:pPr><w:spacing w:line="20" w:lineRule="exact"/></w:pPr></w:p>'
    yield (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document xmlns:w="{WORD}" xmlns:r="{OFFICE}"><w:body>'
    )
    is_open = False
    for section in run.iter_sections():
        if section.type == 'page_header' and is_open:
            # Only the first rows of a table are repeated on each page
            yield f'</w:tbl>{separator}'
            is_open = False
        if not is_open:
            yield table_start
            is_open = True
        for row in grid.make_rows(section):
            yield _make_row(row, widths, section)
    if is_open:
        yield f'</w:tbl>{separator}'
    page = run.definition['page']
    orientation = ' w:orient="landscape"' if page['orientation'] == 'landscape' else ''
    margins = ' '.join(f'w:{side}="{_twips(page[f"margin_{side}"])}"' for side in ('top', 'right', 'bottom', 'left'))
    yield (
        f'<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>'
        f'<w:pgSz w:w="{_twips(run.page_width)}" w:h="{_twips(run.page_height)}"{orientation}/>'
        f'<w:pgMar {margins} w:header="0" w:footer="{_twips(page["margin_bottom"] / 2)}" w:gutter="0"/></w:sectPr></w:body></w:document>'
    )


def _make_row(row, widths, section):
    properties = '<w:cantSplit/>' + f'<w:trHeight w:val="{_twips(row.height)}" w:hRule="atLeast"/>'
    if section.type == 'page_header':
        properties += '<w:tblHeader/>'
    cells = []
    position = 0
    ordered = sorted(row.cells, key=lambda cell: cell.column)
    for index, cell in enumerate(ordered):
        if cell.column < position:
            # Two elements in the same place: below the previous one
            cells[-1][2].append(cell)
            continue
        first = max(cell.first, position)
        if first > position:
            cells.append([position, first - 1, []])
        last = max(cell.last, first)
        if index + 1 < len(ordered):
            last = max(min(last, ordered[index + 1].first - 1), cell.column, first)
        cells.append([first, last, [cell]])
        position = last + 1
    if position < len(widths):
        cells.append([position, len(widths) - 1, []])
    return f'<w:tr><w:trPr>{properties}</w:trPr>{"".join(_make_cell(row, widths, *cell) for cell in cells)}</w:tr>'


def _make_cell(row, widths, first, last, contents):
    style = contents[0].element['style'] if contents else {}
    borders = {}
    for start, end, color, is_above in row.lines:
        if start <= first <= end:
            borders['top' if is_above else 'bottom'] = 4, color
    if style.get('border_width'):
        size = min(max(round(style['border_width'] * 8), 2), MAX_BORDER_WIDTH)
        borders = dict.fromkeys(('top', 'left', 'bottom', 'right'), (size, style['border_color']))
    properties = f'<w:tcW w:w="{sum(widths[first:last + 1])}" w:type="dxa"/>'
    if last > first:
        properties += f'<w:gridSpan w:val="{last - first + 1}"/>'
    if borders:
        properties += '<w:tcBorders>{}</w:tcBorders>'.format(''.join(
            f'<w:{side} w:val="single" w:sz="{borders[side][0]}" w:space="0" w:color="{borders[side][1][1:]}"/>'
            for side in ('top', 'left', 'bottom', 'right') if side in borders
        ))
    if background := style.get('background') or row.section.background:
        properties += f'<w:shd w:val="clear" w:color="auto" w:fill="{background[1:]}"/>'
    paragraphs = ''.join(
        _make_paragraph(line, cell.element['style'])
        for cell in contents for text in cell.content.texts if text for line in text.split('\n')
    )
    return f'<w:tc><w:tcPr>{properties}</w:tcPr>{paragraphs or "<w:p/>"}</w:tc>'


def _make_paragraph(text, style):
    look = ''.join((
        '<w:b/>' if style['bold'] else '', '<w:i/>' if style['italic'] else '',
        f'<w:color w:val="{style["color"][1:]}"/>', f'<w:sz w:val="{round(style["font_size"] * 2)}"/>',
        '<w:u w:val="single"/>' if style['underline'] else '',
    ))
    return (
        f'<w:p><w:pPr><w:jc w:val="{style["align"]}"/></w:pPr><w:r><w:rPr>{look}</w:rPr>'
        f'<w:t xml:space="preserve">{_text(text)}</w:t></w:r></w:p>'
    )


def _text(text):
    return escape(clean_text(text))


def _twips(points):
    return round(points * 20)
