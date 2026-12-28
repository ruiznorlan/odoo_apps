// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { formatValue } from "../../core/formats";
import { isSameGroup } from "../piece_types";

// Adding up decimals leaves a tiny remainder
export const TOLERANCE = 0.01;

/**
 * What `getOptions` receives besides the data:
 *
 * @typedef {{ colors: object, color: string, hasLabels: boolean, selected?: object }} ChartContext `color` is the chosen one
 */

export function addUp(rows) {
    return rows.reduce((total, row) => total + row.value, 0);
}

export function hasNegatives(rows) {
    return rows.some((row) => row.value < 0);
}

/** The groups that are not the chosen one, if there is one, step back. */
export function getOpacity(row, selected) {
    return !selected || isSameGroup(selected, row) ? 1 : 0.3;
}

/** The texts come from the users: they are never written as HTML. */
export function getTooltip(text) {
    const el = document.createElement("div");
    el.textContent = text;
    return el;
}

export function getCategoryAxis(labels, colors) {
    return {
        type: "category",
        data: labels,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: colors.line } },
        axisLabel: { color: colors.muted, hideOverlap: true },
    };
}

export function getValueAxis(data, colors) {
    return {
        type: "value",
        splitNumber: 3,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: colors.line } },
        axisLabel: { color: colors.muted, formatter: (value) => formatValue(value, data, { short: true }) },
    };
}

/** What all the charts share. */
export function getBaseOptions(data, colors, fontFamily) {
    return {
        // ECharts measures the texts by itself: "inherit" gives it wrong widths
        textStyle: { fontFamily },
        animationDuration: 300,
        animation: !matchMedia("(prefers-reduced-motion: reduce)").matches,
        tooltip: {
            trigger: "item",
            confine: true,
            backgroundColor: colors.card,
            borderColor: colors.line,
            textStyle: { color: colors.text },
            valueFormatter: (value) => formatValue(value, data),
        },
    };
}

/** The scale of colors of a heat map or of a map, from almost the background to the chosen color. */
export function getScale(rows, data, { colors, color }) {
    const values = rows.map((row) => row.value);
    const min = Math.min(0, ...values);
    const max = Math.max(...values);
    return {
        min,
        // With a single value there would be no scale
        max: max > min ? max : min + 1,
        range: [mixColors(colors.card, color, 0.15), color],
        getColor(value) {
            return mixColors(...this.range, (value - this.min) / (this.max - this.min));
        },
        getOptions(place) {
            return {
                min: this.min,
                max: this.max,
                calculable: false,
                itemWidth: 10,
                itemHeight: 90,
                inRange: { color: this.range },
                textStyle: { color: colors.muted },
                text: [this.max, this.min].map((value) => formatValue(value, data, { short: true })),
                ...place,
            };
        },
    };
}

function readColor(color) {
    return [1, 3, 5].map((start) => parseInt(color.slice(start, start + 2), 16));
}

export function mixColors(from, to, ratio) {
    const [a, b] = [readColor(from), readColor(to)];
    return `#${a.map((part, i) => Math.round(part + (b[i] - part) * ratio).toString(16).padStart(2, "0")).join("")}`;
}

/** The color of the value written on a group of a scale. */
export function getValueColor(row, scale, { colors, selected }) {
    return getOpacity(row, selected) < 1 ? colors.muted : getTextColor(scale.getColor(row.value));
}

/** The values that do not fit in their cell are not written. */
export function hideIfWider({ rect, labelRect }) {
    return labelRect.width > rect.width || labelRect.height > rect.height ? { fontSize: 0 } : {};
}

/** Black or white, the one that is read better on a color. */
function getTextColor(background) {
    const [red, green, blue] = readColor(background).map((part) => {
        const share = part / 255;
        return share <= 0.04045 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.179 ? "#000000" : "#ffffff";
}

/**
 * The groups of one of the two sides of some pairs: the biggest ones, or the last ones by date.
 *
 * @param {"" | "2"} side
 */
export function getSide(data, side, limit, dateLimit = limit) {
    const groups = new Map();
    for (const row of data.rows) {
        const key = row[`key${side}`];
        const group = groups.get(key) || { key, label: row[`label${side}`], value: 0 };
        group.value += row.value;
        groups.set(key, group);
    }
    const all = [...groups.values()];
    if (data[`is_date${side}`]) {
        // Without a date, at the end
        all.sort((a, b) => !a.key - !b.key || (a.key < b.key ? -1 : 1));
        return { groups: all.slice(-dateLimit), isWhole: all.length <= dateLimit };
    }
    all.sort((a, b) => b.value - a.value);
    return { groups: all.slice(0, limit), isWhole: all.length <= limit };
}
