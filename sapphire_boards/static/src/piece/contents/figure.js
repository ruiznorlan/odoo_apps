// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";

/** A total, and how much it changed. */
export class Figure extends Component {
    static template = "sapphire_boards.Figure";

    props = useProps({ data: t.object() });

    formatValue(value, options) {
        return formatValue(value, this.props.data, options);
    }

    /** In percentage. */
    getChange() {
        const { comparable, previous } = this.props.data;
        return previous ? Math.round(((comparable - previous) / Math.abs(previous)) * 100) : null;
    }
}

pieceTypes.add(
    "kpi",
    { label: _t("Indicator"), component: Figure, size: { w: 6, h: 7 }, source: "total", options: ["unit"], canCompare: () => true },
    { sequence: 10 }
);
