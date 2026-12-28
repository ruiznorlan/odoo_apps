// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { sortBy } from "@web/core/utils/arrays";
import { useService } from "@web/core/utils/hooks";
import { fuzzyLookup } from "@web/core/utils/search";
import { FIELD_WIDTHS, SPECIAL_FIELDS } from "../../core/report_design";
import { FormulaDialog } from "../formula_dialog/formula_dialog";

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

    state = proxy({ query: "", fields: [], formulasOpen: true, specialsOpen: false });

    objects = [
        { kind: "text", label: _t("Text"), icon: "text_fields" },
        { kind: "line", label: _t("Line"), icon: "remove" },
        { kind: "box", label: _t("Box"), icon: "square" },
        { kind: "image", label: _t("Image"), icon: "image" },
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

    getFormulas() {
        const { fieldTypes, state } = this.props.design;
        return state.definition.formulas.map((formula) => ({
            kind: "field",
            name: `@${formula.name}`,
            label: formula.name,
            fieldType: fieldTypes[`@${formula.name}`] || "char",
            formula,
        }));
    }

    onEditFormula(formula) {
        const { columns, design, reportId, resModel } = this.props;
        this.dialog.add(FormulaDialog, {
            design,
            reportId,
            resModel,
            columns,
            title: formula ? _t("Formula") : _t("New Formula"),
            name: formula?.name,
            text: formula?.text,
            onSave: (values) => design.setFormula(values, formula?.name),
        });
    }

    onRemoveFormula({ name }) {
        if (this.props.design.isFormulaUsed(name)) {
            this.notification.add(_t("The report uses the formula “%s”. Remove first what uses it.", name), {
                type: "warning",
            });
        } else {
            this.props.design.removeFormula(name);
        }
    }

    canOpen(item) {
        return item.relation && item.depth < MAX_DEPTH - 1;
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
            this.props.onAdd(item);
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
