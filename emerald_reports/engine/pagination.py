# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""First pass: decide which sections go on each page.

It works with the heights of the sections, so the total number of pages is known
before composing any of them and a single page can be composed on its own.
"""

from dataclasses import dataclass, field, replace

from odoo.exceptions import UserError

EPSILON = 0.01  # points, heights are rounded to two decimals


@dataclass(slots=True)
class Block:
    """ A section printed once. """
    section: dict
    height: float
    record: int  # index of the record that it shows
    group: object = None  # Group that it summarizes
    is_repeated: bool = False
    needed: float = 0  # room for it and for what goes with it
    headers: tuple = ()  # blocks to print again above it when it begins a page
    column: int = 0  # of the detail, when several of them share a row
    run: object = None  # ReportRun of the subreport to which it belongs
    inner: object = None  # the Block of that subreport
    left: float = 0  # from the left margin

    @property
    def advance(self):
        """ Height that it takes from the page. """
        return 0 if self.column else self.height


def section_kind(section):
    """ Return the type of a section, or the one of which it is a part. """
    return section.get('part_of', section['type'])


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
        self._last_headers = {}  # position of the group: block of its last header

    def add(self, block, needed=0):
        """ Print ``block``.

        :param float needed: room that must be left on the page, more than the
            height of the block when it cannot be the last one
        """
        section = block.section
        if block.column:
            # Beside the previous one
            self._break_pending |= bool(section.get('new_page_after'))
            self.pages[-1].blocks.append(block)
            return
        if block.height > self.body + EPSILON:
            raise UserError(self.env._("The sections are taller than the page. Reduce their height or the margins."))
        if needed > self.body + EPSILON:
            # It will not fit in a new page either
            needed = 0
        needed = max(needed, block.height)
        page = self.pages[-1]
        if page.blocks and (
            section.get('new_page_before')
            or (self._break_pending and section_kind(section) != 'report_footer')
            or needed > self.free + EPSILON
        ):
            self._new_page(block)
        self._break_pending = bool(section.get('new_page_after'))
        self._append(block)
        self.track(block)

    def track(self, block):
        """ Remember the last header of each group. """
        if block.section['type'] == 'group_header':
            self._last_headers[block.group.position] = block

    def _new_page(self, block):
        self.pages.append(PagePlan(len(self.pages) + 1))
        self.free = self.body
        for header in [*self.get_repeated_headers(block), *block.headers]:
            if header.height + block.height <= self.free + EPSILON:
                # With its original record, that determined its height
                self._append(replace(header, is_repeated=True))

    def get_repeated_headers(self, block):
        """ Return the headers to print again when ``block`` begins a page: those of the groups that continue. """
        section_type = block.section['type']
        if section_type == 'table' and section_kind(block.section) == 'detail':
            section_type = 'detail'
        match section_type:
            case 'detail':
                positions = len(self._last_headers) and max(self._last_headers) + 1
            case 'group_header':
                positions = block.group.position
            case 'group_footer' | 'table':
                # None in the sections of the report
                positions = block.group.position + 1
            case _:
                return []
        return [
            header for position, header in sorted(self._last_headers.items())
            if position < positions and header.group.level in self.repeated_levels and block.record < header.group.end
        ]

    def _append(self, block):
        self.pages[-1].blocks.append(block)
        self.free -= block.height
