// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { formatValue } from "../core/formats";
import { Chart } from "./chart";
import { canBeSliced } from "./chart_options";

/** The data of a piece, or why there are none. Shared by the board and the preview. */
export class PieceContent extends Component {
    static template = "sapphire_boards.PieceContent";
    static components = { Chart };

    props = useProps({
        type: t.string(),
        title: t.string(),
        data: t.object().optional(),
        colors: t.object(),
        selected: t.object().optional(),
        onSelect: t.function().optional(),
    });

    formatValue(value, options) {
        return formatValue(value, this.props.data, options);
    }

    /** The type changes before its data arrive: a total has no rows, and the rows have no total */
    isWaiting() {
        const { type, data } = this.props;
        return !data || (data.status === "ok" && (type === "kpi" ? data.total === undefined : !data.rows));
    }

    /** How much a figure changed, in percentage. */
    getChange() {
        const { comparable, previous } = this.props.data;
        return previous ? Math.round(((comparable - previous) / Math.abs(previous)) * 100) : null;
    }

    isEmpty() {
        const { type, data } = this.props;
        return type !== "kpi" && !data.rows.some((row) => type !== "pie" || row.value);
    }

    hasNegativeSlices() {
        const { type, data } = this.props;
        return type === "pie" && !canBeSliced(data);
    }
}
