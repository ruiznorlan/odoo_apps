// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getOpacity, getTooltip, getValueAxis } from "./common";

function getMeasureAxis(data, colors, name) {
    return {
        ...getValueAxis(data, colors),
        name,
        nameLocation: "middle",
        nameTextStyle: { color: colors.muted },
        nameGap: 8,
        // The width of the figures is not known: the name steps back as much as they need
        nameMoveOverlap: true,
    };
}

pieceTypes.add(
    "scatter",
    {
        label: _t("Scatter"),
        icon: "apps",
        size: { w: 12, h: 15 },
        source: "rows",
        needs: "measure2",
        options: ["color", "labels", "unit"],
        getOptions(data, { colors, color, hasLabels, selected }) {
            // The unit that the user wrote is only the one of the first measure
            const data2 = { type: data.type2, currency_id: data.currency_id };
            return {
                // Room for the names of the axes, that containLabel leaves out
                grid: { left: 24, right: 32, top: hasLabels ? 24 : 12, bottom: 24, containLabel: true },
                xAxis: getMeasureAxis(data, colors, data.measure_label),
                yAxis: getMeasureAxis(data2, colors, data.measure_label2),
                series: [
                    {
                        type: "scatter",
                        symbolSize: 12,
                        data: data.rows.map((row) => ({
                            value: [row.value, row.value2],
                            row,
                            itemStyle: {
                                color,
                                borderColor: colors.card,
                                borderWidth: 2,
                                opacity: 0.75 * getOpacity(row, selected),
                            },
                        })),
                        label: { show: hasLabels, position: "top", color: colors.text, formatter: ({ data: { row } }) => row.label },
                        labelLayout: { hideOverlap: true },
                        tooltip: {
                            formatter: ({ data: { row } }) =>
                                getTooltip(
                                    `${row.label}. ${data.measure_label}: ${formatValue(row.value, data)}. ` +
                                        `${data.measure_label2}: ${formatValue(row.value2, data2)}`
                                ),
                        },
                    },
                ],
            };
        },
    },
    { sequence: 80 }
);
