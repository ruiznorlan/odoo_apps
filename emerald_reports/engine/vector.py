# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Paths of straight lines, written as the ones of SVG: ``M x y L x y ... Z``."""

import math

ARC_STEP = math.radians(3)


def make_path(lines, is_closed=True):
    """ Return the path of several lines, each one a list of points. """
    return ''.join(
        'M' + 'L'.join(f'{x:.2f} {y:.2f}' for x, y in points) + ('Z' if is_closed else '') for points in lines
    )


def iter_path(path):
    """ Yield the lines of a path as ``(points, is closed)``. """
    for line in path.split('M')[1:]:
        points = [tuple(map(float, point.split())) for point in line.rstrip('Z').split('L')]
        yield points, line.endswith('Z')


def move_items(items, x, y):
    """ Return the composed items ``x`` and ``y`` points further. """
    result = []
    for item in items:
        if item['type'] == 'path':
            lines = list(iter_path(item['path']))
            path = ''.join(make_path([[(px + x, py + y) for px, py in points]], is_closed) for points, is_closed in lines)
            result.append({**item, 'path': path})
        else:
            result.append({**item, 'x': round(item['x'] + x, 2), 'y': round(item['y'] + y, 2)})
    return result


def make_arc(x, y, radius, start, end):
    """ Return the points of an arc. The angles are in radians, clockwise from the top. """
    steps = max(1, math.ceil(abs(end - start) / ARC_STEP))
    angles = [start + (end - start) * step / steps for step in range(steps + 1)]
    return [(x + radius * math.sin(angle), y - radius * math.cos(angle)) for angle in angles]
