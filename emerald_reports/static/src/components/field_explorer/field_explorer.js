// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { sortBy } from "@web/core/utils/arrays";
import { useService } from "@web/core/utils/hooks";
import { fuzzyLookup } from "@web/core/utils/search";
import { FIELD_WIDTHS, SPECIAL_FIELDS } from "../../core/report_design";
import { FormulaDialog } from "../formula_dialog/formula_dialog";
import { ParameterDialog } from "../parameter_dialog/parameter_dialog";
import { RunningTotalDialog } from "../running_total_dialog/running_total_dialog";

const MAX_DEPTH = 6;

/** Lists what can be dragged to the report: fields, special fields and objects. */
export class FieldExplorer extends Component {
    static template = "emerald_reports.FieldExplorer";

    props = useProps({
        design: t.object(),
        reportId: t.number(),
        resModel: t.string(),
        // Of a query, instead of the fields of the model
        columns: t.array().optional(),
        onAdd: t.function(),
    });

    state = proxy({ query: "", fields: [], open: {}, specialsOpen: false });

    lists = [
        { kind: "parameter", key: "parameters", prefix: "?", icon: "help", label: _t("Parameters"), addLabel: _t("New parameter") },
        { kind: "formula", key: "formulas", prefix: "@", icon: "functions", label: _t("Formulas"), addLabel: _t("New formula") },
        { kind: "running_total", key: "running_totals", prefix: "#", icon: "show_chart", label: _t("Running totals"), addLabel: _t("New running total") },
    ];

    objects = [
        { kind: "text", label: _t("Text"), icon: "text_fields" },
        { kind: "line", label: _t("Line"), icon: "remove" },
        { kind: "box", label: _t("Box"), icon: "square" },
        { kind: "image", label: _t("Image"), icon: "image" },
        { kind: "barcode", label: _t("Barcode"), icon: "barcode" },
        { kind: "chart", label: _t("Chart"), icon: "bar_chart" },
        { kind: "crosstab", label: _t("Cross-tab"), icon: "table_chart" },
        { kind: "subreport", label: _t("Subreport"), icon: "article" },
    ];
    specials = Object.entries(SPECIAL_FIELDS).map(([name, { label }]) => ({
        kind: "special",
        name,
        label,
        icon: "tag",
    }));

    setup() {
        this.dialog = useService("dialog");
        this.fieldService = useService("field");
        this.notification = useService("notification");
        onWillStart(async () => {
            this.state.fields = await this.loadFields(this.props.resModel);
            this.props.design.availableFields = this.state.fields;
        });
    }

    async loadFields(resModel, parent) {
        const fieldDefs = this.props.columns || (await this.fieldService.loadFields(resModel));
        const items = Object.values(fieldDefs)
            .filter(({ type, name }) => type in FIELD_WIDTHS && (name !== "id" || this.props.columns))
            .map(({ name, string, type, relation }) => ({
                kind: "field",
                name: parent ? `${parent.name}.${name}` : name,
                label: string,
                fieldType: type,
                relation,
                depth: parent ? parent.depth + 1 : 0,
                isOpen: false,
                children: null,
            }));
        return this.props.columns ? items : sortBy(items, "label");
    }

    /** Return the items of the report itself of each kind, as fields. */
    getItems({ key, prefix }) {
        const { fieldLabels, fieldTypes, state } = this.props.design;
        return state.definition[key].map((source) => ({
            kind: "field",
            name: prefix + source.name,
            label: fieldLabels[prefix + source.name] || source.name,
            fieldType: fieldTypes[prefix + source.name] || "char",
            title: source.text || prefix + source.name,
            source,
        }));
    }

    onEdit({ kind }, source) {
        const { columns, design, reportId, resModel } = this.props;
        const props = { design, resModel, columns };
        switch (kind) {
            case "parameter":
                this.dialog.add(ParameterDialog, {
                    ...props,
                    parameter: source,
                    onSave: (parameter, rules) => design.setParameter(parameter, rules, source?.name),
                });
                break;
            case "formula":
                this.dialog.add(FormulaDialog, {
                    ...props,
                    reportId,
                    title: source ? _t("Formula") : _t("New Formula"),
                    name: source?.name,
                    text: source?.text,
                    onSave: (values) => design.setFormula(values, source?.name),
                });
                break;
            case "running_total":
                this.dialog.add(RunningTotalDialog, {
                    ...props,
                    reportId,
                    total: source,
                    onSave: (total) => design.setRunningTotal(total, source?.name),
                });
        }
    }

    onRemove({ prefix }, { name }) {
        if (this.props.design.isNameUsed(prefix, name)) {
            this.notification.add(_t("The report uses “%s”. Remove first what uses it.", name), {
                type: "warning",
            });
        } else {
            this.props.design.removeName(prefix, name);
        }
    }

    canOpen(item) {
        return item.relation && item.depth < MAX_DEPTH - 1;
    }

    isOpen({ key }) {
        return this.state.open[key] ?? true;
    }

    async toggle(item) {
        item.children ||= await this.loadFields(item.relation, item);
        item.isOpen = !item.isOpen;
    }

    /** Visible fields: the open branches flattened, or the matches of the search. */
    getRows() {
        const flatten = (items) =>
            items.flatMap((item) => [item, ...(item.isOpen ? flatten(item.children) : [])]);
        const rows = flatten(this.state.fields);
        return this.state.query
            ? fuzzyLookup(this.state.query, rows, ({ label, name }) => [label, name])
            : rows;
    }

    getIcon({ fieldType }) {
        switch (fieldType) {
            case "integer":
            case "float":
            case "monetary":
                return "tag";
            case "date":
            case "datetime":
                return "calendar_today";
            case "binary":
                return "image";
            case "boolean":
                return "check_box";
            case "many2one":
                return "link";
            case "selection":
                return "format_list_bulleted";
        }
        return "text_fields";
    }

    onKeydown(ev, item) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            // Without a mouse, the section is chosen before
            this.props.onAdd(item, this.props.design.selection()?.sectionKey);
        } else if (ev.key === "ArrowRight" && this.canOpen(item) && !item.isOpen) {
            // The designer would also move the selection
            ev.preventDefault();
            this.toggle(item);
        } else if (ev.key === "ArrowLeft" && item.isOpen) {
            ev.preventDefault();
            this.toggle(item);
        }
    }
}
