// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { addUp, getOpacity, getTooltip, TOLERANCE } from "./common";

const MAX_SLICES = 5;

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

/** Also for the pies, that only differ in the hole. */
export function getSliceOptions(data, { colors, hasLabels, selected }, hole) {
    const { slices, others } = getSlices(data);
    const labels = slices.map((row) => row.label);
    // By position, as two groups can have the same name
    const items = slices.map((row, index) => ({
        name: String(index),
        value: row.value,
        row,
        itemStyle: { color: colors.series[index], opacity: getOpacity(row, selected) },
    }));
    if (others > TOLERANCE) {
        items.push({ name: String(items.length), value: others, itemStyle: { color: colors.other } });
        labels.push(_t("Others"));
    }
    const total = addUp(items) || 1;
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
                // The values are written around
                radius: hasLabels ? [`${hole * 0.7}%`, "52%"] : [`${hole}%`, "74%"],
                center: ["50%", "44%"],
                itemStyle: { borderColor: colors.card, borderWidth: 2 },
                label: {
                    show: hasLabels,
                    color: colors.text,
                    overflow: "none",
                    formatter: ({ value }) => formatValue(value, data, { short: true }),
                },
                labelLine: { show: hasLabels, length: 6, length2: 6 },
                data: items,
                tooltip: { formatter: ({ dataIndex, value }) => getTooltip(`${getShare(dataIndex)}: ${formatValue(value, data)}`) },
            },
        ],
    };
}

/** What the types that show the shares of a total have in common. */
export const SHARES = {
    size: { w: 8, h: 15 },
    source: "rows",
    options: ["labels", "unit"],
    isOffered: (group) => group.type !== "date",
    isEmpty: (data) => !data.rows.some((row) => row.value),
    getProblem: (data) =>
        !canBeSliced(data) && _t("Some values are negative, and this chart cannot show them. Choose bars or a table."),
    // The rest is one more slice
    getNote: () => "",
};

pieceTypes.add(
    "donut",
    { ...SHARES, label: _t("Donut"), icon: "pie_chart", getOptions: (data, context) => getSliceOptions(data, context, 46) },
    { sequence: 60 }
);
