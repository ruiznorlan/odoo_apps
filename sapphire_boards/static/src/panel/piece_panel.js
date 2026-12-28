// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onMounted, onWillStart, proxy, signal, t, useOnChange, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ModelSelector } from "@web/core/model_selector/model_selector";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { getLook } from "../core/theme";
import { PieceContent } from "../piece/piece_content";
import { DATA_FIELDS, pick, pieceTypes, suggestType } from "../piece/piece_types";

const DEFAULT_BARS = 10;
const VISIBLE_GROUPS = 7;
const VISIBLE_MEASURES = 5;

const EMPTY_SPEC = {
    piece_type: "kpi",
    model: false,
    domain: "[]",
    measure: "__count",
    groupby: false,
    limit: 0,
    sort: "value",
    date_field: false,
    compare: "previous",
    groupby2: false,
    measure2: false,
    goal: 0,
    goal_per: false,
    shares_total: false,
};

export class PiecePanel extends Component {
    static template = "sapphire_boards.PiecePanel";
    static components = { ModelSelector, PieceContent };

    props = useProps({
        piece: t.object(),
        sources: t.array(),
        isDark: t.boolean(),
        // Those of the board
        style: t.string(),
        hasIcons: t.boolean(),
        hasTrends: t.boolean(),
        query: t.object(),
        isAuthor: t.boolean(),
        onSave: t.function(),
        onClose: t.function(),
    });

    rootRef = signal.ref();

    setup() {
        // To go on from it with the keyboard
        onMounted(() => this.rootRef().focus());
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.keepLast = new KeepLast();
        this.keepLastModel = new KeepLast();
        this.state = proxy({
            spec: { ...EMPTY_SPEC, options: {}, ...this.props.piece },
            // The title follows the choices until someone writes one
            hasOwnTitle: Boolean(this.props.piece.name),
            // False if the user cannot read the data
            description: null,
            // Which of the data of the catalog, or false for other data
            sourceId: false,
            data: undefined,
            isChoosingModel: false,
            showsAllGroups: false,
            showsAllMeasures: false,
            isSaving: false,
        });
        onWillStart(async () => {
            const { sources, piece } = this.props;
            if (piece.model) {
                await this.describe(piece.model, this.findSource(piece)?.id, this.findSimilarSource(piece)?.id);
            } else if (sources.length && !this.isOwn()) {
                await this.useSource(sources[0]);
            }
        });
        useOnChange(
            () => [JSON.stringify([pick(this.state.spec, DATA_FIELDS), this.getQuery()])],
            () => this.state.spec.model && this.preview()
        );
    }

    /** The data of the catalog that a piece shows, if it has the filter that their name promises. */
    findSource({ model, domain }) {
        return this.props.sources.find((source) => source.model === model && source.domain === domain);
    }

    /** With another filter, the names of the measures and the groups are still those of the catalog. */
    findSimilarSource(piece) {
        return this.findSource(piece) || this.props.sources.find(({ model }) => model === piece.model);
    }

    async describe(model, sourceId = false, namesId = sourceId) {
        this.state.spec.model = model;
        this.state.sourceId = sourceId;
        this.state.description = null;
        this.state.description = await this.keepLastModel.add(
            this.orm.call("sapphire.piece", "describe_model", [model, namesId])
        );
        this.updateTitle();
    }

    async selectModel(model) {
        this.state.isChoosingModel = false;
        if (model !== this.state.spec.model || this.state.sourceId) {
            Object.assign(this.state.spec, EMPTY_SPEC);
            this.setOption("unit", undefined);
            await this.describe(model);
        }
    }

    async selectSource(source) {
        this.state.isChoosingModel = false;
        if (source.id !== this.state.sourceId) {
            Object.assign(this.state.spec, EMPTY_SPEC);
            this.setOption("unit", undefined);
            await this.useSource(source);
        }
    }

    /** The names of the catalog come with their filter: the sales are not every order. */
    useSource({ id, model, domain, date_field }) {
        Object.assign(this.state.spec, { domain, date_field });
        return this.describe(model, id);
    }

    /** Pieces with contents of their own, that do not need data of Odoo. */
    selectOwn(type) {
        this.state.isChoosingModel = false;
        this.state.description = null;
        this.state.sourceId = false;
        Object.assign(this.state.spec, EMPTY_SPEC, { piece_type: type, compare: false });
        const color = this.getOption("color");
        this.state.spec.options = color ? { color } : {};
        this.updateTitle();
    }

    ownTypes() {
        return pieceTypes.getEntries().filter(([, { source }]) => source === "own");
    }

    isOwn() {
        return this.definition().source === "own";
    }

    definition() {
        return pieceTypes.get(this.state.spec.piece_type);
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
        const { spec, description } = this.state;
        const { needs, hasLimit, source } = pieceTypes.get(type);
        spec.piece_type = type;
        spec.shares_total = Boolean(spec.shares_total) && source === "total";
        spec.compare = type === "kpi" ? "previous" : false;
        spec.sort = this.selectedGroup()?.type === "date" ? "group" : "value";
        if (hasLimit === false) {
            spec.limit = 0;
        }
        if (needs !== "groupby2") {
            spec.groupby2 = false;
        } else if (!spec.groupby2) {
            const others = this.otherGroups();
            spec.groupby2 = (others.find((group) => group.type !== "date") || others[0]).id;
        }
        if (needs !== "measure2") {
            spec.measure2 = false;
        } else if (!spec.measure2) {
            spec.measure2 = (description.measures.find(({ id }) => id !== spec.measure) || description.measures[0]).id;
        }
    }

    otherGroups() {
        return this.state.description.groups.filter(({ id }) => id !== this.state.spec.groupby);
    }

    hasOption(name) {
        return this.definition().options.includes(name);
    }

    /** Only what someone chose is stored: the rest follows its type. */
    setOption(name, value) {
        const { [name]: _previous, ...options } = this.state.spec.options || {};
        this.state.spec.options = value === undefined ? options : { ...options, [name]: value };
    }

    getOption(name) {
        return this.state.spec.options?.[name];
    }

    /** Also in what has no chart, if the board shows the color somewhere else. */
    hasColor() {
        const { style, hasIcons, hasTrends } = this.props;
        return this.hasOption("color") || style !== "plain" || hasIcons || (hasTrends && this.state.spec.piece_type === "kpi");
    }

    look() {
        return getLook(this.props.isDark, this.props.style, this.getOption("color"), this.definition().source === "total");
    }

    getQuery() {
        const { trend: _trend, ...query } = this.props.query;
        return this.props.hasTrends && this.state.spec.piece_type === "kpi" ? { ...query, trend: true } : query;
    }

    hasLabels() {
        return this.getOption("labels") ?? Boolean(this.definition().hasLabels);
    }

    selectGoal(ev) {
        // Empty or half written: no goal
        this.state.spec.goal = ev.target.valueAsNumber || 0;
    }

    canCompare() {
        return Boolean(this.definition().canCompare?.(this.selectedGroup()));
    }

    selectedGroup() {
        return this.state.description?.groups?.find((group) => group.id === this.state.spec.groupby);
    }

    suggestedType() {
        return suggestType(this.selectedGroup());
    }

    availableTypes() {
        const { groupby, piece_type } = this.state.spec;
        const group = this.selectedGroup();
        const { groups, measures } = this.state.description;
        return pieceTypes.getEntries().filter(([type, { source, needs, isOffered }]) => {
            if (type === piece_type) {
                return true;
            }
            if (!groupby) {
                return source === "total";
            }
            if ((needs === "groupby2" && groups.length < 2) || (needs === "measure2" && measures.length < 2)) {
                return false;
            }
            return source === "rows" && Boolean(group) && (!isOffered || isOffered(group));
        });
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
        return Boolean(this.state.spec.model) && !this.state.sourceId;
    }

    updateTitle() {
        if (this.state.hasOwnTitle) {
            return;
        }
        if (this.isOwn()) {
            this.state.spec.name = this.definition().label.toString();
            return;
        }
        if (!this.state.description) {
            return;
        }
        const { description, spec } = this.state;
        const source = this.props.sources.find(({ id }) => id === this.state.sourceId)?.label || description.label;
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

    /** The dates of the period, the suggested one first. An empty one is what the server chooses. */
    dateChoices() {
        const { dates, main_date, catalog_date } = this.state.description;
        const { date_field, groupby } = this.state.spec;
        const main = groupby && groupby.includes(":") ? groupby.split(":")[0] : main_date;
        const getLabel = (name) => dates.find(({ id }) => id === name)?.label || name;
        const suggested = catalog_date
            ? { id: catalog_date, label: getLabel(catalog_date), isSuggested: true }
            : { id: "", label: getLabel(main), isSuggested: true };
        const choices = [suggested, ...dates.filter(({ id }) => id !== suggested.id)];
        if (catalog_date && !date_field) {
            choices.push({ id: "", label: getLabel(main) });
        }
        return choices;
    }

    editFilter() {
        this.dialog.add(DomainSelectorDialog, {
            resModel: this.state.spec.model,
            domain: this.state.spec.domain,
            onConfirm: (domain) => {
                this.state.spec.domain = domain;
                this.state.sourceId = this.findSource(this.state.spec)?.id || false;
            },
        });
    }

    async preview() {
        const spec = pick(this.state.spec, DATA_FIELDS);
        this.state.data = undefined;
        try {
            this.state.data = await this.keepLast.add(this.orm.call("sapphire.piece", "preview_data", [spec, this.getQuery()]));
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
