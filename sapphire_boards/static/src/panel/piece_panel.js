// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useOnChange, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ModelSelector } from "@web/core/model_selector/model_selector";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { PieceContent } from "../piece/piece_content";

const DEFAULT_BARS = 10;
const VISIBLE_GROUPS = 7;
const VISIBLE_MEASURES = 5;

export const PIECE_TYPES = {
    kpi: _t("Indicator"),
    bar: _t("Bars"),
    line: _t("Lines"),
    pie: _t("Pie"),
    table: _t("Table"),
};

/** The chart that usually answers best, by the type of what splits the data. */
export function suggestType(group) {
    if (!group) {
        return "kpi";
    }
    return { date: "line", boolean: "pie" }[group.type] || "bar";
}

export class PiecePanel extends Component {
    static template = "sapphire_boards.PiecePanel";
    static components = { ModelSelector, PieceContent };

    props = useProps({
        piece: t.object(),
        sources: t.array(),
        colors: t.object(),
        query: t.object(),
        onSave: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.keepLast = new KeepLast();
        this.keepLastModel = new KeepLast();
        this.pieceTypes = PIECE_TYPES;
        this.state = proxy({
            spec: { domain: "[]", measure: "__count", groupby: false, limit: 0, sort: "value", piece_type: "kpi", date_field: false, compare: "previous", ...this.props.piece },
            // The title follows the choices until someone writes one
            hasOwnTitle: Boolean(this.props.piece.name),
            // False if the user cannot read the data
            description: null,
            data: undefined,
            isChoosingModel: false,
            showsAllGroups: false,
            showsAllMeasures: false,
            isSaving: false,
        });
        onWillStart(async () => {
            const model = this.props.piece.model || this.props.sources[0]?.model;
            if (model) {
                await this.describe(model);
            }
        });
        useOnChange(
            () => {
                const { model, domain, measure, groupby, limit, sort, piece_type, date_field, compare } = this.state.spec;
                return [model, domain, measure, groupby, limit, sort, piece_type, date_field, compare, JSON.stringify(this.props.query)];
            },
            (model) => model && this.preview()
        );
    }

    async describe(model) {
        this.state.spec.model = model;
        this.state.description = null;
        this.state.description = await this.keepLastModel.add(this.orm.call("sapphire.piece", "describe_model", [model]));
        this.updateTitle();
    }

    async selectModel(model) {
        this.state.isChoosingModel = false;
        if (model !== this.state.spec.model) {
            Object.assign(this.state.spec, { domain: "[]", measure: "__count", groupby: false, piece_type: "kpi", sort: "value", date_field: false, compare: "previous" });
            await this.describe(model);
        }
    }

    selectMeasure(measure) {
        this.state.spec.measure = measure.id;
        this.updateTitle();
    }

    selectGroup(group) {
        this.state.spec.groupby = group ? group.id : false;
        // As many bars as can be read. It can be changed in the other options
        this.state.spec.limit = group?.type === "many2one" ? DEFAULT_BARS : 0;
        this.selectType(suggestType(group));
        this.updateTitle();
    }

    selectType(type) {
        this.state.spec.piece_type = type;
        this.state.spec.compare = type === "kpi" ? "previous" : false;
        this.state.spec.sort = this.selectedGroup()?.type === "date" ? "group" : "value";
    }

    selectedGroup() {
        return this.state.description?.groups?.find((group) => group.id === this.state.spec.groupby);
    }

    suggestedType() {
        return suggestType(this.selectedGroup());
    }

    availableTypes() {
        return this.state.spec.groupby ? ["bar", "line", "pie", "table"] : ["kpi"];
    }

    visibleGroups() {
        const { description, showsAllGroups, spec } = this.state;
        return description.groups.filter(
            (group, index) => showsAllGroups || index < VISIBLE_GROUPS || group.id === spec.groupby
        );
    }

    visibleMeasures() {
        const { description, showsAllMeasures, spec } = this.state;
        return description.measures.filter(
            (measure, index) => showsAllMeasures || index < VISIBLE_MEASURES || measure.id === spec.measure
        );
    }

    isOtherModel() {
        const { model } = this.state.spec;
        return Boolean(model) && !this.props.sources.some((source) => source.model === model);
    }

    updateTitle() {
        if (this.state.hasOwnTitle || !this.state.description) {
            return;
        }
        const { description, spec } = this.state;
        const source = this.props.sources.find(({ model }) => model === spec.model)?.label || description.label;
        const measure = description.measures.find(({ id }) => id === spec.measure);
        const what = spec.measure === "__count" ? source : measure?.label;
        const group = this.selectedGroup();
        spec.name = group ? _t("%(what)s by %(group)s", { what, group: group.label.toLowerCase() }) : what;
    }

    onTitleInput(ev) {
        this.state.hasOwnTitle = Boolean(ev.target.value.trim());
        this.state.spec.name = ev.target.value;
    }

    onTitleChange() {
        this.updateTitle();
    }

    selectLimit(ev) {
        this.state.spec.limit = Number(ev.target.value);
    }

    mainDateLabel() {
        const { dates, main_date } = this.state.description;
        const { groupby } = this.state.spec;
        const main = groupby && groupby.includes(":") ? groupby.split(":")[0] : main_date;
        return dates.find(({ id }) => id === main)?.label || main;
    }

    editFilter() {
        this.dialog.add(DomainSelectorDialog, {
            resModel: this.state.spec.model,
            domain: this.state.spec.domain,
            onConfirm: (domain) => {
                this.state.spec.domain = domain;
            },
        });
    }

    async preview() {
        const { id, name, ...spec } = this.state.spec;
        this.state.data = undefined;
        try {
            this.state.data = await this.keepLast.add(this.orm.call("sapphire.piece", "preview_data", [spec, this.props.query]));
        } catch (error) {
            this.state.data = { status: "error" };
            throw error;
        }
    }

    async save() {
        this.state.isSaving = true;
        try {
            await this.props.onSave({ ...this.state.spec });
        } finally {
            this.state.isSaving = false;
        }
    }
}
