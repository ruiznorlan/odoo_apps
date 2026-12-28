// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getCategoryAxis, getOpacity, getScale, getSide, getTooltip, getValueColor, hideIfWider } from "./common";

const MAX_GROUPS = 15;
const MAX_DATES = 60;
const CELL_HEIGHT = 24;

pieceTypes.add(
    "heatmap",
    {
        label: _t("Heat map"),
        icon: "view_module",
        size: { w: 12, h: 15 },
        source: "rows",
        needs: "groupby2",
        hasLimit: false,
        options: ["color", "labels", "unit"],
        getMinHeight: (data) => getSide(data, "2", MAX_GROUPS, MAX_DATES).groups.length * CELL_HEIGHT + 60,
        getOptions(data, context) {
            const { colors, hasLabels, selected } = context;
            const columns = getSide(data, "", MAX_GROUPS, MAX_DATES).groups;
            const lines = getSide(data, "2", MAX_GROUPS, MAX_DATES).groups;
            const places = [columns, lines].map((groups) => new Map(groups.map(({ key }, index) => [key, index])));
            const rows = data.rows.filter((row) => places[0].has(row.key) && places[1].has(row.key2));
            const scale = getScale(rows, data, context);
            return {
                grid: { left: 8, right: 84, top: 4, bottom: 4, containLabel: true },
                xAxis: getCategoryAxis(
                    columns.map(({ label }) => label),
                    colors
                ),
                yAxis: {
                    ...getCategoryAxis(
                        lines.map(({ label }) => label),
                        colors
                    ),
                    inverse: true,
                    axisLabel: { color: colors.muted, width: 130, overflow: "truncate", interval: 0 },
                },
                visualMap: scale.getOptions({ right: 0, top: "middle" }),
                series: [
                    {
                        type: "heatmap",
                        data: rows.map((row) => ({
                            value: [places[0].get(row.key), places[1].get(row.key2), row.value],
                            row,
                            itemStyle: { opacity: getOpacity(row, selected) },
                            label: { color: getValueColor(row, scale, context) },
                        })),
                        itemStyle: { borderColor: colors.card, borderWidth: 2, borderRadius: 3 },
                        label: { show: hasLabels, formatter: ({ data: item }) => formatValue(item.row.value, data, { short: true }) },
                        labelLayout: hideIfWider,
                        tooltip: {
                            formatter: ({ data: { row } }) => getTooltip(`${row.label}, ${row.label2}: ${formatValue(row.value, data)}`),
                        },
                    },
                ],
            };
        },
        getNote(data) {
            const isWhole = !data.truncated && ["", "2"].every((side) => getSide(data, side, MAX_GROUPS, MAX_DATES).isWhole);
            return isWhole ? "" : _t("Only the biggest groups are shown.");
        },
    },
    { sequence: 90 }
);
