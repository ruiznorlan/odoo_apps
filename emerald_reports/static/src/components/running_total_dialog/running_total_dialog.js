// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { FIELD_WIDTHS, toFormulaName } from "../../core/report_design";
import { useFieldChooser } from "../column_popover/column_popover";
import { FormulaDialog } from "../formula_dialog/formula_dialog";

/** Edits a total that grows with each record. */
export class RunningTotalDialog extends Component {
    static template = "emerald_reports.RunningTotalDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        design: t.object(),
        reportId: t.number(),
        resModel: t.string(),
        columns: t.array().optional(),
        total: t.object().optional(),
        onSave: t.function(),
    });

    newTitle = _t("New Running Total");
    groupPrefix = _t("In each");

    setup() {
        this.dialog = useService("dialog");
        this.fieldService = useService("field");
        this.chooseField = useFieldChooser(() => this.props);
        this.state = proxy({
            name: "",
            field: "",
            operation: "sum",
            reset: null,
            condition: "",
            error: "",
            ...this.props.total,
        });
    }

    get design() {
        return this.props.design;
    }

    get formulas() {
        return this.design.state.definition.formulas;
    }

    get operations() {
        return this.state.field ? this.design.getOperations(this.state.field) : [];
    }

    getFieldLabel() {
        const { field } = this.state;
        return this.design.fieldLabels[field] || field || _t("Choose a field");
    }

    onClickField(ev) {
        this.chooseField(ev.currentTarget, (path) => this.setField(path), {
            filter: ({ type }) => type in FIELD_WIDTHS && type !== "binary",
        });
    }

    async setField(path) {
        if (!path.startsWith("@") && !this.props.columns) {
            await this.design.loadField(this.fieldService, this.props.resModel, path);
        }
        this.state.field = path;
        if (!this.operations.some(([operation]) => operation === this.state.operation)) {
            this.state.operation = "count";
        }
        if (!this.state.name) {
            this.state.name = toFormulaName(`total_${path.split(".")[0].replace("@", "")}`);
        }
    }

    onSelectFormula(ev) {
        const { value } = ev.target;
        ev.target.value = "";
        if (value) {
            this.setField(value);
        }
    }

    onNameChange(ev) {
        ev.target.value = this.state.name = toFormulaName(ev.target.value);
    }

    onEditCondition() {
        const { columns, design, reportId, resModel } = this.props;
        this.dialog.add(FormulaDialog, {
            design,
            reportId,
            resModel,
            columns,
            condition: "running",
            title: _t("Records to take into account"),
            hint: _t("It must give true or false, as in {field} > 100."),
            text: this.state.condition,
            onSave: ({ text }) => (this.state.condition = text),
        });
    }

    onClickSave() {
        const { name, field, operation, reset, condition } = this.state;
        const names = this.design.state.definition.running_totals
            .map((total) => total.name)
            .filter((other) => other !== this.props.total?.name);
        if (!name || !field) {
            this.state.error = _t("Write the name and choose the field.");
        } else if (names.includes(name)) {
            this.state.error = _t("There is another running total with this name.");
        } else {
            this.props.onSave({ name, field, operation, reset, condition });
            this.props.close();
        }
    }
}
