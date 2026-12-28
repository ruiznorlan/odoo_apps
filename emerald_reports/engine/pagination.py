# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""First pass: decide which sections go on each page.

It works with the heights of the sections, so the total number of pages is known
before composing any of them and a single page can be composed on its own.
"""

from dataclasses import dataclass, field

from odoo.exceptions import UserError

EPSILON = 0.01  # points, heights are rounded to two decimals


@dataclass(slots=True)
class Block:
    """ A section printed once. """
    section: dict
    height: float
    record: int  # index of the record that it shows
    group: object = None  # Group that it summarizes


@dataclass(slots=True)
class PagePlan:
    number: int
    blocks: list = field(default_factory=list)


class Paginator:
    """ Place blocks one after another, starting new pages when needed.

    :param float body: height available between the page header and footer
    :param set repeated_levels: levels of the groups whose header is printed
        again at the top of each page
    """

    def __init__(self, env, body, repeated_levels=()):
        self.env = env
        self.body = body
        self.repeated_levels = repeated_levels
        self.pages = [PagePlan(1)]
        self.free = body
        self._break_pending = False
        self._open_headers = {}  # level: block of the last header

    def add(self, block, needed=0):
        """ Print ``block``.

        :param float needed: room that must be left on the page, more than the
            height of the block when it cannot be the last one
        """
        section = block.section
        if block.height > self.body + EPSILON:
            raise UserError(self.env._("The sections are taller than the page. Reduce their height or the margins."))
        if needed > self.body + EPSILON:
            # It will not fit in a new page either
            needed = 0
        needed = max(needed, block.height)
        page = self.pages[-1]
        if page.blocks and (
            section.get('new_page_before')
            or (self._break_pending and section['type'] != 'report_footer')
            or needed > self.free + EPSILON
        ):
            self._new_page(block)
        self._break_pending = bool(section.get('new_page_after'))
        self._append(block)
        if section['type'] == 'group_header':
            self._open_headers[block.group.level] = block
        elif section['type'] == 'group_footer':
            self._open_headers.pop(block.group.level, None)

    def _new_page(self, block):
        self.pages.append(PagePlan(len(self.pages) + 1))
        self.free = self.body
        for level, header in sorted(self._open_headers.items()):
            if block.section['type'] == 'group_header' and level >= block.group.level:
                # That group has ended, or prints now its own header
                break
            if level in self.repeated_levels and header.height + block.height <= self.free + EPSILON:
                self._append(Block(header.section, header.height, block.record, header.group))

    def _append(self, block):
        self.pages[-1].blocks.append(block)
        self.free -= block.height
