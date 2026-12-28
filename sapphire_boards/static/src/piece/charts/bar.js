// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getCategoryAxis, getOpacity, getValueAxis } from "./common";

const BAR_HEIGHT = 24;

pieceTypes.add(
    "bar",
    {
        label: _t("Bars"),
        icon: "bar_chart",
        size: { w: 12, h: 15 },
        source: "rows",
        options: ["color", "labels", "unit"],
        hasLabels: true,
        clickAxis: "y",
        /** The bars keep a readable size: with many of them, the piece scrolls. */
        getMinHeight: (data) => data.rows.length * BAR_HEIGHT,
        getOptions(data, { colors, color, hasLabels, selected }) {
            const categoryAxis = getCategoryAxis(
                data.rows.map((row) => row.label),
                colors
            );
            return {
                grid: { left: 8, right: hasLabels ? 64 : 16, top: 4, bottom: 4, containLabel: true },
                yAxis: {
                    ...categoryAxis,
                    inverse: true,
                    axisLine: { show: false },
                    axisLabel: { color: colors.muted, width: 130, overflow: "truncate", interval: 0 },
                },
                xAxis: { ...getValueAxis(data, colors), show: !hasLabels },
                series: [
                    {
                        type: "bar",
                        barMaxWidth: 18,
                        color,
                        data: data.rows.map((row) => ({
                            value: row.value,
                            itemStyle: { borderRadius: 4, opacity: getOpacity(row, selected) },
                        })),
                        label: {
                            show: hasLabels,
                            position: "right",
                            color: colors.text,
                            formatter: ({ value }) => formatValue(value, data, { short: true }),
                        },
                    },
                ],
            };
        },
    },
    { sequence: 30 }
);
