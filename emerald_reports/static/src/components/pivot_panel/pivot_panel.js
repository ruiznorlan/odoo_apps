// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { CHART_KINDS, DATE_TYPES, INTERVALS, NUMERIC_TYPES } from "../../core/report_design";
import { fromCm, toCm } from "../../core/units";
import { FieldButton } from "../field_button/field_button";

const MAX_ROWS = 2;
const MAX_VALUES = 3;

/** Properties of a chart or a cross-tab: what they group by and what they summarize. */
export class PivotPanel extends Component {
    static template = "emerald_reports.PivotPanel";
    static components = { FieldButton };

    props = useProps({
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
        element: t.object(),
    });

    chartKinds = Object.entries(CHART_KINDS);
    intervals = Object.entries(INTERVALS);
    maxRows = MAX_ROWS;
    maxValues = MAX_VALUES;
    toCm = toCm;
    widths = [
        ["label_width", _t("Width of the names (cm)")],
        ["column_width", _t("Width of the columns (cm)")],
    ];
    decimals = [0, 1, 2, 3];

    get design() {
        return this.props.design;
    }

    get element() {
        return this.props.element;
    }

    /** Return the properties of the fields that share a name in the template. */
    get fieldProps() {
        const { columns, design, resModel } = this.props;
        return { columns, design, resModel };
    }

    isDate({ field }) {
        return DATE_TYPES.includes(this.design.fieldTypes[field]);
    }

    getOperations({ field }) {
        const operations = this.design.getOperations(field);
        // A chart only draws numbers
        return this.element.type === "chart" && !NUMERIC_TYPES.includes(this.design.fieldTypes[field])
            ? operations.filter(([operation]) => operation === "count")
            : operations;
    }

    setDimension(dimension, field) {
        const label = this.design.fieldLabels[dimension.field];
        if ("label" in dimension && (!dimension.label || dimension.label === label)) {
            dimension.label = this.design.getFieldLabel(field);
        }
        dimension.field = field;
        dimension.interval = this.isDate(dimension) ? dimension.interval || "month" : null;
    }

    setValue(value, field) {
        const previous = this.design.getValueLabel(value);
        value.field = field;
        if (!this.getOperations(value).some(([operation]) => operation === value.operation)) {
            value.operation = "count";
        }
        this.onValueChange(value, previous);
    }

    onOperationChange(ev, value) {
        const previous = this.design.getValueLabel(value);
        value.operation = ev.target.value;
        this.onValueChange(value, previous);
    }

    /** Update what depends on a value, but keep the title that the user has written. */
    onValueChange(value, previous) {
        if ("label" in value && (!value.label || value.label === previous)) {
            value.label = this.design.getValueLabel(value);
        }
        if (this.element.type === "chart" && this.element.category.sort) {
            this.element.category.sort = { ...value };
        }
    }

    // Chart

    onSeriesSelect(field) {
        this.element.series ||= { field, interval: null, direction: "asc" };
        this.setDimension(this.element.series, field);
    }

    onSortChange(ev) {
        const { category } = this.element;
        const [sort, direction] = ev.target.value.split(" ");
        category.sort = sort === "value" ? { ...this.element.value } : null;
        category.direction = direction;
    }

    onLimitChange(ev) {
        const { category } = this.element;
        const value = ev.target.valueAsNumber;
        if (ev.target.value && !(Number.isInteger(value) && value >= 1 && value <= 200)) {
            ev.target.value = category.limit ?? "";
            return;
        }
        category.limit = ev.target.value ? value : null;
        if (category.limit === null) {
            category.others = false;
        }
    }

    setDecimals(item, value) {
        const format = { ...item.format };
        delete format.decimals;
        item.format = value === "" ? format : { ...format, decimals: Number(value) };
    }

    // Cross-tab

    onAddRow() {
        const field = this.element.rows[0].field;
        this.element.rows.push({ field, interval: null, direction: "asc", label: this.design.getFieldLabel(field) });
        this.setDimension(this.element.rows.at(-1), field);
    }

    onColumnSelect(field) {
        this.element.column ||= { field, interval: null, direction: "asc" };
        this.setDimension(this.element.column, field);
    }

    onAddValue() {
        const { field } = this.element.values[0];
        const value = { field, operation: "count", format: {}, label: "" };
        value.label = this.design.getValueLabel(value);
        this.element.values.push(value);
    }

    /** An empty width is calculated from the content. */
    onWidthChange(ev, name) {
        const value = ev.target.valueAsNumber;
        this.element[name] = Number.isFinite(value) && value >= 0.5 ? fromCm(value) : null;
        ev.target.value = this.element[name] ? toCm(this.element[name]) : "";
    }
}
