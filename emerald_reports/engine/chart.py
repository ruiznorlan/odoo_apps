# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Charts, drawn as composed items: the preview, the PDF and the web page show the same."""

import math
from dataclasses import dataclass
from datetime import date

from dateutil.relativedelta import relativedelta

from .definition import pivot_groups, pivot_specs
from .fonts import ASCENT, LINE_HEIGHT, font_name, text_width
from .formats import format_number
from .grouping import OTHERS
from .pivot import Pivot
from .text_layout import fit_text, layout_text
from .vector import make_arc, make_path

# In this order, neighbors are told apart also by those who do not see some colors
PALETTE = ('#257DE0', '#F47230', '#00B894', '#F2A600', '#EE7FAC', '#008A17', '#6A4CE2', '#EC4647')
OTHERS_COLOR = '#9AA0A6'
INK = '#5F6368'  # of the axes and the legend
GRID = '#E3E5E8'
BASELINE = '#9AA0A6'
MAX_SERIES = len(PALETTE)
MAX_CATEGORIES = 200
MAX_MARKERS = 24
MAX_VALUE = 1e100  # their sums and proportions can also be calculated
MAX_BAR = 18  # points
GAP = 1.5  # between two marks
STEPS = {'day': {'days': 1}, 'week': {'weeks': 1}, 'month': {'months': 1}, 'quarter': {'months': 3}, 'year': {'years': 1}}


class ChartError(ValueError):
    """ The data cannot be drawn. The message is printed instead. """


@dataclass(slots=True)
class ChartData:
    names: list  # of the categories
    series: list  # (name, one value per category or None, color)
    format: object  # function that returns a value as text
    is_integer: bool
    others: int | None = None  # position of the category with the ones that are not shown


def make_chart_pivot(source, element, values):
    """ Return the :class:`Pivot` of a chart. """
    env = source.env
    [category], series = pivot_groups(element)
    specs = pivot_specs(element)
    if Pivot.find_currencies(source, specs, values) > 1:
        # Also before sorting by them
        raise ChartError(env._("The amounts are in several currencies: a chart cannot compare them. Group the report by currency, or filter one of them."))
    pivot = Pivot(source, [category], series, specs, values, MAX_SERIES)
    if element['kind'] == 'pie' and len(pivot.get_leaves()) > MAX_SERIES:
        if category['limit']:
            # Joining more of them would show other ones than those that were asked for
            raise ChartError(env._("A pie chart shows up to %s categories. Show fewer of them, or use bars.", MAX_SERIES))
        sort = {'field': specs[0][0], 'operation': specs[0][1]}
        category = {**category, 'sort': sort, 'direction': 'desc', 'limit': MAX_SERIES - 1, 'others': True}
        pivot = Pivot(source, [category], series, specs, values)
    return pivot


def make_chart_data(source, element, values):
    """ Return the :class:`ChartData` of some records.

    :raise ChartError: if they cannot be drawn
    """
    env = source.env
    pivot = make_chart_pivot(source, element, values)
    [spec] = pivot.specs
    currencies = set()

    def get_amount(summary):
        """ Return the only amount. A zero in another currency adds nothing. """
        if not summary:
            return None
        value = next((value for value in summary if not isinstance(value, tuple) or value[0]), summary[0])
        if isinstance(value, tuple):
            currencies.add(value[1])
            value = value[0]
        return value

    leaves = pivot.get_leaves()
    names, rows = [], []
    empty = 0 if spec[1] in ('sum', 'count') else None
    # A pie has no place for what is missing
    for group in leaves if element['kind'] == 'pie' else _fill_dates(leaves, element['category'], pivot.rows):
        if isinstance(group, str):
            names.append(group)
            rows.append([empty] * max(len(pivot.columns), 1))
            continue
        names.append(group.name)
        if pivot.columns:
            cells = pivot.get_cells(group)
            rows.append([get_amount(cells[number, spec]) if (number, spec) in cells else empty for number in range(len(pivot.columns))])
        else:
            rows.append([get_amount(group.summaries[spec])])
    if len(names) > MAX_CATEGORIES:
        raise ChartError(env._(
            "There are %(count)s categories, more than the %(limit)s that a chart can show. Group the dates by month, or show only the first ones.",
            count=source.format_integer(len(names)), limit=MAX_CATEGORIES,
        ))
    if not any(value is not None for row in rows for value in row):
        raise ChartError(env._("There is no data for the chart."))
    if any(value is not None and not abs(value) < MAX_VALUE for row in rows for value in row):
        raise ChartError(env._("There are values too large to be drawn."))
    if element['kind'] == 'pie':
        colors = [OTHERS_COLOR if group.key is OTHERS else color for group, color in zip(leaves, PALETTE, strict=False)]
        series = [(names[index], [row[0]], colors[index]) for index, row in enumerate(rows)]
        if any((row[0] or 0) < 0 for row in rows):
            raise ChartError(env._("A pie chart cannot show negative values. Use bars."))
        if not any(row[0] for row in rows):
            raise ChartError(env._("There is no data for the chart."))
    elif len(pivot.columns) > 1:
        series = [
            (column.name, [row[number] for row in rows], OTHERS_COLOR if column.key is OTHERS else PALETTE[number])
            for number, column in enumerate(pivot.columns)
        ]
    else:
        series = [(pivot.columns[0].name if pivot.columns else '', [row[0] for row in rows], element['chart_color'])]
    currency = next((currency for currency in currencies if currency), None)
    is_monetary = source.get_type(spec[0]) == 'monetary' and spec[1] != 'count'
    return ChartData(
        names, series, lambda value: source.format_summary(*spec, (value, currency) if is_monetary else value, element['format']),
        spec[1] == 'count' or source.get_type(spec[0]) == 'integer',
        next((index for index, group in enumerate(leaves) if group.key is OTHERS), None),
    )


def _fill_dates(leaves, category, grouping):
    """ Return the groups, with the names of the periods between them that have no records.

    Without them, two months that are far apart would seem to be consecutive.
    """
    dated = [group for group in leaves if isinstance(group.key, date)]
    if not category['interval'] or category['sort'] or category['limit'] or len(dated) < 2:
        return leaves
    [first, *_others, last] = sorted(group.key for group in dated)
    step = relativedelta(**STEPS[category['interval']])
    if (last - first).days > MAX_CATEGORIES * 366:
        return leaves
    periods = [first]
    # Without calculating the one after the last: there may be no such year
    while periods[-1] < last and len(periods) <= MAX_CATEGORIES:
        periods.append(first + step * len(periods))
    if len(periods) > MAX_CATEGORIES:
        return leaves
    if category['direction'] == 'desc':
        periods.reverse()
    groups = {group.key: group for group in dated}
    return [
        *(groups.get(period) or grouping.make_name(grouping.groups[0], period) for period in periods),
        *(group for group in leaves if group not in dated),
    ]


def draw_chart(env, element, data, width, height):
    """ Return the composed items of a chart, from the top left corner of its box. """
    return _Drawing(env, element, data, width, height).draw()


def draw_message(text, element, width, height):
    """ Return the items of a text that takes the place of a drawing. """
    style = {**element['style'], 'align': 'center', 'color': INK, 'bold': False, 'italic': False, 'background': None, 'border_width': 0}
    lines = layout_text(text, {'width': max(width - 8, 1), 'height': height, 'style': style})
    if not lines:
        return []
    size = style['font_size']
    top = max((height - len(lines) * size * LINE_HEIGHT) / 2, 0)
    return [_make_text(line['x'] + 4, line['y'] + top, line['text'], size, INK) for line in lines]


def _make_text(x, y, text, size, color, bold=False):
    return {
        'type': 'text', 'x': round(x, 2), 'y': round(y, 2), 'width': round(text_width(text, font_name(bold, False), size), 2),
        'text': text, 'font_size': size, 'bold': bold, 'italic': False, 'color': color,
    }


class _Drawing:
    def __init__(self, env, element, data, width, height):
        self.env = env
        self.element = element
        self.data = data
        self.width = width
        self.height = height
        self.size = element['style']['font_size']
        self.line_height = self.size * LINE_HEIGHT
        self.font = font_name(False, False)
        self.items = []

    def draw(self):
        top = self._draw_title()
        if self.element['kind'] == 'pie':
            self._draw_pie(top)
            return self.items
        if self.element['legend'] and len(self.data.series) > 1:
            top = self._draw_legend(top)
        is_horizontal = self.element['kind'] == 'horizontal_bar'
        # The averages of the parts do not add up to the one of the whole
        self.stacked = self.element['stacked'] and self.element['value']['operation'] in ('sum', 'count') and len(self.data.series) > 1 and self.element['kind'] != 'line'
        ticks, labels = self._make_axis(self.width if is_horizontal else self.height - top)
        if is_horizontal:
            self._draw_horizontal(top, ticks, labels)
        else:
            self._draw_vertical(top, ticks, labels)
        return self.items

    # Pieces

    def _measure(self, text):
        return text_width(text, self.font, self.size)

    def _add_text(self, x, y, text, color=INK, align='left'):
        shift = {'left': 0, 'center': 0.5, 'right': 1}[align] * self._measure(text)
        self.items.append(_make_text(x - shift, y, text, self.size, color))

    def _add_rect(self, x, y, width, height, color):
        self.items.append({
            'type': 'rect', 'x': round(x, 2), 'y': round(y, 2), 'width': round(width, 2), 'height': round(height, 2), 'color': color,
        })

    def _add_path(self, lines, color, stroke_width=None):
        self.items.append({
            'type': 'path', 'path': make_path(lines, not stroke_width), 'color': color,
            **({'stroke_width': stroke_width} if stroke_width else {}),
        })

    def _draw_title(self):
        """ Draw the title. Return where the rest begins. """
        if not self.element['title']:
            return 0
        size = round(self.size * 1.25, 2)
        text = fit_text(self.element['title'], font_name(True, False), size, self.width)
        width = text_width(text, font_name(True, False), size)
        x = {'left': 0, 'center': 0.5, 'right': 1}[self.element['style']['align']] * (self.width - width)
        self.items.append(_make_text(x, size * ASCENT, text, size, self.element['style']['color'], bold=True))
        return size * LINE_HEIGHT + 4

    def _draw_legend(self, top):
        x, swatch = 0, self.size * 0.7
        for name, _values, color in self.data.series:
            text = fit_text(name, self.font, self.size, self.width - swatch - 4)
            width = swatch + 4 + self._measure(text)
            if x and x + width > self.width:
                x, top = 0, top + self.line_height
            self._add_rect(x, top + (self.line_height - swatch) / 2, swatch, swatch, color)
            self._add_text(x + swatch + 4, top + self.size * ASCENT, text)
            x += width + 12
        return top + self.line_height + 4

    # Value axis

    def _get_limits(self):
        values = [[value or 0 for value in series[1]] for series in self.data.series]
        if self.stacked:
            columns = list(zip(*values, strict=True))
            highest = max(sum(value for value in column if value > 0) for column in columns)
            lowest = min(sum(value for value in column if value < 0) for column in columns)
        else:
            highest, lowest = max(map(max, values)), min(map(min, values))
        return min(lowest, 0), max(highest, 0)

    def _make_axis(self, length):
        """ Return the values of the axis, round ones, and their texts. """
        low, high = self._get_limits()
        if high - low < 1 / MAX_VALUE:
            low, high = 0, 1
        count = min(max(int(length / (self.size * 4)), 2), 6)
        raw = (high - low) / count
        magnitude = 10 ** math.floor(math.log10(raw))
        step = next(factor * magnitude for factor in (1, 2, 2.5, 5, 10) if factor * magnitude >= raw * 0.999)
        if self.data.is_integer:
            step = max(math.ceil(step), 1)
        first, last = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
        ticks = [number * step for number in range(first, last + 1)]
        largest = max(abs(ticks[0]), abs(ticks[-1]))
        divisor, suffix = 1, '%s'
        if largest >= 1e6:
            divisor, suffix = 1e6, self.env._("%s M", '%s')
        elif largest >= 1e4:
            divisor, suffix = 1e3, self.env._("%s K", '%s')
        decimals = next((digits for digits in range(7) if abs(round(step / divisor, digits) - step / divisor) < step / divisor * 1e-6), 6)
        return ticks, [suffix.replace('%s', format_number(self.env, tick / divisor, decimals)) if tick else '0' for tick in ticks]

    # Bars, lines and areas

    def _draw_vertical(self, top, ticks, labels):
        left = max(map(self._measure, labels)) + 6
        band = (self.width - left) / len(self.data.names)
        lines, step = self._make_labels(band)
        bottom = self.height - max((len(texts) for texts in lines), default=1) * self.line_height - 3
        top += self.line_height if self.element['show_values'] else self.size / 2
        if bottom - top < 10 or self.width - left < 10:
            raise ChartError(self.env._("The chart is too small."))
        scale = (bottom - top) / (ticks[-1] - ticks[0])

        def get_y(value):
            return bottom - (value - ticks[0]) * scale
        for tick, label in zip(ticks, labels, strict=True):
            self._add_rect(left, get_y(tick) - 0.25, self.width - left, 0.5, GRID)
            self._add_text(left - 6, get_y(tick) + self.size * 0.35, label, align='right')
        centers = [left + band * (index + 0.5) for index in range(len(self.data.names))]
        if self.element['kind'] == 'bar':
            self._draw_bars(centers, band, get_y, is_horizontal=False)
        else:
            self._draw_lines(centers, band, get_y)
        self._add_rect(left, get_y(0) - 0.375, self.width - left, 0.75, BASELINE)
        for index in range(0, len(centers), step):
            for number, text in enumerate(lines[index]):
                half = self._measure(text) / 2
                x = min(max(centers[index], half), self.width - half)
                self._add_text(x, bottom + 3 + self.size * ASCENT + number * self.line_height, text, align='center')

    def _make_labels(self, band):
        """ Return the lines of the name of each category, and every how many of them there is one. """
        names = self.data.names
        widest = max(map(self._measure, names))
        if widest <= band - 4:
            return [[name] for name in names], 1
        if band >= self.size * 4:
            return [self._split_label(name, band - 2) for name in names], 1
        limit = min(widest, 90)
        return [[fit_text(name, self.font, self.size, limit)] for name in names], math.ceil((limit + 6) / band)

    def _split_label(self, name, width):
        """ Return a name in one or two lines. The words are cut, but not split: the rest of one is hard to read. """
        first, *words = name.split() or ['']
        while words and self._measure(f'{first} {words[0]}') <= width:
            first = f'{first} {words.pop(0)}'
        return [fit_text(line, self.font, self.size, width) for line in (first, ' '.join(words)) if line]

    def _draw_horizontal(self, top, ticks, labels):
        names = [fit_text(name, self.font, self.size, self.width * 0.35) for name in self.data.names]
        left = max(map(self._measure, names)) + 6
        bottom = self.height - self.line_height - 3
        right = self.width - self._measure(labels[-1]) / 2
        if self.element['show_values']:
            # Room for the ones at the tip of the longest bars
            right = self.width - min(max(
                self._measure(self.data.format(value)) for _name, values, _color in self.data.series for value in values if value is not None
            ) + 6, self.width * 0.25)
        if bottom - top < 10 or right - left < 10:
            raise ChartError(self.env._("The chart is too small."))
        scale = (right - left) / (ticks[-1] - ticks[0])

        def get_x(value):
            return left + (value - ticks[0]) * scale
        end = -math.inf
        for tick, label in zip(ticks, labels, strict=True):
            self._add_rect(get_x(tick) - 0.25, top, 0.5, bottom - top, GRID)
            if get_x(tick) - self._measure(label) / 2 > end + 4:
                self._add_text(get_x(tick), bottom + 3 + self.size * ASCENT, label, align='center')
                end = get_x(tick) + self._measure(label) / 2
        band = (bottom - top) / len(names)
        centers = [top + band * (index + 0.5) for index in range(len(names))]
        self._draw_bars(centers, band, get_x, is_horizontal=True)
        self._add_rect(get_x(0) - 0.375, top, 0.75, bottom - top, BASELINE)
        for index in range(0, len(names), math.ceil(self.line_height / band)):
            self._add_text(left - 6, centers[index] + self.size * 0.35, names[index], align='right')

    def _draw_bars(self, centers, band, get_position, is_horizontal):
        series = self.data.series
        count = 1 if self.stacked else len(series)
        gap = GAP if band * 0.8 / count > 3 * GAP else 0
        thickness = min((band * 0.8 - gap * (count - 1)) / count, MAX_BAR)
        for index, center in enumerate(centers):
            start = center - (thickness * count + gap * (count - 1)) / 2
            stacks = {True: 0, False: 0}
            for number, (_name, values, color) in enumerate(series):
                value = values[index]
                if not value:
                    if value == 0 and not self.stacked:
                        self._draw_value(value, start + number * (thickness + gap) + thickness / 2, get_position(0), thickness + gap, is_horizontal)
                    continue
                side = start if self.stacked else start + number * (thickness + gap)
                base = stacks[value > 0] if self.stacked else 0
                stacks[value > 0] = base + value
                begin, end = get_position(base), get_position(base + value)
                is_last = not self.stacked or not any(
                    (other[1][index] or 0) * value > 0 for other in series[number + 1:]
                )
                if base and abs(end - begin) > 2 * GAP:
                    begin += math.copysign(GAP, end - begin)
                self._add_path(
                    [_make_bar(side, thickness, begin, end, is_last, is_horizontal)],
                    OTHERS_COLOR if index == self.data.others and len(series) == 1 else color,
                )
                if not self.stacked:
                    self._draw_value(value, side + thickness / 2, end, band / count, is_horizontal)
            if self.stacked and any(values[index] for _name, values, _color in series):
                total = sum(values[index] or 0 for _name, values, _color in series)
                self._draw_value(total, center, get_position(stacks[True] or stacks[False]), band, is_horizontal)

    def _draw_value(self, value, center, end, room, is_horizontal):
        """ Write a value next to its mark, if it fits. """
        if not self.element['show_values']:
            return
        text = self.data.format(value)
        color = self.element['style']['color']
        if is_horizontal:
            if room >= self.size * 0.9:
                x = end - 3 - self._measure(text) if value < 0 else min(end + 3, self.width - self._measure(text))
                self._add_text(x, center + self.size * 0.35, text, color)
        elif self._measure(text) <= room - 2:
            self._add_text(center, end + self.size if value < 0 else end - 3, text, color, align='center')

    def _draw_lines(self, centers, band, get_y):
        totals = [0] * len(centers)
        layers = []
        for name, values, color in self.data.series:
            if self.stacked:
                base = list(totals)
                totals = [total + (value or 0) for total, value in zip(totals, values, strict=True)]
                layers.append((name, totals, base, color, values))
            else:
                layers.append((name, values, [0] * len(centers), color, values))
        if self.element['kind'] == 'area':
            # The lines and the other areas are seen over the ones that are drawn first
            for _name, tops, bases, color, _values in layers:
                for run in _get_runs(tops):
                    self._add_path([[
                        *((centers[index], get_y(tops[index])) for index in run),
                        *((centers[index], get_y(bases[index])) for index in reversed(run)),
                    ]], _lighten(color, 0.55 if self.stacked else 0.8))
        for _name, tops, _bases, color, values in layers:
            runs = _get_runs(tops)
            if lines := [[(centers[index], get_y(tops[index])) for index in run] for run in runs if len(run) > 1]:
                self._add_path(lines, color, 1.5)
            has_markers = len(centers) <= MAX_MARKERS and self.element['kind'] == 'line'
            for run in runs:
                if has_markers or len(run) == 1:
                    for index in run:
                        self._add_path([make_arc(centers[index], get_y(tops[index]), 3.5, 0, 2 * math.pi)], '#FFFFFF')
                        self._add_path([make_arc(centers[index], get_y(tops[index]), 2.5, 0, 2 * math.pi)], color)
            if len(layers) == 1:
                for index, value in enumerate(values):
                    if value is not None:
                        self._draw_value(abs(value) if value == 0 else value, centers[index], get_y(value) - math.copysign(2, value), band, is_horizontal=False)

    # Pie

    def _draw_pie(self, top):
        slices = [(name, values[0] or 0, color) for name, values, color in self.data.series]
        total = sum(value for _name, value, _color in slices)
        texts = []
        for name, value, _color in slices:
            share = f'{format_number(self.env, value / total * 100, 1)}\N{NO-BREAK SPACE}%'
            texts.append((name, f'{self.data.format(value)} · {share}' if self.element['show_values'] else share))
        swatch = self.size * 0.7
        legend = 0
        if self.element['legend']:
            legend = min(max(self._measure(f'{name}  {text}') for name, text in texts) + swatch + 4, self.width * 0.6)
        diameter = min(self.width - legend - (12 if legend else 0), self.height - top)
        if diameter < 15:
            raise ChartError(self.env._("The chart is too small."))
        radius = diameter / 2 - 1
        x = diameter / 2 if legend else self.width / 2
        y = top + (self.height - top) / 2
        angle = 0
        borders = []
        for _name, value, color in slices:
            if not value:
                continue
            end = angle + value / total * 2 * math.pi
            if value == total:
                self._add_path([make_arc(x, y, radius, 0, 2 * math.pi)], color)
                break
            self._add_path([[(x, y), *make_arc(x, y, radius, angle, end)]], color)
            borders.append([(x, y), *make_arc(x, y, radius, angle, angle)[:1]])
            angle = end
        if borders:
            self._add_path(borders, self.element['style']['background'] or '#FFFFFF', 1)
        if not legend:
            return
        row = min(self.line_height * 1.35, (self.height - top) / len(slices))
        if row < self.size:
            raise ChartError(self.env._("The chart is too small for its legend."))
        first = y - row * len(slices) / 2
        left = diameter + 12
        right = min(left + legend, self.width)
        for number, ((name, _value, color), (_name, text)) in enumerate(zip(slices, texts, strict=True)):
            baseline = first + row * (number + 0.5) + self.size * 0.35
            self._add_rect(left, first + row * (number + 0.5) - swatch / 2, swatch, swatch, color)
            name = fit_text(name, self.font, self.size, max(right - left - swatch - 8 - self._measure(text), self.size))  # noqa: PLW2901
            self._add_text(left + swatch + 4, baseline, name)
            self._add_text(right, baseline, text, self.element['style']['color'], align='right')


def _make_bar(side, thickness, begin, end, is_rounded, is_horizontal):
    """ Return the outline of a bar, with its end rounded and its base straight. """
    radius = min(2.5, thickness / 2, abs(end - begin)) if is_rounded else 0
    inner = end - math.copysign(radius, end - begin)
    points = [(side, begin)]
    if radius:
        for step in range(5):
            angle = math.pi / 2 * step / 4
            points.append((side + radius * (1 - math.cos(angle)), inner + (end - inner) * math.sin(angle)))
        for step in range(5):
            angle = math.pi / 2 * (1 - step / 4)
            points.append((side + thickness - radius * (1 - math.cos(angle)), inner + (end - inner) * math.sin(angle)))
    else:
        points += [(side, end), (side + thickness, end)]
    points.append((side + thickness, begin))
    return [(y, x) for x, y in points] if is_horizontal else points


def _get_runs(values):
    """ Return the positions of the consecutive values, that are joined by a line. """
    runs = [[]]
    for index, value in enumerate(values):
        if value is None:
            runs.append([])
        else:
            runs[-1].append(index)
    return [run for run in runs if run]


def _lighten(color, amount):
    """ Return a color mixed with white. """
    channels = (int(color[position:position + 2], 16) for position in (1, 3, 5))
    return '#' + ''.join(f'{round(channel + (255 - channel) * amount):02X}' for channel in channels)
