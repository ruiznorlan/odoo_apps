// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import {
    buildCrosstab,
    buildLabels,
    buildList,
    canSum,
    getLabelPage,
    isEmptyDesign,
    LABEL_SHEETS,
} from "../../core/report_assistant";
import { DATE_TYPES, FIELD_WIDTHS, isField, MAX_GROUPS, OPERATIONS, PAGE_FORMATS } from "../../core/report_design";
import { REPORT_STYLES } from "../../core/report_styles";
import { useFieldChooser } from "../column_popover/column_popover";
import { FieldButton } from "../field_button/field_button";

const MAX_FIELDS = 20;

/** Designs a report from a few answers. */
export class AssistantDialog extends Component {
    static template = "emerald_reports.AssistantDialog";
    static components = { Dialog, FieldButton };

    props = useProps({
        close: t.function(),
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
    });

    kinds = [
        { name: "list", icon: "table_rows", label: _t("List"), help: _t("One row per record, with groups and totals") },
        { name: "crosstab", icon: "table_chart", label: _t("Cross-tab"), help: _t("Totals by rows and columns") },
        { name: "labels", icon: "label", label: _t("Labels"), help: _t("Each record in a label of the sheet") },
    ];
    styles = Object.entries(REPORT_STYLES);
    formats = Object.entries(PAGE_FORMATS);
    operations = Object.entries(OPERATIONS);
    maxFields = MAX_FIELDS;
    maxGroups = MAX_GROUPS;
    measures = [
        ["columns", _t("Across"), 1],
        ["rows", _t("Down"), 1],
        ["width", _t("Width (cm)"), 0.01],
        ["height", _t("Height (cm)"), 0.01],
        ["gap", _t("Space between columns (cm)"), 0.01],
        ["top", _t("Top margin (cm)"), 0.01],
    ];
    sheets = Object.entries(LABEL_SHEETS).map(([name, { format, columns, rows, width, height }]) => [
        name,
        _t("%(count)s labels of %(width)s × %(height)s cm (%(paper)s)", {
            count: columns * rows,
            width: width.toFixed(2),
            height: height.toFixed(2),
            paper: PAGE_FORMATS[format].label.toString(),
        }),
    ]);

    setup() {
        this.fieldService = useService("field");
        this.chooseField = useFieldChooser(() => this.props);
        const { definition } = this.design.state;
        const fields = this.design
            .getSection("detail")
            .elements.filter(({ type, field }) => type === "field" && !["?", "#"].includes(field[0]))
            .map(({ field }) => field);
        const isLetter = definition.page.format === "letter" || definition.page.format === "legal";
        this.isEmpty = isEmptyDesign(this.design);
        this.state = proxy({
            kind: "list",
            fields: [...new Set(fields)],
            groups: definition.groups.map(({ field }) => field),
            totals: {},
            style: "emerald",
            row: undefined,
            column: undefined,
            value: undefined,
            operation: "sum",
            sheetName: isLetter ? "letter_30" : "a4_21",
            sheet: { ...LABEL_SHEETS[isLetter ? "letter_30" : "a4_21"] },
            error: "",
        });
    }

    get design() {
        return this.props.design;
    }

    get fieldProps() {
        const { columns, design, resModel } = this.props;
        return { columns, design, resModel };
    }

    getLabel(field) {
        return this.design.fieldLabels[field] || field;
    }

    canSum(field) {
        return canSum(this.design, field);
    }

    isTotaled(field) {
        return this.state.totals[field] ?? this.design.fieldTypes[field] === "monetary";
    }

    onAdd(ev, list) {
        this.chooseField(ev.currentTarget, (path) => this.add(path, list), {
            filter: ({ type }) => type in FIELD_WIDTHS && type !== "binary",
        });
    }

    async add(path, list) {
        this.state.error = "";
        if (this.state[list].includes(path)) {
            return;
        }
        if (!this.props.columns && isField(path)) {
            await this.design.loadField(this.fieldService, this.props.resModel, path);
        }
        this.state[list].push(path);
    }

    move(list, index) {
        const items = this.state[list];
        items.splice(index - 1, 2, items[index], items[index - 1]);
    }

    // -------------------------------------------------------------------------
    // Cross-tab
    // -------------------------------------------------------------------------

    onValueSelect(field) {
        this.state.value = field;
        if (!this.valueOperations.some(([operation]) => operation === this.state.operation)) {
            this.state.operation = "count";
        }
    }

    get valueOperations() {
        return this.state.value ? this.design.getOperations(this.state.value) : this.operations;
    }

    // -------------------------------------------------------------------------
    // Labels
    // -------------------------------------------------------------------------

    onSheetChange(ev) {
        this.state.sheetName = ev.target.value;
        if (this.state.sheetName) {
            this.state.sheet = { ...LABEL_SHEETS[this.state.sheetName] };
        }
    }

    onMeasureChange(ev, name) {
        this.state.sheet[name] = ["columns", "rows"].includes(name) ? Math.round(ev.target.valueAsNumber) : ev.target.valueAsNumber;
    }

    /** Return what is missing, if anything. */
    getError() {
        const { kind, fields, row, value, sheet } = this.state;
        if (kind === "crosstab") {
            return row && value ? "" : _t("Choose the rows and the value.");
        }
        if (!fields.length) {
            return _t("Add the fields to print.");
        }
        if (kind === "labels") {
            const isValid = sheet.columns >= 1 && sheet.columns <= 10 && sheet.rows >= 1 && sheet.width >= 1.5 && sheet.height >= 1;
            return isValid && getLabelPage(sheet) ? "" : _t("The labels do not fit in the paper. Review the measures.");
        }
        return "";
    }

    onClickApply() {
        this.state.error = this.getError();
        if (this.state.error) {
            return;
        }
        const { kind, fields, groups, style, row, column, value, operation, sheet } = this.state;
        switch (kind) {
            case "list":
                buildList(this.design, {
                    // The groups already say it
                    fields: fields.filter((field) => !groups.includes(field) || DATE_TYPES.includes(this.design.fieldTypes[field])),
                    groups,
                    totals: fields.filter((field) => this.canSum(field) && this.isTotaled(field)),
                    style,
                });
                break;
            case "crosstab":
                buildCrosstab(this.design, { row, column, value, operation, style });
                break;
            case "labels":
                buildLabels(this.design, { fields: [...fields], sheet: { ...sheet } });
        }
        this.props.close();
    }
}
