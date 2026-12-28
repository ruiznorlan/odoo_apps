// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { isSameGroup, pieceTypes } from "../piece_types";

export class Rows extends Component {
    static template = "sapphire_boards.Rows";

    props = useProps({ data: t.object(), selected: t.object().optional(), onSelect: t.function().optional() });

    formatValue(value) {
        return formatValue(value, this.props.data);
    }

    isSelected(row) {
        return isSameGroup(this.props.selected, row);
    }
}

pieceTypes.add("table", { label: _t("Table"), component: Rows, size: { w: 8, h: 15 }, source: "rows", options: ["unit"] }, { sequence: 120 });
