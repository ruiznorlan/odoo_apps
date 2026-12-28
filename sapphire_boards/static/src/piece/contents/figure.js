// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";

// Only its proportions: it takes the size of its piece
const TREND_WIDTH = 200;
const TREND_HEIGHT = 40;

/** A total, and how much it changed. */
export class Figure extends Component {
    static template = "sapphire_boards.Figure";

    props = useProps({ data: t.object() });
    trendWidth = TREND_WIDTH;
    trendHeight = TREND_HEIGHT;

    formatValue(value, options) {
        return formatValue(value, this.props.data, options);
    }

    /** The points of the small line, from the lowest value to the highest one. Zero is always between them. */
    trendPoints() {
        const { values } = this.props.data.trend;
        const min = Math.min(0, ...values);
        const range = Math.max(0, ...values) - min;
        return values
            .map((value, index) => `${(index / (values.length - 1)) * TREND_WIDTH},${TREND_HEIGHT - ((value - min) / range) * TREND_HEIGHT}`)
            .join(" ");
    }

    /** In percentage. */
    getChange() {
        const { comparable, previous } = this.props.data;
        return previous ? Math.round(((comparable - previous) / Math.abs(previous)) * 100) : null;
    }
}

pieceTypes.add(
    "kpi",
    {
        label: _t("Indicator"),
        icon: "bar_chart",
        component: Figure,
        size: { w: 6, h: 8 },
        source: "total",
        options: ["unit"],
        canCompare: () => true,
    },
    { sequence: 10 }
);
