// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { ModelFieldSelectorPopover } from "@web/core/model_field_selector/model_field_selector_popover";
import { usePopover } from "@web/core/popover/popover_hook";

/** Lists the columns of a query, to choose one. */
export class ColumnPopover extends Component {
    static template = "emerald_reports.ColumnPopover";

    props = useProps({
        columns: t.array(),
        onSelect: t.function(),
        close: t.function(),
    });

    onClick(column) {
        this.props.onSelect(column.name);
        this.props.close();
    }
}

/**
 * Choose a field of the model or, in the SQL reports, a column of the query.
 *
 * @param {() => { resModel: string, columns?: Object[] }} getSource
 */
export function useFieldChooser(getSource) {
    const fieldPopover = usePopover(ModelFieldSelectorPopover, {
        popoverClass: "o_popover_field_selector",
    });
    const columnPopover = usePopover(ColumnPopover);
    return (target, onSelect, { filter, ...options }) => {
        const { resModel, columns } = getSource();
        if (columns) {
            // Every column can be sorted, as the stored fields
            columnPopover.open(target, {
                columns: columns.filter((column) => filter({ ...column, store: true })),
                onSelect,
            });
            return;
        }
        fieldPopover.open(target, {
            resModel,
            path: "",
            showSearchInput: true,
            filter,
            // Without definition, the user is only looking at the fields of a relation
            update: (path, fieldDef) => fieldDef && onSelect(path),
            ...options,
        });
    };
}
