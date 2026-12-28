// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getCategoryAxis, getOpacity, getValueAxis } from "./common";

const MAX_POINTS = 40;

/** Also for the areas, that only differ in how much of the background they fill. */
export function getLineOptions(data, { colors, color, hasLabels, selected }, areaOpacity = 0.1) {
    const previous = data.previous && {
        type: "line",
        name: data.previous_label,
        color: colors.other,
        lineStyle: { width: 2 },
        symbol: "none",
        data: data.previous,
    };
    return {
        tooltip: { trigger: "axis" },
        grid: { left: 8, right: 16, top: previous ? 34 : hasLabels ? 24 : 12, bottom: 4, containLabel: true },
        legend: { show: Boolean(previous), top: 0, itemWidth: 16, selectedMode: false, textStyle: { color: colors.muted } },
        xAxis: getCategoryAxis(
            data.rows.map((row) => row.label),
            colors
        ),
        yAxis: getValueAxis(data, colors),
        series: [
            {
                type: "line",
                name: previous ? _t("This period") : undefined,
                color,
                lineStyle: { width: 2.5 },
                areaStyle: { opacity: areaOpacity },
                symbolSize: 7,
                showSymbol: data.rows.length <= MAX_POINTS || Boolean(selected),
                label: {
                    show: hasLabels,
                    color: colors.text,
                    formatter: ({ value }) => formatValue(value, data, { short: true }),
                },
                labelLayout: { hideOverlap: true },
                data: data.rows.map((row) => ({ value: row.value, itemStyle: { opacity: getOpacity(row, selected) } })),
            },
            ...(previous ? [previous] : []),
        ],
    };
}

pieceTypes.add(
    "line",
    {
        label: _t("Lines"),
        icon: "show_chart",
        size: { w: 12, h: 15 },
        source: "rows",
        options: ["color", "labels", "unit"],
        canCompare: (group) => group?.type === "date",
        clickAxis: "x",
        getOptions: (data, context) => getLineOptions(data, context),
    },
    { sequence: 40 }
);
