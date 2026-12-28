// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../core/formats";

const MAX_SLICES = 5;
const BAR_HEIGHT = 24;

/** The bars keep a readable size: with many of them, the piece scrolls. */
export function getMinHeight(type, data) {
    return type === "bar" ? data.rows.length * BAR_HEIGHT : 0;
}

function addUp(rows) {
    return rows.reduce((total, row) => total + row.value, 0);
}

// Adding up decimals leaves a tiny remainder
const TOLERANCE = 0.01;

/** A slice cannot be negative, nor can the rest that is not among the rows. */
export function canBeSliced({ rows, total }) {
    return rows.every((row) => row.value >= 0) && total - addUp(rows) > -TOLERANCE;
}

/** The biggest groups, and the rest of the total: more slices cannot be told apart. */
export function getSlices({ rows, total, truncated }) {
    const sorted = rows.filter((row) => row.value > 0).sort((a, b) => b.value - a.value);
    const isWhole = !truncated && sorted.length <= MAX_SLICES;
    const slices = isWhole ? sorted : sorted.slice(0, MAX_SLICES - 1);
    return { slices, others: isWhole ? 0 : total - addUp(slices) };
}

/** The groups that are not the chosen one, if there is one, step back. */
function getOpacity(row, selected) {
    return !selected || selected.key === row.key ? 1 : 0.3;
}

function getBarOptions(data, colors, categoryAxis, valueAxis, selected) {
    return {
        grid: { left: 8, right: 64, top: 4, bottom: 4, containLabel: true },
        yAxis: {
            ...categoryAxis,
            inverse: true,
            axisLine: { show: false },
            axisLabel: {
                color: colors.muted,
                width: 130,
                overflow: "truncate",
                interval: 0,
            },
        },
        xAxis: { ...valueAxis, show: false },
        series: [
            {
                type: "bar",
                barMaxWidth: 18,
                color: colors.series[0],
                data: data.rows.map((row) => ({
                    value: row.value,
                    itemStyle: { borderRadius: 4, opacity: getOpacity(row, selected) },
                })),
                label: {
                    show: true,
                    position: "right",
                    color: colors.text,
                    formatter: ({ value }) => formatValue(value, data, { short: true }),
                },
            },
        ],
    };
}

function getLineOptions(data, colors, categoryAxis, valueAxis, selected) {
    const previous = data.previous && {
        type: "line",
        name: data.previous_label,
        color: colors.other,
        lineStyle: { width: 2 },
        symbol: "none",
        data: data.previous,
    };
    return {
        grid: { left: 8, right: 16, top: previous ? 34 : 12, bottom: 4, containLabel: true },
        legend: { show: Boolean(previous), top: 0, itemWidth: 16, selectedMode: false, textStyle: { color: colors.muted } },
        xAxis: categoryAxis,
        yAxis: valueAxis,
        series: [
            {
                type: "line",
                name: previous ? _t("This period") : undefined,
                color: colors.series[0],
                lineStyle: { width: 2.5 },
                areaStyle: { opacity: 0.1 },
                symbolSize: 7,
                showSymbol: data.rows.length <= 40 || Boolean(selected),
                data: data.rows.map((row) => ({ value: row.value, itemStyle: { opacity: getOpacity(row, selected) } })),
            },
            ...(previous ? [previous] : []),
        ],
    };
}

function getPieOptions(data, colors, categoryAxis, valueAxis, selected) {
    const { slices, others } = getSlices(data);
    const labels = slices.map((row) => row.label);
    // By position, as two groups can have the same name
    const items = slices.map((row, index) => ({
        name: String(index),
        value: row.value,
        row: data.rows.indexOf(row),
        itemStyle: { color: colors.series[index], opacity: getOpacity(row, selected) },
    }));
    if (others > TOLERANCE) {
        items.push({ name: String(items.length), value: others, itemStyle: { color: colors.other } });
        labels.push(_t("Others"));
    }
    const total = items.reduce((sum, item) => sum + item.value, 0) || 1;
    const getShare = (index) => `${labels[index]} ${Math.round((items[index].value / total) * 100)} %`;
    return {
        legend: {
            type: "scroll",
            bottom: 0,
            selectedMode: false,
            itemWidth: 12,
            itemHeight: 12,
            textStyle: { color: colors.text },
            formatter: (name) => getShare(Number(name)),
        },
        series: [
            {
                type: "pie",
                radius: ["46%", "74%"],
                center: ["50%", "44%"],
                itemStyle: { borderColor: colors.card, borderWidth: 2 },
                label: { show: false },
                data: items,
                tooltip: {
                    formatter: ({ dataIndex, value }) => {
                        const el = document.createElement("div");
                        el.textContent = `${getShare(dataIndex)}: ${formatValue(value, data)}`;
                        return el;
                    },
                },
            },
        ],
    };
}

/** Return the options of ECharts for the data of a piece. */
export function getChartOptions(type, data, colors, fontFamily, selected) {
    const axisLine = { lineStyle: { color: colors.line } };
    const categoryAxis = {
        type: "category",
        data: data.rows.map((row) => row.label),
        axisTick: { show: false },
        axisLine,
        axisLabel: { color: colors.muted, hideOverlap: true },
    };
    const valueAxis = {
        type: "value",
        splitNumber: 3,
        splitLine: axisLine,
        axisLabel: { color: colors.muted, formatter: (value) => formatValue(value, data, { short: true }) },
    };
    const getOptions = { bar: getBarOptions, line: getLineOptions, pie: getPieOptions }[type];
    return {
        // ECharts measures the texts by itself: "inherit" gives it wrong widths
        textStyle: { fontFamily },
        animationDuration: 300,
        tooltip: {
            trigger: type === "line" ? "axis" : "item",
            confine: true,
            backgroundColor: colors.card,
            borderColor: colors.line,
            textStyle: { color: colors.text },
            valueFormatter: (value) => formatValue(value, data),
        },
        ...getOptions(data, colors, categoryAxis, valueAxis, selected),
    };
}
