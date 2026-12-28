// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { toLiteral } from "../../core/formula_functions";
import { DATE_TYPES, FIELD_WIDTHS, NUMERIC_TYPES } from "../../core/report_design";
import { useFieldChooser } from "../column_popover/column_popover";

const MAX_RULES = 10;

/** Writes the conditions of an object from a list of rules, without knowing the formulas. */
export class HighlightDialog extends Component {
    static template = "emerald_reports.HighlightDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
        field: t.string().optional(),
        onSave: t.function(),
    });
    maxRules = MAX_RULES;

    setup() {
        this.fieldService = useService("field");
        this.chooseField = useFieldChooser(() => this.props);
        this.state = proxy({ rules: [], error: "" });
        this.addRule(this.props.field);
    }

    get design() {
        return this.props.design;
    }

    getType({ field }) {
        return this.design.fieldTypes[field];
    }

    getLabel({ field }) {
        return this.design.fieldLabels[field] || field || _t("Choose a field");
    }

    getOperators(rule) {
        const type = this.getType(rule);
        const equality = [
            ["=", _t("is")],
            ["<>", _t("is not")],
        ];
        const empty = [["empty", _t("is empty")]];
        if (type === "boolean") {
            return equality;
        }
        if (NUMERIC_TYPES.includes(type) || DATE_TYPES.includes(type)) {
            return [
                [">", _t("greater than")],
                [">=", _t("greater than or equal to")],
                ["<", _t("less than")],
                ["<=", _t("less than or equal to")],
                ...equality,
                ...empty,
            ];
        }
        return [...equality, ["contains", _t("contains")], ...empty];
    }

    getInputType(rule) {
        const type = this.getType(rule);
        return NUMERIC_TYPES.includes(type) ? "number" : DATE_TYPES.includes(type) ? "date" : "text";
    }

    addRule(field = this.state.rules.at(-1)?.field) {
        const rule = { field, value: "", color: "#C00000", background: null, bold: false };
        rule.operator = this.getOperators(rule)[0][0];
        if (this.getType(rule) === "boolean") {
            rule.value = "true";
        }
        this.state.rules.push(rule);
    }

    onClickField(ev, rule) {
        this.chooseField(ev.currentTarget, (path) => this.setField(rule, path), {
            filter: ({ type }) => type in FIELD_WIDTHS && type !== "binary",
        });
    }

    async setField(rule, path) {
        if (!this.props.columns) {
            await this.design.loadField(this.fieldService, this.props.resModel, path);
        }
        rule.field = path;
        rule.operator = this.getOperators(rule)[0][0];
        rule.value = this.getType(rule) === "boolean" ? "true" : "";
    }

    getCondition(rule) {
        if (!rule.field) {
            return null;
        }
        if (rule.operator === "empty") {
            return `IsNull({${rule.field}})`;
        }
        const literal = toLiteral(rule.value, this.getType(rule));
        if (literal === null) {
            return null;
        }
        return rule.operator === "contains"
            ? `Contains({${rule.field}}, ${literal})`
            : `{${rule.field}} ${rule.operator} ${literal}`;
    }

    /** The first rule that is met decides, as in the formulas. */
    onClickSave() {
        const rules = this.state.rules.map((rule) => ({ ...rule, condition: this.getCondition(rule) }));
        if (rules.some(({ condition }) => !condition)) {
            this.state.error = _t("Complete the field and the value of each rule.");
            return;
        }
        const conditions = {};
        for (const name of ["color", "background"]) {
            if (rules.some((rule) => rule[name])) {
                conditions[name] = rules
                    .map((rule) => `If ${rule.condition} Then "${(rule[name] || "").toUpperCase()}"`)
                    .join("\nElse ");
            }
        }
        if (rules.some(({ bold }) => bold)) {
            conditions.bold = rules
                .map(({ condition, bold }) => `If ${condition} Then ${bold ? "true" : "Null"}`)
                .join("\nElse ");
        }
        this.props.onSave(conditions);
        this.props.close();
    }
}
