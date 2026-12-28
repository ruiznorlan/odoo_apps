// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { ModelSelector } from "@web/core/model_selector/model_selector";
import { useService } from "@web/core/utils/hooks";
import {
    getRuleOperators,
    PARAMETER_TYPES,
    parseValue,
    RELATIVE_DATES,
    RULE_OPERATORS,
    TYPES_BY_FIELD,
} from "../../core/parameters";
import { toFormulaName } from "../../core/report_design";
import { useFieldChooser } from "../column_popover/column_popover";
import { ParameterInput } from "../parameter_input/parameter_input";

const NEW_PARAMETER = {
    name: "",
    label: "",
    type: "text",
    required: false,
    multiple: false,
    range: false,
    options: [],
    model: "",
    domain: "[]",
    parent: "",
    parent_field: "",
    default: null,
};

/** Edits a parameter of the report and the fields that it filters. */
export class ParameterDialog extends Component {
    static template = "emerald_reports.ParameterDialog";
    static components = { Dialog, ModelSelector, ParameterInput };

    props = useProps({
        close: t.function(),
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
        parameter: t.object().optional(),
        onSave: t.function(),
    });
    newTitle = _t("New Parameter");
    types = Object.entries(PARAMETER_TYPES);
    relativeDates = RELATIVE_DATES;
    operatorLabels = RULE_OPERATORS;
    ends = { from: _t("From"), to: _t("To") };

    setup() {
        this.fieldService = useService("field");
        this.orm = useService("orm");
        this.chooseField = useFieldChooser(() => this.props);
        const parameter = JSON.parse(JSON.stringify({ ...NEW_PARAMETER, ...this.props.parameter }));
        this.state = proxy({
            parameter,
            optionLines: parameter.options
                .map(({ value, label }) => (String(value) === label ? label : `${value} | ${label}`))
                .join("\n"),
            rules: JSON.parse(
                JSON.stringify(
                    this.props.design.state.definition.data.rules.filter(
                        (rule) => rule.parameter === this.props.parameter?.name
                    )
                )
            ),
            modelLabel: parameter.model,
            parentFields: [],
            error: "",
        });
        onWillStart(() => Promise.all([this.loadParentFields(), this.loadModelLabel()]));
    }

    get parameter() {
        return this.state.parameter;
    }

    get canFilter() {
        return !this.props.columns;
    }

    /** How an SQL report uses the parameter. */
    get queryHint() {
        const name = `:p_${this.parameter.name || "…"}`;
        return _t(
            "Use it in the query as %s. Without a value it is NULL. With several, compare it with “= ANY(…)”.",
            this.parameter.range ? `${name}_from, ${name}_to` : name
        );
    }

    // -------------------------------------------------------------------------
    // Type
    // -------------------------------------------------------------------------

    onTypeChange(ev) {
        Object.assign(this.parameter, {
            type: ev.target.value,
            multiple: false,
            range: false,
            options: [],
            model: "",
            domain: "[]",
            parent: "",
            parent_field: "",
            default: null,
        });
        this.state.optionLines = "";
        this.state.modelLabel = "";
        this.state.rules = [];
    }

    canBeRange() {
        return ["number", "date"].includes(this.parameter.type) && !this.state.optionLines.trim();
    }

    canBeMultiple() {
        const { type } = this.parameter;
        return type !== "boolean" && (type !== "date" || this.state.optionLines.trim());
    }

    /** Only one of them at the same time. The initial value no longer has the right shape. */
    onShapeChange(name, value) {
        const { parameter } = this;
        parameter[name] = value;
        if (value) {
            parameter[name === "range" ? "multiple" : "range"] = false;
        }
        parameter.default = parameter.range ? { from: null, to: null } : parameter.multiple ? [] : null;
        this.fixOperators();
    }

    fixOperators() {
        const operators = this.operators;
        for (const rule of this.state.rules) {
            if (!operators.includes(rule.operator)) {
                rule.operator = operators[0];
            }
        }
    }

    onOptionsChange(ev) {
        this.state.optionLines = ev.target.value;
        this.parameter.options = this.parseOptions() || [];
        if (this.parameter.range && !this.canBeRange()) {
            this.onShapeChange("range", false);
        } else if (this.parameter.multiple && !this.canBeMultiple()) {
            this.onShapeChange("multiple", false);
        } else {
            this.parameter.default = this.parameter.multiple ? [] : null;
        }
    }

    /** Return the options of the list, or null if one of them is not valid. */
    parseOptions() {
        const options = this.state.optionLines
            .split("\n")
            .filter((line) => line.trim())
            .map((line) => {
                const [value, ...label] = line.split("|");
                return {
                    value: parseValue(this.parameter.type, value),
                    label: label.join("|").trim() || value.trim(),
                };
            });
        return options.some(({ value }) => value === undefined) ? null : options;
    }

    // -------------------------------------------------------------------------
    // Records
    // -------------------------------------------------------------------------

    async onModelSelected({ technical, label }) {
        Object.assign(this.parameter, { model: technical, parent: "", parent_field: "", domain: "[]" });
        this.parameter.default = this.parameter.multiple ? [] : null;
        this.state.modelLabel = label;
        await this.loadParentFields();
    }

    async loadModelLabel() {
        const { model } = this.parameter;
        if (model) {
            const [{ display_name: label }] = await this.orm.call("ir.model", "display_name_for", [[model]]);
            this.state.modelLabel = label;
        }
    }

    /** Load how the records can depend on the ones of the parameters before this one. */
    async loadParentFields() {
        this.state.parentFields = [];
        if (this.parameter.type !== "record" || !this.parameter.model) {
            return;
        }
        const parents = [];
        for (const parameter of this.props.design.state.definition.parameters) {
            if (parameter.name === this.props.parameter?.name) {
                break;
            }
            if (parameter.type === "record") {
                parents.push(parameter);
            }
        }
        if (parents.length) {
            const fields = Object.values(await this.fieldService.loadFields(this.parameter.model));
            this.state.parentFields = parents.flatMap(({ name, label, model }) =>
                fields
                    .filter(({ type, relation, searchable }) => relation === model && searchable !== false && type !== "one2many")
                    .map((field) => ({ parent: name, field: field.name, label: `${label} (${field.string})` }))
            );
        }
    }

    onParentChange(ev) {
        const item = this.state.parentFields[ev.target.value];
        this.parameter.parent = item?.parent || "";
        this.parameter.parent_field = item?.field || "";
    }

    // -------------------------------------------------------------------------
    // Filtered fields
    // -------------------------------------------------------------------------

    get operators() {
        return getRuleOperators(this.parameter);
    }

    getOperators({ field }) {
        // The values of a list are compared as they are
        const isSelection = this.props.design.fieldTypes[field] === "selection";
        return this.operators.filter((operator) => operator !== "ilike" || !isSelection);
    }

    onClickAddRule(ev) {
        this.chooseField(ev.currentTarget, (path) => this.addRule(path), {
            filter: ({ type, relation, searchable }) => {
                if (!(type in TYPES_BY_FIELD) || searchable === false) {
                    return false;
                }
                // The first field decides the type of a new parameter
                return (
                    (!this.parameter.name && !this.state.rules.length) ||
                    type === "many2one" ||
                    (TYPES_BY_FIELD[type] === this.parameter.type && !relation)
                );
            },
        });
    }

    async addRule(path) {
        const { design, resModel } = this.props;
        const { fieldDef } = await this.fieldService.loadFieldInfo(resModel, path);
        await design.loadField(this.fieldService, resModel, path);
        const type = TYPES_BY_FIELD[fieldDef.type];
        this.state.error = "";
        if (!this.parameter.name && !this.state.rules.length) {
            await this.setFromField(fieldDef, type);
        } else if (type !== this.parameter.type || (type === "record" && fieldDef.relation !== this.parameter.model)) {
            this.state.error = _t("The field has another type of value.");
            return;
        }
        this.state.rules.push({ field: path, operator: this.operators[0] });
    }

    async setFromField({ name, string, type: fieldType, relation, selection }, type) {
        this.onTypeChange({ target: { value: type } });
        this.parameter.label = string;
        this.parameter.name = this.getFreeName(toFormulaName(name.replace(/_id$/, "")));
        if (fieldType === "selection") {
            this.state.optionLines = selection.map(([value, label]) => `${value} | ${label}`).join("\n");
            this.parameter.options = this.parseOptions();
        }
        if (type === "record") {
            await this.onModelSelected({ technical: relation, label: relation });
            await this.loadModelLabel();
        }
        if (type === "date") {
            this.onShapeChange("range", true);
        }
    }

    // -------------------------------------------------------------------------
    // Initial value
    // -------------------------------------------------------------------------

    /** Parameter to ask for its initial value, or for one of the ends of it. */
    get described() {
        return { ...this.parameter, label: this.parameter.label || _t("Initial value") };
    }

    getDefault(end) {
        return end ? this.parameter.default?.[end] : this.parameter.default;
    }

    setDefault(end, value) {
        this.parameter.default = end ? { ...this.parameter.default, [end]: value } : value;
    }

    isRelative(value) {
        return RELATIVE_DATES.some(([name]) => name === value);
    }

    onRelativeChange(end, ev) {
        this.setDefault(end, ev.target.value || null);
    }

    // -------------------------------------------------------------------------
    // Saving
    // -------------------------------------------------------------------------

    getFreeName(name) {
        const names = this.props.design.state.definition.parameters
            .map((parameter) => parameter.name)
            .filter((other) => other !== this.props.parameter?.name);
        let result = name || "parameter";
        for (let number = 2; names.includes(result); number++) {
            result = `${name}_${number}`;
        }
        return result;
    }

    getError() {
        const { name, type, model } = this.parameter;
        if (!name) {
            return _t("Write the name of the parameter.");
        }
        if (this.getFreeName(name) !== name) {
            return _t("There is another parameter with this name.");
        }
        if (type === "record" && !model) {
            return _t("Choose the records.");
        }
        return this.parseOptions() ? "" : _t("One of the values of the list is not valid.");
    }

    onNameChange(ev) {
        ev.target.value = this.parameter.name = toFormulaName(ev.target.value);
    }

    onLabelChange(ev) {
        this.parameter.label = ev.target.value.trim();
        if (!this.parameter.name) {
            this.parameter.name = this.getFreeName(toFormulaName(this.parameter.label).toLowerCase());
        }
    }

    onClickSave() {
        this.state.error = this.getError();
        if (!this.state.error) {
            const { parameter, rules } = JSON.parse(JSON.stringify(this.state));
            this.props.onSave(
                { ...parameter, label: parameter.label || parameter.name, options: this.parseOptions() },
                rules.map(({ field, operator }) => ({ field, operator, parameter: parameter.name }))
            );
            this.props.close();
        }
    }
}
