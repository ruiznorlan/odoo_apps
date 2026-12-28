// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getOpacity, getTooltip, hasNegatives } from "./common";
import { SHARES } from "./donut";

pieceTypes.add(
    "funnel",
    {
        ...SHARES,
        label: _t("Funnel"),
        icon: "filter_alt",
        options: ["color", "unit"],
        getProblem: (data) =>
            hasNegatives(data.rows) && _t("Some values are negative, and this chart cannot show them. Choose bars or a table."),
        // There is no slice for the rest: the usual note says what is left out
        getNote: undefined,
        getOptions: (data, { colors, color, selected }) => ({
            series: [
                {
                    type: "funnel",
                    // The order of the server, that can be the one of some stages
                    sort: "none",
                    gap: 2,
                    left: 8,
                    width: "45%",
                    top: 8,
                    bottom: 8,
                    minSize: "2%",
                    max: Math.max(1, ...data.rows.map((row) => row.value)),
                    label: {
                        show: true,
                        position: "right",
                        color: colors.text,
                        width: 110,
                        overflow: "truncate",
                        formatter: ({ data: { row } }) => `${row.label}\n${formatValue(row.value, data, { short: true })}`,
                    },
                    labelLine: { lineStyle: { color: colors.line } },
                    // By position, as two groups can have the same name
                    data: data.rows.map((row, index) => ({
                        name: String(index),
                        value: row.value,
                        row,
                        itemStyle: { color, borderWidth: 0, opacity: getOpacity(row, selected) },
                    })),
                    tooltip: {
                        formatter: ({ data: { row } }) => getTooltip(`${row.label}: ${formatValue(row.value, data)}`),
                    },
                },
            ],
        }),
    },
    { sequence: 75 }
);
