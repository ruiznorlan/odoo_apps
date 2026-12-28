// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { DomainSelector } from "@web/core/domain_selector/domain_selector";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { useService } from "@web/core/utils/hooks";
import { useFieldChooser } from "../column_popover/column_popover";
import { AlertDialog } from "../alert_dialog/alert_dialog";
import { DATE_TYPES, FIELD_WIDTHS, INTERVALS, isField, MAX_ALERTS, MAX_GROUPS, NUMERIC_TYPES } from "../../core/report_design";
import { ParameterDialog } from "../parameter_dialog/parameter_dialog";

/** Chooses the records of the report: filter, groups and order. */
export class DataPanel extends Component {
    static template = "emerald_reports.DataPanel";
    static components = { DomainSelector };

    props = useProps({
        design: t.object(),
        reportId: t.number(),
        resModel: t.string(),
        columns: t.array().optional(),
    });

    directionLabels = { asc: _t("Ascending"), desc: _t("Descending") };
    intervals = INTERVALS;
    maxGroups = MAX_GROUPS;
    maxAlerts = MAX_ALERTS;

    setup() {
        this.dialog = useService("dialog");
        this.fieldService = useService("field");
        this.notification = useService("notification");
        this.chooseField = useFieldChooser(() => this.props);
    }

    get definition() {
        return this.props.design.state.definition;
    }

    async loadField(path) {
        // The columns of a query are already loaded
        if (!this.props.columns && isField(path)) {
            await this.props.design.loadField(this.fieldService, this.props.resModel, path);
        }
    }

    isPrintable(fieldDef) {
        return fieldDef.type in FIELD_WIDTHS && fieldDef.type !== "binary";
    }

    isSortable(fieldDef) {
        return this.isPrintable(fieldDef) && fieldDef.store;
    }

    // -------------------------------------------------------------------------
    // Filter
    // -------------------------------------------------------------------------

    onEditFilter() {
        this.dialog.add(DomainSelectorDialog, {
            resModel: this.props.resModel,
            domain: this.definition.data.domain,
            title: _t("Filter of the report"),
            onConfirm: (domain) => this.setFilter(domain),
        });
    }

    setFilter(domain) {
        // The server does not evaluate expressions: only literal values are accepted
        const names = domain
            .replace(/"(\\.|[^"\\])*"|'(\\.|[^'\\])*'/g, "")
            .match(/[A-Za-z_]+/g);
        if (names?.some((name) => !["True", "False", "None"].includes(name))) {
            this.notification.add(_t("The filter can only contain values, not expressions."), {
                type: "danger",
            });
            return;
        }
        this.definition.data.domain = domain;
    }

    /** Ask for a value when the report is opened, instead of a fixed filter. */
    onClickAsk() {
        const { columns, design, resModel } = this.props;
        this.dialog.add(ParameterDialog, {
            design,
            resModel,
            columns,
            onSave: (parameter, rules) => design.setParameter(parameter, rules),
        });
    }

    // -------------------------------------------------------------------------
    // Groups
    // -------------------------------------------------------------------------

    canChooseInterval({ field }) {
        return DATE_TYPES.includes(this.props.design.fieldTypes[field]);
    }

    isRelation({ field }) {
        return this.props.design.fieldTypes[field] === "many2one";
    }

    getSortOperations({ sort }) {
        const { design } = this.props;
        return design.getOperations(sort?.field || this.getAmounts()[0]);
    }

    /** Return the fields of the report that can sort the groups, the numbers first. */
    getAmounts() {
        const { design } = this.props;
        const paths = this.definition.sections.flatMap(({ elements }) =>
            elements
                .filter(({ type, field }) => ["field", "summary"].includes(type) && !["?", "#"].includes(field[0]))
                .map(({ field }) => field)
        );
        const isNumber = (path) => NUMERIC_TYPES.includes(design.fieldTypes[path]);
        return [...new Set([...paths.filter(isNumber), ...paths])];
    }

    onSortChange(ev, group) {
        const operation = ev.target.value;
        if (!operation) {
            group.sort = null;
            return;
        }
        const field = group.sort?.field || this.getAmounts()[0] || group.field;
        if (!group.sort) {
            // The largest ones are usually the interesting ones
            group.direction = "desc";
        }
        group.sort = { field, operation };
    }

    onClickSortField(ev, group) {
        this.chooseField(ev.currentTarget, (path) => this.setSortField(group, path), {
            filter: ({ type }) => NUMERIC_TYPES.includes(type) || group.sort.operation === "count",
        });
    }

    async setSortField(group, path) {
        await this.loadField(path);
        group.sort = { ...group.sort, field: path };
    }

    onLimitChange(ev, group) {
        const value = ev.target.valueAsNumber;
        group.limit = Number.isInteger(value) && value > 0 && value <= 10000 ? value : null;
        group.others = Boolean(group.limit) && group.others;
        ev.target.value = group.limit ?? "";
    }

    onHierarchicalChange(ev, group) {
        group.hierarchical = ev.target.checked;
        if (group.hierarchical) {
            group.limit = null;
            group.others = false;
        }
    }

    onClickAddGroup(ev) {
        this.chooseField(ev.currentTarget, (path) => this.addGroup(path), {
            filter: (fieldDef) => this.isPrintable(fieldDef),
        });
    }

    onSelectFormula(ev) {
        const { value } = ev.target;
        ev.target.value = "";
        if (value) {
            this.addGroup(value);
        }
    }

    async addGroup(path) {
        await this.loadField(path);
        const group = this.props.design.addGroup(path);
        if (this.canChooseInterval(group)) {
            group.interval = "month";
        }
    }

    // -------------------------------------------------------------------------
    // Order
    // -------------------------------------------------------------------------

    onClickAddOrder(ev) {
        this.chooseField(ev.currentTarget, (field) => this.addOrder(field), {
            filter: (fieldDef) => this.isSortable(fieldDef),
            followRelation: false,
        });
    }

    async addOrder(field) {
        const { data } = this.definition;
        if (!data.order.some((item) => item.field === field)) {
            await this.loadField(field);
            data.order.push({ field, direction: "asc" });
        }
    }

    // -------------------------------------------------------------------------
    // Alerts
    // -------------------------------------------------------------------------

    onEditAlert(index) {
        const { columns, design, reportId, resModel } = this.props;
        this.dialog.add(AlertDialog, {
            design,
            reportId,
            resModel,
            columns,
            alert: this.definition.alerts?.[index],
            onSave: (alert) => {
                const alerts = this.definition.alerts || [];
                this.definition.alerts = alerts.toSpliced(index ?? alerts.length, 1, alert);
            },
        });
    }

    toggleDirection(item) {
        item.direction = item.direction === "asc" ? "desc" : "asc";
    }
}
