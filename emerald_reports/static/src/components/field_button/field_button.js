// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { FIELD_WIDTHS } from "../../core/report_design";
import { useFieldChooser } from "../column_popover/column_popover";

/** Shows a field or a formula and lets the user choose another one. */
export class FieldButton extends Component {
    static template = "emerald_reports.FieldButton";

    props = useProps({
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
        name: t.string(),
        field: t.string().optional(),
        onSelect: t.function(),
    });

    setup() {
        this.fieldService = useService("field");
        this.chooseField = useFieldChooser(() => this.props);
    }

    get formulas() {
        return this.props.design.state.definition.formulas;
    }

    getLabel() {
        const { design, field } = this.props;
        return field ? design.fieldLabels[field] || field : _t("Choose a field");
    }

    onClick(ev) {
        this.chooseField(ev.currentTarget, (path) => this.select(path), {
            filter: ({ type }) => type in FIELD_WIDTHS && type !== "binary",
        });
    }

    async select(path) {
        const { columns, design, onSelect, resModel } = this.props;
        if (!path.startsWith("@") && !columns) {
            await design.loadField(this.fieldService, resModel, path);
        }
        onSelect(path);
    }

    onSelectFormula(ev) {
        const { value } = ev.target;
        ev.target.value = "";
        if (value) {
            this.select(value);
        }
    }
}
