// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getOpacity, getSide, getTooltip, hasNegatives } from "./common";

const MAX_GROUPS = 8;

function getLinks(data) {
    const sides = ["", "2"].map((side) => getSide(data, side, MAX_GROUPS));
    const [from, to] = sides.map(({ groups }) => new Set(groups.map(({ key }) => key)));
    const rows = data.rows.filter((row) => row.value > 0 && from.has(row.key) && to.has(row.key2));
    return { sides, rows, isWhole: !data.truncated && sides.every(({ isWhole }) => isWhole) };
}

pieceTypes.add(
    "sankey",
    {
        label: _t("Flow"),
        icon: "account_tree",
        size: { w: 12, h: 17 },
        source: "rows",
        needs: "groupby2",
        hasLimit: false,
        options: ["color", "unit"],
        isEmpty: (data) => !data.rows.some((row) => row.value),
        getProblem: (data) =>
            hasNegatives(data.rows) && _t("Some values are negative, and this chart cannot show them. Choose bars or a table."),
        getOptions(data, { colors, color, selected }) {
            const { sides, rows, isWhole } = getLinks(data);
            // The same group can be on both sides: each one has its own name
            const labels = {};
            const nodes = sides.flatMap(({ groups }, side) =>
                groups.map(({ key, label }) => {
                    const name = `${side}:${key}`;
                    labels[name] = label;
                    return {
                        name,
                        itemStyle: { color: side ? colors.muted : color, borderWidth: 0 },
                        label: { position: side ? "left" : "right" },
                    };
                })
            );
            const used = new Set(rows.flatMap((row) => [`0:${row.key}`, `1:${row.key2}`]));
            return {
                series: [
                    {
                        type: "sankey",
                        left: 4,
                        right: 4,
                        top: 8,
                        bottom: 8,
                        nodeWidth: 12,
                        nodeGap: 10,
                        draggable: false,
                        data: nodes.filter(({ name }) => used.has(name)),
                        links: rows.map((row) => ({
                            source: `0:${row.key}`,
                            target: `1:${row.key2}`,
                            value: row.value,
                            row,
                            lineStyle: { color, opacity: 0.3 * getOpacity(row, selected) },
                        })),
                        lineStyle: { curveness: 0.5 },
                        label: { color: colors.text, width: 150, overflow: "truncate", formatter: ({ name }) => labels[name] },
                        tooltip: {
                            formatter: ({ dataType, data: item, name, value }) =>
                                getTooltip(
                                    dataType === "edge"
                                        ? `${item.row.label} → ${item.row.label2}: ${formatValue(value, data)}`
                                        : // The sum of what is drawn is not the total of the group
                                          isWhole ? `${labels[name]}: ${formatValue(value, data)}` : labels[name]
                                ),
                        },
                    },
                ],
            };
        },
        getNote: (data) => (getLinks(data).isWhole ? "" : _t("Only the biggest groups are shown.")),
    },
    { sequence: 100 }
);
