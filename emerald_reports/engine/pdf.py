# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""PDF output, with ReportLab. It draws composed pages and takes no decision."""

import io

from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from .fonts import font_name
from .vector import iter_path


def render_pdf(runs):
    """ Return a PDF with all of the given :class:`ReportRun`, one after another. """
    output = io.BytesIO()
    canvas = Canvas(output, pageCompression=1)
    for run in runs:
        canvas.setPageSize((run.page_width, run.page_height))
        canvas.setTitle(run.name)
        canvas.setAuthor(run.env.company.name)
        canvas.setCreator("Emerald Reports")
        _draw_run(canvas, run)
    canvas.save()
    return output.getvalue()


def _draw_run(canvas, run):
    for items in run.iter_pages():
        color = None
        readers = {}
        for item in items:
            if item['type'] == 'image':
                image = run.images[item['image']]
                if image.key not in readers:
                    readers[image.key] = ImageReader(io.BytesIO(image.content))
                canvas.drawImage(
                    readers[image.key], item['x'], run.page_height - item['y'] - item['height'],
                    item['width'], item['height'], mask='auto',
                )
                continue
            if item['type'] == 'path':
                _draw_path(canvas, item, run.page_height)
                # The state of the canvas is restored after each path
                continue
            if item['color'] != color:
                color = item['color']
                canvas.setFillColor(color)
            # The origin of a PDF page is its bottom left corner
            if item['type'] == 'rect':
                canvas.rect(
                    item['x'], run.page_height - item['y'] - item['height'],
                    item['width'], item['height'], stroke=0, fill=1,
                )
            else:
                canvas.setFont(font_name(item['bold'], item['italic']), item['font_size'])
                canvas.drawString(item['x'], run.page_height - item['y'], item['text'])
        canvas.showPage()


def _draw_path(canvas, item, page_height):
    path = canvas.beginPath()
    for (start, *points), is_closed in iter_path(item['path']):
        path.moveTo(start[0], page_height - start[1])
        for x, y in points:
            path.lineTo(x, page_height - y)
        if is_closed:
            path.close()
    canvas.saveState()
    if width := item.get('stroke_width'):
        canvas.setStrokeColor(item['color'])
        canvas.setLineWidth(width)
        canvas.setLineJoin(1)
        canvas.setLineCap(1)
    else:
        canvas.setFillColor(item['color'])
    canvas.drawPath(path, stroke=1 if width else 0, fill=0 if width else 1)
    canvas.restoreState()
