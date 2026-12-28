// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onMounted, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { FORMULA_FUNCTIONS } from "../../core/formula_functions";
import { FIELD_WIDTHS, toFormulaName } from "../../core/report_design";
import { useFieldChooser } from "../column_popover/column_popover";

const TYPE_LABELS = {
    float: _t("a number"),
    monetary: _t("an amount"),
    char: _t("a text"),
    date: _t("a date"),
    datetime: _t("a date and time"),
    boolean: _t("true or false"),
};

/** Writes a formula of the report, or the condition of a property. */
export class FormulaDialog extends Component {
    static template = "emerald_reports.FormulaDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        design: t.object(),
        reportId: t.number(),
        resModel: t.string(),
        columns: t.array().optional(),
        title: t.string(),
        text: t.string().optional(""),
        /** Name of the formula, empty for a new one */
        name: t.string().optional(),
        /** Property that changes, instead of a name */
        condition: t.string().optional(),
        hint: t.string().optional(),
        onSave: t.function(),
    });
    textRef = signal.ref();
    functions = FORMULA_FUNCTIONS;

    setup() {
        this.orm = useService("orm");
        this.chooseField = useFieldChooser(() => this.props);
        this.state = proxy({
            name: this.props.name || "",
            text: this.props.text,
            error: "",
            result: "",
            isChecking: false,
        });
        onMounted(() => {
            if (this.props.name || this.props.condition) {
                this.textRef().focus();
            }
        });
    }

    get otherFormulas() {
        return this.props.design.state.definition.formulas.filter(
            ({ name }) => name !== this.props.name
        );
    }

    get references() {
        // A running total is calculated record by record, before the other ones
        return this.props.design.getReferences({
            formula: this.props.name,
            withTotals: this.props.condition !== "running",
        });
    }

    onInput(ev) {
        this.state.text = ev.target.value;
        this.state.error = this.state.result = "";
    }

    onNameChange(ev) {
        ev.target.value = this.state.name = toFormulaName(ev.target.value);
    }

    /** Insert at the cursor. The first … is replaced by the selected text, or selected. */
    insert(content) {
        const textarea = this.textRef();
        const { selectionStart: start, selectionEnd: end, value } = textarea;
        const selected = value.slice(start, end);
        if (selected) {
            content = content.replace("…", () => selected);
        }
        this.state.text = value.slice(0, start) + content + value.slice(end);
        this.state.error = this.state.result = "";
        textarea.value = this.state.text;
        textarea.focus();
        const hole = content.indexOf("…");
        const position = start + (hole < 0 ? content.length : hole);
        textarea.setSelectionRange(position, position + (hole < 0 ? 0 : 1));
    }

    onClickInsertField(ev) {
        this.chooseField(ev.currentTarget, (path) => this.insert(`{${path}}`), {
            filter: ({ type }) => type in FIELD_WIDTHS && type !== "binary",
        });
    }

    onSelect(ev) {
        const { value } = ev.target;
        ev.target.value = "";
        if (value) {
            this.insert(value);
        }
    }

    getNameError() {
        const { name } = this.state;
        if (this.props.condition) {
            return "";
        }
        if (!name) {
            return _t("Write the name of the formula.");
        }
        return this.otherFormulas.some((formula) => formula.name === name)
            ? _t("There is another formula with this name.")
            : "";
    }

    /** Ask the server, that has the language. Return the type of the formula, or null. */
    async check() {
        this.state.error = this.getNameError();
        this.state.result = "";
        if (this.state.error) {
            return null;
        }
        this.state.isChecking = true;
        try {
            const { type, error, position } = await this.orm.call(
                "emerald.report",
                "check_formula",
                [this.props.reportId, JSON.parse(this.props.design.serialize()), this.state.text],
                { name: this.props.name || this.state.name, condition: this.props.condition || false }
            );
            if (error) {
                this.state.error = error;
                // The mistake can also be in another formula
                if (position !== undefined && this.textRef()) {
                    this.textRef().focus();
                    this.textRef().setSelectionRange(position, position + 1);
                }
                return null;
            }
            this.state.result = this.props.condition
                ? _t("The formula is right.")
                : _t("The formula is right. It gives %s.", TYPE_LABELS[type]);
            return type;
        } finally {
            this.state.isChecking = false;
        }
    }

    async onClickSave() {
        const type = await this.check();
        if (type) {
            this.props.onSave({ name: this.state.name, text: this.state.text, type });
            this.props.close();
        }
    }
}
