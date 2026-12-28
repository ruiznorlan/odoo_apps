// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { escapeText, FIELD_WIDTHS } from "../../core/report_design";
import { useFieldChooser } from "../column_popover/column_popover";
import { FieldButton } from "../field_button/field_button";

const MAX_LINKS = 5;
const RECORD_TARGET = ":record_id";

/** Properties of a subreport: which one it is and what it shares with this report. */
export class SubreportPanel extends Component {
    static template = "emerald_reports.SubreportPanel";
    static components = { FieldButton };

    props = useProps({
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
        element: t.object(),
        section: t.object(),
    });

    maxLinks = MAX_LINKS;
    /** Names of the fields of the subreport, by path */
    state = proxy({ labels: {} });

    setup() {
        this.fieldService = useService("field");
        this.notification = useService("notification");
        this.chooseTarget = useFieldChooser(() => ({ resModel: this.subreport.model }));
        onWillStart(() => this.loadLabels());
    }

    get element() {
        return this.props.element;
    }

    get reports() {
        return this.props.design.subreports();
    }

    get subreport() {
        return this.reports.find(({ id }) => id === this.element.report_id);
    }

    get fieldProps() {
        const { columns, design, resModel } = this.props;
        return { columns, design, resModel };
    }

    async loadLabels() {
        const paths = this.element.links.map(({ target }) => target).filter((target) => !/^[?:]/.test(target));
        if (this.subreport?.model) {
            await Promise.all(paths.map((path) => this.loadLabel(path)));
        }
    }

    async loadLabel(path) {
        const { displayNames } = await this.fieldService.loadPathDescription(this.subreport.model, path);
        this.state.labels[path] = displayNames.join(" › ");
    }

    getTargetLabel({ target }) {
        if (target === RECORD_TARGET) {
            return _t("Document");
        }
        if (target.startsWith("?")) {
            return this.subreport?.parameters.find(({ name }) => name === target.slice(1))?.label || target;
        }
        return this.state.labels[target] || target;
    }

    /** What can still be linked, besides the fields. */
    get targets() {
        const { parameters, uses_document: usesDocument } = this.subreport;
        const used = this.element.links.map(({ target }) => target);
        return [
            ...(usesDocument ? [[RECORD_TARGET, _t("Document")]] : []),
            ...parameters.map(({ name, label }) => [`?${name}`, label]),
        ].filter(([target]) => !used.includes(target));
    }

    async onReportChange(ev) {
        const { element } = this;
        element.report_id = Number(ev.target.value) || null;
        element.links = [];
        const { subreport } = this;
        if (!subreport) {
            return;
        }
        if (element.on_demand) {
            element.text = escapeText(subreport.name);
        }
        if (subreport.uses_document) {
            this.addLink(RECORD_TARGET);
        } else if (subreport.model && subreport.model !== this.props.resModel && !this.props.columns) {
            // The lines of this document are what is usually wanted
            const fields = Object.values(await this.fieldService.loadFields(subreport.model));
            const parents = fields.filter(({ type, relation, store }) => type === "many2one" && store && relation === this.props.resModel);
            const [parent] = parents.filter(({ required }) => required).concat(parents);
            if (parent && element.report_id === subreport.id && !element.links.length) {
                await this.addField(parent.name);
            }
        }
    }

    /** The value that is compared, until another one is chosen: the record itself. */
    getInitialValue() {
        return this.props.columns ? this.props.columns[0].name : "id";
    }

    addLink(target) {
        const value = this.getInitialValue();
        this.props.design.fieldLabels[value] ||= _t("This record").toString();
        this.element.links.push({ target, value });
    }

    async addField(path) {
        if (!this.element.links.some(({ target }) => target === path)) {
            await this.loadLabel(path);
            this.addLink(path);
        }
    }

    onAddField(ev) {
        this.chooseTarget(ev.currentTarget, (path) => this.addField(path), {
            filter: ({ type, store }) => type in FIELD_WIDTHS && type !== "binary" && store,
        });
    }

    onAddTarget(ev) {
        const { value } = ev.target;
        ev.target.value = "";
        if (value) {
            this.addLink(value);
        }
    }

    onDemandChange(ev) {
        const { element } = this;
        const onDemand = ev.target.checked;
        if (!this.props.design.canPlace({ type: "subreport", on_demand: onDemand }, this.props.section)) {
            ev.target.checked = element.on_demand;
            this.notification.add(_t("In several columns, the subreports can only be on demand."), { type: "warning" });
            return;
        }
        element.on_demand = onDemand;
        element.text = onDemand ? element.text || escapeText(this.subreport?.name || _t("Subreport").toString()) : "";
    }
}
