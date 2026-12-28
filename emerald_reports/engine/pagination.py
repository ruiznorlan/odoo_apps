# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""First pass: decide which sections and records go on each page.

It only needs the height of the sections and the number of records. Thus the
total number of pages is known before reading any value, and any single page
can be composed on its own.
"""

import math
from dataclasses import dataclass

from odoo.exceptions import UserError

EPSILON = 0.01  # points, heights are rounded to two decimals


@dataclass(frozen=True, slots=True)
class PagePlan:
    number: int
    start: int  # index of the first record of the page
    end: int  # index after the last one
    has_report_header: bool = False
    has_report_footer: bool = False


def paginate(env, heights, printable_height, record_count):
    """ Return the list of :class:`PagePlan`.

    :param dict heights: height of each section, by type
    """
    body = printable_height - heights['page_header'] - heights['page_footer']
    detail = heights['detail']
    if body + EPSILON < max(heights['report_header'], detail, heights['report_footer']):
        raise UserError(env._("The sections are taller than the page. Reduce their height or the margins."))
    if not detail:
        record_count = 0

    def capacity(available):
        return math.floor((available + EPSILON) / detail) if detail else 0

    free = body - heights['report_header']
    end = min(record_count, capacity(free))
    ranges = [(0, end)]
    free -= end * detail
    while end < record_count:
        start, end = end, min(record_count, end + capacity(body))
        ranges.append((start, end))
        free = body - (end - start) * detail
    if heights['report_footer'] > free + EPSILON:
        ranges.append((end, end))

    return [
        PagePlan(
            number, start, end,
            has_report_header=number == 1,
            has_report_footer=number == len(ranges),
        )
        for number, (start, end) in enumerate(ranges, start=1)
    ]
