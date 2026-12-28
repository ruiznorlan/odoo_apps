// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { isSameGroup, pieceTypes } from "../piece_types";

/** The data as a table. It is a type of piece, and also what any chart says for who cannot see it. */
export class Rows extends Component {
    static template = "sapphire_boards.Rows";

    props = useProps({ data: t.object(), selected: t.object().optional(), onSelect: t.function().optional() });

    /** The first one with the name of each group, and the last ones with its values. */
    columns() {
        const { data } = this.props;
        const hasPrevious = Boolean(data.previous);
        const columns = [{ label: data.group_label, getText: (row) => row.label }];
        if (data.group_label2) {
            columns.push({ label: data.group_label2, getText: (row) => row.label2 });
        }
        columns.push({
            label: data.measure_label || (hasPrevious ? _t("This period") : _t("Value")),
            isValue: true,
            getText: (row) => formatValue(row.value, data),
        });
        if (data.measure_label2) {
            const data2 = { type: data.type2, currency_id: data.currency_id };
            columns.push({ label: data.measure_label2, isValue: true, getText: (row) => formatValue(row.value2, data2) });
        }
        if (hasPrevious) {
            columns.push({
                label: data.previous_label,
                isValue: true,
                getText: (_row, index) => (data.previous[index] === null ? "" : formatValue(data.previous[index], data)),
            });
        }
        return columns;
    }

    isSelected(row) {
        return isSameGroup(this.props.selected, row);
    }
}

pieceTypes.add("table", { label: _t("Table"), icon: "table_chart", component: Rows, size: { w: 8, h: 15 }, source: "rows", options: ["unit"] }, { sequence: 120 });
