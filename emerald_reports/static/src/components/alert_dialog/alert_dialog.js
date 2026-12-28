// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { FIELD_WIDTHS } from "../../core/report_design";
import { useFieldChooser } from "../column_popover/column_popover";
import { FormulaDialog } from "../formula_dialog/formula_dialog";

/** Writes an alert: the records that it looks for and the message that it shows. */
export class AlertDialog extends Component {
    static template = "emerald_reports.AlertDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        design: t.object(),
        reportId: t.number(),
        resModel: t.string(),
        columns: t.array().optional(),
        alert: t.object().optional(),
        onSave: t.function(),
    });
    messageRef = signal.ref();

    setup() {
        this.dialog = useService("dialog");
        this.chooseField = useFieldChooser(() => this.props);
        const { name = "", condition = "", message = "" } = this.props.alert || {};
        this.state = proxy({ name, condition, message, error: "" });
    }

    onEditCondition() {
        const { columns, design, reportId, resModel } = this.props;
        this.dialog.add(FormulaDialog, {
            design,
            reportId,
            resModel,
            columns,
            condition: "alert",
            title: _t("Records that the alert looks for"),
            hint: _t("It must give true or false, as in {field} > 100."),
            text: this.state.condition,
            onSave: ({ text }) => (this.state.condition = text),
        });
    }

    onClickInsertField(ev) {
        const { selectionStart: start, selectionEnd: end } = this.messageRef();
        this.chooseField(
            ev.currentTarget,
            (path) => (this.state.message = `${this.state.message.slice(0, start)}{${path}}${this.state.message.slice(end)}`),
            { filter: ({ type }) => type in FIELD_WIDTHS && type !== "binary" }
        );
    }

    onClickSave() {
        const [name, condition, message] = ["name", "condition", "message"].map((key) => this.state[key].trim());
        if (!name || !condition || !message) {
            this.state.error = _t("Write the name, the condition and the message.");
            return;
        }
        this.props.onSave({ name, condition, message });
        this.props.close();
    }
}
