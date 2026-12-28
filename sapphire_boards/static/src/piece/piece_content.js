// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { formatValue } from "../core/formats";
import { Chart } from "./chart";

/** The data of a piece, or why there are none. Shared by the board and the preview. */
export class PieceContent extends Component {
    static template = "sapphire_boards.PieceContent";
    static components = { Chart };

    props = useProps({
        type: t.string(),
        title: t.string(),
        data: t.object().optional(),
        colors: t.object(),
    });

    formatValue(value, options) {
        return formatValue(value, this.props.data, options);
    }

    isEmpty() {
        const { type, data } = this.props;
        return type !== "kpi" && !data.rows.length;
    }
}
