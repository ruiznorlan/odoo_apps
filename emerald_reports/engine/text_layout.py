# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Split a text in the lines that fit in a box."""

from .fonts import ASCENT, LINE_HEIGHT, font_name, text_width

ELLIPSIS = '…'


def layout_text(text, element, is_number=False):
    """ Return the lines of ``text``, placed inside the box of ``element``.

    Each line carries its position, so the outputs only have to draw it.
    """
    style = element['style']
    size = style['font_size']
    font = font_name(style['bold'], style['italic'])
    width = element['width']

    if is_number:
        # Part of a number would be read as another number
        if text_width(text, font, size) > width:
            text = '#' * max(1, int(width / text_width('#', font, size)))
        lines = [text]
    else:
        max_lines = max(1, int((element['height'] + 0.01) / (size * LINE_HEIGHT)))
        lines = _wrap(text, font, size, width, max_lines)

    result = []
    for index, line in enumerate(lines):
        if not line:
            continue
        line_width = text_width(line, font, size)
        x = {'left': 0, 'center': (width - line_width) / 2, 'right': width - line_width}[style['align']]
        result.append({
            'x': round(x, 2),
            'y': round(size * ASCENT + index * size * LINE_HEIGHT, 2),
            'width': round(line_width, 2),
            'text': line,
        })
    return result


def _wrap(text, font, size, width, max_lines):
    lines = []
    for paragraph in text.splitlines():
        paragraph = paragraph.replace('\t', '    ').rstrip()
        if text_width(paragraph, font, size) <= width:
            lines.append(paragraph)
        else:
            lines.extend(_wrap_paragraph(paragraph, font, size, width, max_lines - len(lines) + 1))
        if len(lines) > max_lines:
            break
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = _fit(lines[-1], font, size, width, ELLIPSIS)
    return lines


def _wrap_paragraph(paragraph, font, size, width, max_lines):
    lines = []
    line = ''
    for word in paragraph.split(' '):
        candidate = f'{line} {word}' if line else word
        if text_width(candidate, font, size) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        # A word longer than the box is cut
        while text_width(word, font, size) > width and len(lines) < max_lines:
            head = _fit(word, font, size, width)
            lines.append(head)
            word = word[len(head):]
        line = word
        if len(lines) >= max_lines:
            return lines
    if line:
        lines.append(line)
    return lines


def _fit(text, font, size, width, suffix=''):
    """ Return the longest start of ``text`` that fits with ``suffix``, at least one character. """
    low, high = 1, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if text_width(text[:middle] + suffix, font, size) <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low] + suffix
