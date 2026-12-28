// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { DomainSelector } from "@web/core/domain_selector/domain_selector";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { useService } from "@web/core/utils/hooks";
import { useFieldChooser } from "../column_popover/column_popover";
import { DATE_TYPES, FIELD_WIDTHS, INTERVALS, MAX_GROUPS } from "../../core/report_design";

/** Chooses the records of the report: filter, groups and order. */
export class DataPanel extends Component {
    static template = "emerald_reports.DataPanel";
    static components = { DomainSelector };

    props = useProps({
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
    });

    directionLabels = { asc: _t("Ascending"), desc: _t("Descending") };
    intervals = INTERVALS;
    maxGroups = MAX_GROUPS;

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
        if (!this.props.columns && !path.startsWith("@")) {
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

    // -------------------------------------------------------------------------
    // Groups
    // -------------------------------------------------------------------------

    canChooseInterval({ field }) {
        return DATE_TYPES.includes(this.props.design.fieldTypes[field]);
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

    toggleDirection(item) {
        item.direction = item.direction === "asc" ? "desc" : "asc";
    }
}
