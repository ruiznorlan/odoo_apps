// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { computed, proxy, signal, untrack } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { clamp } from "@web/core/utils/numbers";
import { getParameterFieldType } from "./parameters";
import { roundPoints, snap } from "./units";

/** Must match PAGE_FORMATS in engine/definition.py */
export const PAGE_FORMATS = {
    letter: { label: _t("Letter"), width: 612, height: 792 },
    legal: { label: _t("Legal"), width: 612, height: 1008 },
    a4: { label: "A4", width: 595.28, height: 841.89 },
    a5: { label: "A5", width: 419.53, height: 595.28 },
};

const SECTION_LABELS = {
    report_header: _t("Report Header"),
    page_header: _t("Page Header"),
    group_header: _t("Group Header"),
    detail: _t("Details"),
    group_footer: _t("Group Footer"),
    report_footer: _t("Report Footer"),
    page_footer: _t("Page Footer"),
};

export const SPECIAL_FIELDS = {
    page_n_of_m: { label: _t("Page N of M"), width: 100, align: "right" },
    page_number: { label: _t("Page Number"), width: 50, align: "right" },
    page_count: { label: _t("Total Page Count"), width: 50, align: "right" },
    record_number: { label: _t("Record Number"), width: 50, align: "right" },
    record_count: { label: _t("Total Record Count"), width: 50, align: "right" },
    print_date: { label: _t("Print Date"), width: 80 },
    print_time: { label: _t("Print Time"), width: 60 },
    report_name: { label: _t("Report Name"), width: 250 },
    company_name: { label: _t("Company"), width: 200 },
    user_name: { label: _t("User"), width: 150 },
    group_name: { label: _t("Group Name"), width: 250 },
};

export const OPERATIONS = {
    sum: _t("Sum"),
    count: _t("Count"),
    average: _t("Average"),
    minimum: _t("Minimum"),
    maximum: _t("Maximum"),
};

export const INTERVALS = {
    day: _t("Day"),
    week: _t("Week"),
    month: _t("Month"),
    quarter: _t("Quarter"),
    year: _t("Year"),
};

export const MAX_GROUPS = 5;
/** Must match MAX_ALERTS in engine/definition.py */
export const MAX_ALERTS = 10;

/** Must match DATE_FORMATS in engine/formats.py. Shown with an example, see the property panel. */
export const DATE_FORMATS = ["short", "medium", "long", "full", "month_year", "year", "iso"];

export const IMAGE_SOURCES = {
    file: _t("Uploaded file"),
    company_logo: _t("Company logo"),
};

export const BARCODE_SYMBOLOGIES = {
    qr: "QR",
    code128: "Code 128",
    code39: "Code 39",
    ean13: "EAN-13",
    ean8: "EAN-8",
    upca: "UPC-A",
    itf: "ITF",
};

export const CHART_KINDS = {
    bar: _t("Bars"),
    horizontal_bar: _t("Horizontal bars"),
    line: _t("Lines"),
    area: _t("Areas"),
    pie: _t("Pie"),
};

/** Objects that summarize the records of their section on their own */
export const PIVOT_TYPES = ["chart", "crosstab"];

/** Objects that take the whole width when they are added */
const BLOCK_TYPES = [...PIVOT_TYPES, "subreport"];
const PAGE_SECTIONS = ["page_header", "page_footer"];

/** Must match MAX_COLUMNS in engine/definition.py */
export const MAX_COLUMNS = 10;

/** Return the fields that an object uses, besides its own one and the ones of its text. */
export function getOtherFields({ type, category, series, value, rows, column, values, links }) {
    if (type === "subreport") {
        return links.map((link) => link.value);
    }
    if (!PIVOT_TYPES.includes(type)) {
        return [];
    }
    const items = type === "chart" ? [category, series, value] : [...rows, column, ...values];
    return items.filter(Boolean).map(({ field }) => field);
}

/** Where the definition keeps the names with each prefix */
const NAMED_ITEMS = { "@": "formulas", "?": "parameters", "#": "running_totals" };

/** Whether a path is a field of the source: not a formula, a parameter nor a running total. */
export function isField(path) {
    return !(path[0] in NAMED_ITEMS);
}

/** The braces of a text enclose a field. */
export function escapeText(text) {
    return text.replaceAll("{", "{{").replaceAll("}", "}}");
}

/** Return a valid name for a formula, as similar as possible. Must match FORMULA_NAME_RE. */
export function toFormulaName(name) {
    return name
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .trim()
        .replace(/\W+/g, "_")
        .replace(/^[\d_]+/, "")
        .slice(0, 64);
}

/** Field types that can be printed, with the initial width of their column */
export const FIELD_WIDTHS = {
    binary: 60,
    boolean: 40,
    char: 130,
    date: 65,
    datetime: 100,
    float: 70,
    integer: 50,
    many2one: 150,
    monetary: 85,
    selection: 80,
    text: 200,
};
export const NUMERIC_TYPES = ["integer", "float", "monetary"];
export const DATE_TYPES = ["date", "datetime"];
const SUMMARY_SECTIONS = ["report_header", "group_header", "group_footer", "report_footer"];

/** Identifies a section: its type, or its type and its group. */
export function getSectionKey({ type, group }) {
    return group ? `${type}:${group}` : type;
}

/** Must match MAX_LENGTH in engine/definition.py */
const MAX_LENGTH = 2000;
const MIN_PRINTABLE_LENGTH = 36;

/** Distance in points at which an object sticks to the edges of the others */
const GUIDE_DISTANCE = 3;
/** Sections with the titles and the summaries of the columns of the details */
const COLUMN_SECTIONS = ["page_header", "group_header", "group_footer", "report_footer"];
const MAX_HISTORY = 100;

const DEFAULT_FONT_SIZE = 10;
const DEFAULT_HEIGHT = 13;
const IMAGE_SIZE = 56.69; // 2 cm
const BOX_WIDTH = 141.73;
const CHART_HEIGHT = 170;
const SUBREPORT_HEIGHT = 28.35; // 1 cm
const GAP = 6;

const DEFAULT_STYLE = {
    font_size: DEFAULT_FONT_SIZE,
    bold: false,
    italic: false,
    underline: false,
    color: "#000000",
    align: "left",
    background: null,
    border_width: 0,
    border_color: "#000000",
};

/** Report being designed: its definition, the selection and the operations on them. */
export class ReportDesign {
    /** @type {{ sectionKey: string, elementIds: string[] } | null} */
    selection = signal(null);
    /** Description of the field paths, for display only */
    fieldLabels = proxy({});
    fieldTypes = proxy({});
    savedDefinition = signal("");
    zoom = signal(100);
    /** Whether the title and the summaries of a column follow its field */
    movesColumns = signal(true);
    /** Position of the vertical guide shown while an object is dragged */
    guide = signal(null);
    /** Style to apply to the next object clicked */
    copiedStyle = signal(null);
    canUndo = signal(false);
    canRedo = signal(false);
    /** Changes in progress, such as typing a text, are recorded together at the end */
    isChanging = () => false;
    clipboard = [];
    /** Reports that can be placed in this one, see get_available_subreports in the server */
    subreports = signal([]);
    /** Fields of the model or columns of the query, to have something to begin with */
    availableFields = [];

    constructor(definition) {
        this.state = proxy({ definition });
        this.markAsSaved();
        this.history = [this.savedDefinition()];
        this.historyIndex = 0;
    }

    isDirty = computed(() => this.serialize() !== this.savedDefinition());

    contentWidth = computed(() => this.getContentSize(this.state.definition.page).width);

    /** Width of each column of the details. As detail_width in engine/definition.py */
    detailWidth = computed(() => {
        const { columns = 1, column_gap: gap = 0 } = this.state.definition.page;
        return roundPoints((this.contentWidth() - gap * (columns - 1)) / columns);
    });

    getSectionWidth({ type }) {
        return type === "detail" ? this.detailWidth() : this.contentWidth();
    }

    selectedSection = computed(() => {
        const selection = this.selection();
        return selection ? this.getSection(selection.sectionKey) : null;
    });

    /** Selected objects. The last one is the reference to align the others. */
    selectedElements = computed(() =>
        (this.selection()?.elementIds || []).map((id) => this.find(id)?.element).filter(Boolean)
    );

    selectedElement = computed(() => {
        const elements = this.selectedElements();
        return elements.length === 1 ? elements[0] : null;
    });

    serialize() {
        return JSON.stringify(this.state.definition);
    }

    markAsSaved() {
        this.savedDefinition.set(this.serialize());
    }

    discard() {
        this.selection.set(null);
        this.state.definition = JSON.parse(this.savedDefinition());
    }

    // -------------------------------------------------------------------------
    // History
    // -------------------------------------------------------------------------

    /** Called after each change of the definition. */
    recordChange() {
        const serialized = this.serialize();
        untrack(() => {
            if (!this.isChanging()) {
                this.record(serialized);
            }
        });
    }

    record(serialized = this.serialize()) {
        if (serialized !== this.history[this.historyIndex]) {
            this.history.splice(this.historyIndex + 1);
            this.history.push(serialized);
            this.history.splice(0, this.history.length - MAX_HISTORY);
            this.historyIndex = this.history.length - 1;
            this.updateHistoryState();
        }
    }

    updateHistoryState() {
        this.canUndo.set(this.historyIndex > 0);
        this.canRedo.set(this.historyIndex < this.history.length - 1);
    }

    undo() {
        this.record();
        this.goToHistory(this.historyIndex - 1);
    }

    redo() {
        this.record();
        this.goToHistory(this.historyIndex + 1);
    }

    goToHistory(index) {
        if (index < 0 || index >= this.history.length) {
            return;
        }
        this.historyIndex = index;
        this.state.definition = JSON.parse(this.history[index]);
        this.updateHistoryState();
        // Keep the selection of what still exists
        const selection = this.selection();
        if (selection) {
            const ids = selection.elementIds.filter((id) => this.find(id));
            const sectionKey = ids.length
                ? getSectionKey(this.find(ids.at(-1)).section)
                : selection.sectionKey;
            this.selection.set(
                this.getSection(sectionKey) ? { sectionKey, elementIds: ids } : null
            );
        }
    }

    getContentSize({ format, orientation, ...margins }) {
        const { width, height } = PAGE_FORMATS[format];
        const [paperWidth, paperHeight] =
            orientation === "landscape" ? [height, width] : [width, height];
        return {
            width: roundPoints(paperWidth - margins.margin_left - margins.margin_right),
            height: roundPoints(paperHeight - margins.margin_top - margins.margin_bottom),
        };
    }

    /**
     * Change the paper or the margins, and move the objects that would be left out.
     *
     * @returns {boolean} whether there is room to print with those values
     */
    updatePage(values) {
        const page = { ...this.state.definition.page, ...values };
        const { width, height } = this.getContentSize(page);
        const { columns = 1, column_gap: gap = 0 } = page;
        const detailWidth = roundPoints((width - gap * (columns - 1)) / columns);
        if (Math.min(width, detailWidth, height) < MIN_PRINTABLE_LENGTH) {
            return false;
        }
        Object.assign(this.state.definition.page, values);
        for (const { type, elements } of this.state.definition.sections) {
            const available = type === "detail" ? detailWidth : width;
            for (const element of elements) {
                element.width = Math.min(element.width, available);
                element.x = roundPoints(Math.min(element.x, available - element.width));
            }
        }
        return true;
    }

    // -------------------------------------------------------------------------
    // Parameters, formulas and running totals
    // -------------------------------------------------------------------------

    /**
     * Add a formula, or change the one called `previousName`.
     *
     * @param {{ name: string, text: string, type: string }} formula
     */
    setFormula({ name, text, type }, previousName) {
        this.setItem("@", { name, text }, previousName);
        this.fieldTypes[`@${name}`] = type;
        // Their type can depend on the one of the formula
        this.loadNames();
    }

    /** Add a parameter, or change the one called `previousName`, with the fields that it filters. */
    setParameter(parameter, rules, previousName) {
        this.setItem("?", parameter, previousName);
        const { data } = this.state.definition;
        data.rules = [...data.rules.filter((rule) => rule.parameter !== parameter.name), ...rules];
        this.loadNames();
    }

    setRunningTotal(total, previousName) {
        this.setItem("#", total, previousName);
        this.loadNames();
    }

    /** Set the labels and the types of the parameters and of the running totals. */
    loadNames() {
        const { formulas, parameters, running_totals: totals } = this.state.definition;
        for (const { name } of formulas) {
            this.fieldLabels[`@${name}`] = name;
        }
        for (const parameter of parameters) {
            this.fieldLabels[`?${parameter.name}`] = parameter.label;
            this.fieldTypes[`?${parameter.name}`] = getParameterFieldType(parameter);
        }
        for (const { name, field, operation } of totals) {
            const type = this.fieldTypes[field];
            this.fieldLabels[`#${name}`] = name;
            this.fieldTypes[`#${name}`] =
                operation === "count" ? "integer" : operation === "average" && type === "integer" ? "float" : type;
        }
    }

    setItem(prefix, item, previousName) {
        if (previousName && previousName !== item.name) {
            this.rename(prefix, previousName, item.name);
        }
        const items = this.state.definition[NAMED_ITEMS[prefix]];
        const index = items.findIndex(({ name }) => name === item.name);
        items.splice(index < 0 ? items.length : index, index < 0 ? 0 : 1, item);
    }

    /** Change a name in everything that uses it. */
    rename(prefix, previousName, name) {
        const replace = (content) =>
            content
                .replace(
                    new RegExp(`(\\{\\s*[${prefix}])${previousName}(?=(\\.(from|to))?\\s*\\})`, "g"),
                    `$1${name}`
                )
                .replace(new RegExp(`("(?:field|value)":"[${prefix}])${previousName}(?=(\\.(from|to))?")`, "g"), `$1${name}`);
        const definition = JSON.parse(replace(this.serialize()));
        definition[NAMED_ITEMS[prefix]].find((item) => item.name === previousName).name = name;
        if (prefix === "?") {
            for (const item of [...definition.data.rules, ...definition.parameters]) {
                for (const key of ["parameter", "parent"]) {
                    if (item[key] === previousName) {
                        item[key] = name;
                    }
                }
            }
        }
        this.state.definition = definition;
        this.clipboard = this.clipboard.map((copied) => ({
            ...copied,
            element: replace(copied.element),
        }));
    }

    /** Whether something else uses a name. The fields that a parameter filters do not count. */
    isNameUsed(prefix, name) {
        // The translations only have what their texts use
        const definition = { ...JSON.parse(this.serialize()), translations: {} };
        const key = NAMED_ITEMS[prefix];
        definition[key] = definition[key].filter((item) => item.name !== name);
        return (
            this.usesName(JSON.stringify(definition), prefix, name) ||
            (prefix === "?" && definition.parameters.some(({ parent }) => parent === name))
        );
    }

    /** Whether a part of the definition, as JSON, uses a name. */
    usesName(content, prefix, name) {
        return new RegExp(`(\\{\\s*|"(?:field|value)":")[${prefix}]${name}(\\.(from|to))?(\\s*\\}|")`).test(content);
    }

    removeName(prefix, name) {
        const { definition } = this.state;
        const key = NAMED_ITEMS[prefix];
        definition[key] = definition[key].filter((item) => item.name !== name);
        if (prefix === "?") {
            definition.data.rules = definition.data.rules.filter(({ parameter }) => parameter !== name);
        }
        // A copied object could still use it
        this.clipboard = this.clipboard.filter(({ element }) => !this.usesName(element, prefix, name));
    }

    /**
     * Return what can be inserted in a text or a formula, besides the fields.
     *
     * @returns {{ label: string, items: { value: string, label: string }[] }[]}
     */
    getReferences({ formula, withTotals = true } = {}) {
        const { formulas, parameters, running_totals: totals } = this.state.definition;
        const make = (prefix, name, label = name) => ({ value: `{${prefix}${name}}`, label });
        return [
            {
                label: _t("Parameters"),
                items: parameters.flatMap(({ name, label, range }) => [
                    make("?", name, label),
                    ...(range
                        ? [make("?", `${name}.from`, `${label} (${_t("from")})`), make("?", `${name}.to`, `${label} (${_t("to")})`)]
                        : []),
                ]),
            },
            {
                label: _t("Formulas"),
                items: formulas.filter(({ name }) => name !== formula).map(({ name }) => make("@", name)),
            },
            {
                label: _t("Running totals"),
                items: withTotals ? totals.map(({ name }) => make("#", name)) : [],
            },
        ].filter(({ items }) => items.length);
    }

    /** Operations allowed by the type of a field. */
    getOperations(field) {
        const type = this.fieldTypes[field];
        return Object.entries(OPERATIONS).filter(([operation]) => {
            switch (operation) {
                case "sum":
                case "average":
                    return NUMERIC_TYPES.includes(type);
                case "minimum":
                case "maximum":
                    return NUMERIC_TYPES.includes(type) || DATE_TYPES.includes(type);
            }
            return true;
        });
    }

    /** Set the formula of a property of an object or a section, or remove it without `text`. */
    setCondition(item, name, text) {
        const conditions = { ...item.conditions, [name]: text };
        if (!text) {
            delete conditions[name];
        }
        if (Object.keys(conditions).length) {
            item.conditions = conditions;
        } else {
            delete item.conditions;
        }
    }

    /** Load the label and the type of a field path. */
    async loadField(fieldService, resModel, path) {
        const [{ displayNames }, { fieldDef }] = await Promise.all([
            fieldService.loadPathDescription(resModel, path),
            fieldService.loadFieldInfo(resModel, path),
        ]);
        this.fieldLabels[path] = displayNames.join(" › ");
        this.fieldTypes[path] = fieldDef?.type;
    }

    getSection(key) {
        return this.state.definition.sections.find((section) => getSectionKey(section) === key);
    }

    getSectionLabel({ type, group }) {
        const label = SECTION_LABELS[type].toString();
        if (!group) {
            return label;
        }
        const { groups } = this.state.definition;
        const position = groups.findIndex(({ id }) => id === group);
        const { field } = groups[position];
        return `${label} ${position + 1}: ${this.fieldLabels[field] || field}`;
    }

    canSummarize({ type }) {
        return SUMMARY_SECTIONS.includes(type);
    }

    /** Whether an object can be in a section. The subreports are not repeated across the page. */
    canPlace(element, section) {
        if (PIVOT_TYPES.includes(element.type)) {
            return this.canSummarize(section);
        }
        if (element.type !== "subreport") {
            return true;
        }
        const hasColumns = section.type === "detail" && this.state.definition.page.columns > 1;
        return !PAGE_SECTIONS.includes(section.type) && (element.on_demand || !hasColumns);
    }

    /** Return an object and its section. */
    find(elementId) {
        for (const section of this.state.definition.sections) {
            const element = section.elements.find(({ id }) => id === elementId);
            if (element) {
                return { section, element };
            }
        }
        return null;
    }

    select(sectionKey, ...elementIds) {
        this.selection.set(sectionKey ? { sectionKey, elementIds } : null);
    }

    isSelected(elementId) {
        return this.selection()?.elementIds.includes(elementId) || false;
    }

    /** Add an object to the selection, or take it out. */
    toggleSelection(sectionKey, elementId) {
        const ids = this.selection()?.elementIds || [];
        if (!ids.includes(elementId)) {
            this.select(sectionKey, ...ids, elementId);
            return;
        }
        const others = ids.filter((id) => id !== elementId);
        if (others.length) {
            sectionKey = getSectionKey(this.find(others.at(-1)).section);
        }
        this.select(sectionKey, ...others);
    }

    selectAll() {
        const section = this.selectedSection() || this.getSection("detail");
        this.select(getSectionKey(section), ...section.elements.map(({ id }) => id));
    }

    /**
     * @param {{ kind: string, name?: string, label?: string, fieldType?: string }} item
     * @param {string} sectionKey
     * @param {{ x: number, y: number }} [position] next to the last object by default
     */
    addItem(item, sectionKey, position) {
        const isBlock = BLOCK_TYPES.includes(item.kind);
        if (!this.canPlace({ type: item.kind }, this.getSection(sectionKey))) {
            sectionKey = "report_footer";
            position = undefined;
        }
        const section = this.getSection(sectionKey);
        const element = this.createElement(item);
        if (isBlock && !position) {
            // They take the whole width: below the other objects
            const y = Math.max(0, ...section.elements.map((other) => other.y + other.height + GAP));
            section.height = Math.max(section.height, y + element.height);
            position = { x: 0, y };
        } else if (!position) {
            const ends = section.elements.map(({ x, width }) => x + width);
            position = { x: ends.length ? Math.max(...ends) + GAP : 0, y: 0 };
        }
        this.placeElement(element, section, position);
        if (element.type === "box") {
            // Behind what it will contain
            section.elements.unshift(element);
        } else {
            section.elements.push(element);
        }
        if (element.type === "field" && sectionKey === "detail" && !(this.state.definition.page.columns > 1)) {
            this.addColumnTitle(element, item.label);
        }
        this.select(sectionKey, element.id);
    }

    createElement({ kind, name, fieldType }) {
        const element = {
            id: this.generateId(),
            type: kind,
            x: 0,
            y: 0,
            width: 120,
            height: DEFAULT_HEIGHT,
            style: { ...DEFAULT_STYLE },
        };
        if (kind === "field" && fieldType === "binary") {
            Object.assign(element, { type: "image", source: "field", field: name });
            Object.assign(element, { width: IMAGE_SIZE, height: IMAGE_SIZE });
        } else if (kind === "field") {
            element.field = name;
            element.format = {};
            element.width = FIELD_WIDTHS[fieldType];
            element.style.align = NUMERIC_TYPES.includes(fieldType) ? "right" : "left";
        } else if (kind === "special") {
            element.special = name;
            if (name === "print_date") {
                element.format = {};
            }
            element.width = SPECIAL_FIELDS[name].width;
            element.style.align = SPECIAL_FIELDS[name].align || "left";
        } else if (kind === "text") {
            element.text = _t("Text").toString();
        } else if (kind === "line") {
            element.width = this.contentWidth();
            element.height = 0.75;
        } else if (kind === "box") {
            Object.assign(element, { width: BOX_WIDTH, height: IMAGE_SIZE });
            element.style.border_width = 0.75;
        } else if (kind === "image") {
            element.source = "company_logo";
            Object.assign(element, { width: 2 * IMAGE_SIZE, height: IMAGE_SIZE });
        } else if (kind === "barcode") {
            Object.assign(element, { symbology: "qr", text: "{:record_number}", show_text: true });
            Object.assign(element, { width: IMAGE_SIZE, height: IMAGE_SIZE });
            element.style.font_size = 8;
        } else if (kind === "subreport") {
            Object.assign(element, { report_id: null, links: [], on_demand: false, text: "" });
            Object.assign(element, { width: this.contentWidth(), height: SUBREPORT_HEIGHT });
        } else if (PIVOT_TYPES.includes(kind)) {
            this.fillPivot(element);
        }
        return element;
    }

    /** Give a new chart or cross-tab the fields that will probably be wanted. */
    fillPivot(element) {
        const used = this.state.definition.sections
            .flatMap(({ elements }) => elements)
            .filter(({ type, field }) => ["field", "summary"].includes(type) && !["@", "?", "#"].includes(field[0]))
            .map(({ field }) => field);
        const available = this.availableFields.map(({ name }) => name);
        for (const { name, label, fieldType } of this.availableFields) {
            this.fieldLabels[name] ||= label;
            this.fieldTypes[name] ||= fieldType;
        }
        const names = [...new Set([...used, ...this.state.definition.groups.map(({ field }) => field), ...available])];
        const find = (types) => names.find((name) => types.includes(this.fieldTypes[name]));
        const dateField = find(DATE_TYPES);
        const category = find(["many2one", "selection"]) || find(["char"]) || names[0];
        // The available ones include technical numbers
        const number = used.find((name) => NUMERIC_TYPES.includes(this.fieldTypes[name]));
        const value = number ? { field: number, operation: "sum" } : { field: category, operation: "count" };
        element.style.font_size = 8;
        element.width = this.contentWidth();
        const makeDimension = (field) => ({
            field,
            interval: DATE_TYPES.includes(this.fieldTypes[field]) ? "month" : null,
            direction: "asc",
        });
        if (element.type === "chart") {
            Object.assign(element, {
                kind: "bar",
                category: { ...makeDimension(dateField || category), sort: null, limit: null, others: false },
                series: null,
                value,
                title: "",
                stacked: false,
                legend: true,
                show_values: false,
                chart_color: "#257DE0",
                format: {},
                height: CHART_HEIGHT,
            });
        } else {
            Object.assign(element, {
                rows: [{ ...makeDimension(category), label: this.getFieldLabel(category) }],
                column: dateField ? makeDimension(dateField) : null,
                values: [{ ...value, format: {}, label: this.getValueLabel(value) }],
                row_totals: true,
                column_totals: true,
                label_width: null,
                column_width: null,
                header_background: "#E8F1F2",
                height: 4 * DEFAULT_HEIGHT,
            });
            Object.assign(element.style, { border_width: 0.5, border_color: "#D0D5DB" });
        }
    }

    getFieldLabel(field) {
        return (this.fieldLabels[field] || field).split(" › ").at(-1);
    }

    getValueLabel({ field, operation }) {
        return operation === "sum" ? this.getFieldLabel(field) : `${OPERATIONS[operation]}: ${this.getFieldLabel(field)}`;
    }

    /** A field dropped in the details gets its title in the page header. */
    addColumnTitle(element, label) {
        const pageHeader = this.getSection("page_header");
        pageHeader.elements.push({
            ...element,
            id: this.generateId(),
            type: "text",
            field: undefined,
            format: undefined,
            text: escapeText(label),
            y: Math.max(0, roundPoints(pageHeader.height - element.height)),
            style: { ...element.style, bold: true },
        });
        this.fitSection(pageHeader);
    }

    generateId() {
        const ids = this.state.definition.sections.flatMap(({ elements }) =>
            elements.map(({ id }) => id)
        );
        let number = ids.length + 1;
        while (ids.includes(`object_${number}`)) {
            number++;
        }
        return `object_${number}`;
    }

    /** Drop an object in a section, together with the others of the selection. */
    moveElement(elementId, sectionKey, position) {
        const { section: origin, element } = this.find(elementId);
        const target = this.getSection(sectionKey);
        const others = this.selectedElements().filter(({ id }) => id !== elementId);
        if ([element, ...others].some((item) => !this.canPlace(item, target))) {
            return;
        }
        const followers = origin === target ? this.getColumns([element, ...others]) : [];
        const { x, y } = element;
        this.placeElement(element, target, position, [element, ...others, ...followers]);

        const shift = this.clampShift([...others, ...followers], element.x - x);
        element.x = roundPoints(x + shift);
        for (const other of [...others, ...followers]) {
            other.x = roundPoints(other.x + shift);
        }
        for (const other of others) {
            if (this.find(other.id).section === origin) {
                other.y = roundPoints(clamp(other.y + element.y - y, 0, MAX_LENGTH - other.height));
                this.transferElement(other, origin, target);
            }
        }
        this.transferElement(element, origin, target);
        this.fitSection(target);
        this.select(sectionKey, ...others.map(({ id }) => id), elementId);
    }

    transferElement(element, origin, target) {
        if (origin !== target) {
            origin.elements.splice(origin.elements.indexOf(element), 1);
            target.elements.push(element);
            this.adaptElement(element, target);
        }
    }

    /** Return the horizontal movement that keeps all of the objects inside the page. */
    clampShift(elements, shift) {
        for (const { x, width } of elements) {
            shift = clamp(shift, -x, Math.max(-x, this.contentWidth() - width - x));
        }
        return shift;
    }

    /**
     * Return the titles and summaries aligned with the given fields of the details, unless
     * they are also aligned with another field that stays in its place.
     *
     * @param {Object[]} elements
     * @param {Object[]} [moved] every object that is going to move
     */
    getColumns(elements, moved = elements) {
        if (!this.movesColumns()) {
            return [];
        }
        const detail = this.getSection("detail");
        const detailFields = detail.elements.filter(({ type }) => type === "field");
        const fields = detailFields.filter((element) => elements.includes(element));
        const otherFields = detailFields.filter((element) => !moved.includes(element));
        const isAligned = (candidate) => (field) =>
            candidate.x === field.x && candidate.width === field.width;
        return this.state.definition.sections
            .filter(({ type }) => COLUMN_SECTIONS.includes(type))
            .flatMap((section) => section.elements)
            .filter(
                (candidate) =>
                    ["text", "summary"].includes(candidate.type) &&
                    !elements.includes(candidate) &&
                    fields.some(isAligned(candidate)) &&
                    !otherFields.some(isAligned(candidate))
            );
    }

    /** Move the selection a little, without sticking to the grid or to other objects. */
    nudge(dx, dy) {
        const elements = this.selectedElements();
        const shift = this.clampShift(elements, dx);
        for (const element of [...elements, ...(shift ? this.getColumns(elements) : [])]) {
            element.x = roundPoints(element.x + shift);
        }
        for (const element of elements) {
            const { section } = this.find(element.id);
            element.y = roundPoints(
                clamp(element.y + dy, 0, Math.max(0, section.height - element.height))
            );
        }
    }

    /** Make the selection a little larger, with its columns, or smaller. The lines keep their thickness. */
    grow(dx, dy) {
        const elements = this.selectedElements();
        // Before changing any of them, as they could match the columns of the others
        const columns = elements.map((element) => this.getColumns([element], elements));
        for (const [index, element] of elements.entries()) {
            const isLine = element.type === "line";
            const isHorizontal = element.width >= element.height;
            const values = {
                ...(dx && !(isLine && !isHorizontal) && { width: element.width + dx }),
                ...(dy && !(isLine && isHorizontal) && { height: element.height + dy }),
            };
            this.resizeElement(element, this.find(element.id).section, values, columns[index]);
        }
    }

    /**
     * Return where an object sticks to the edges of the others, if it is close to one.
     *
     * @returns {{ x: number, guide: number } | null}
     */
    getGuide({ width }, x, excluded) {
        const edges = [0, this.contentWidth()];
        for (const { elements } of this.state.definition.sections) {
            for (const element of elements) {
                if (!excluded.includes(element)) {
                    edges.push(element.x, element.x + element.width);
                }
            }
        }
        let best = null;
        for (const guide of edges) {
            for (const candidate of [guide, guide - width]) {
                const distance = Math.abs(candidate - x);
                if (distance <= GUIDE_DISTANCE && !(best?.distance <= distance)) {
                    best = { x: candidate, guide, distance };
                }
            }
        }
        return best;
    }

    placeElement(element, section, { x, y }, excluded = [element]) {
        const available = this.getSectionWidth(section);
        element.width = Math.min(element.width, available);
        x = this.getGuide(element, x, excluded)?.x ?? snap(x);
        element.x = roundPoints(clamp(x, 0, available - element.width));
        element.y = roundPoints(clamp(snap(y), 0, Math.max(0, section.height - element.height)));
        this.fitSection(section);
    }

    /** Move an object to a position, with its column. */
    setPosition(
        element,
        section,
        { x = element.x, y = element.y },
        columns = this.getColumns([element])
    ) {
        element.x = roundPoints(clamp(x, 0, Math.max(0, this.getSectionWidth(section) - element.width)));
        element.y = roundPoints(clamp(y, 0, MAX_LENGTH - element.height));
        for (const column of columns) {
            column.x = element.x;
        }
        this.fitSection(section);
    }

    resizeElement(
        element,
        section,
        { width = element.width, height = element.height },
        columns = this.getColumns([element])
    ) {
        element.width = roundPoints(clamp(width, 0.25, Math.max(0.25, this.getSectionWidth(section) - element.x)));
        element.height = roundPoints(clamp(height, 0.25, MAX_LENGTH - element.y));
        for (const column of columns) {
            column.width = element.width;
        }
        this.fitSection(section);
    }

    removeSelectedElements() {
        const { sectionKey, elementIds } = this.selection();
        for (const section of this.state.definition.sections) {
            if (section.elements.some(({ id }) => elementIds.includes(id))) {
                section.elements = section.elements.filter(({ id }) => !elementIds.includes(id));
            }
        }
        this.select(sectionKey);
    }

    // -------------------------------------------------------------------------
    // Several objects
    // -------------------------------------------------------------------------

    setStyle(values) {
        for (const { style } of this.selectedElements()) {
            Object.assign(style, values);
        }
    }

    /**
     * Align the selection with its last object, or give it the same size. Vertically,
     * only the objects of the same section.
     *
     * @param {"left"|"center"|"right"|"top"|"middle"|"bottom"|"width"|"height"} mode
     */
    align(mode) {
        const elements = this.selectedElements();
        const reference = elements.at(-1);
        const { section: referenceSection } = this.find(reference.id);
        // Before moving any of them, as they could match the columns of the others
        const columns = new Map(elements.map((element) => [element, this.getColumns([element], elements)]));
        for (const element of elements.slice(0, -1)) {
            const { section } = this.find(element.id);
            const isSameSection = section === referenceSection;
            switch (mode) {
                case "left":
                    this.setPosition(element, section, { x: reference.x }, columns.get(element));
                    break;
                case "center":
                    this.setPosition(
                        element,
                        section,
                        { x: reference.x + (reference.width - element.width) / 2 },
                        columns.get(element)
                    );
                    break;
                case "right":
                    this.setPosition(
                        element,
                        section,
                        { x: reference.x + reference.width - element.width },
                        columns.get(element)
                    );
                    break;
                case "width":
                case "height":
                    this.resizeElement(
                        element,
                        section,
                        { [mode]: reference[mode] },
                        columns.get(element)
                    );
                    break;
                default:
                    if (isSameSection) {
                        const factor = { top: 0, middle: 0.5, bottom: 1 }[mode];
                        this.setPosition(element, section, {
                            y: reference.y + (reference.height - element.height) * factor,
                        });
                    }
            }
        }
    }

    /**
     * Leave the same space between the selected objects of a section.
     *
     * @param {"x"|"y"} axis
     */
    distribute(axis) {
        const { section } = this.find(this.selectedElements().at(-1).id);
        const size = axis === "x" ? "width" : "height";
        const elements = this.selectedElements()
            .filter((element) => section.elements.includes(element))
            .sort((first, second) => first[axis] - second[axis]);
        if (elements.length < 3) {
            return;
        }
        const start = elements[0][axis];
        const end = elements.at(-1)[axis] + elements.at(-1)[size];
        const used = elements.reduce((total, element) => total + element[size], 0);
        const gap = (end - start - used) / (elements.length - 1);
        const columns = elements.map((element) => this.getColumns([element], elements));
        let position = start;
        for (const [index, element] of elements.entries()) {
            this.setPosition(element, section, { [axis]: position }, columns[index]);
            position += element[size] + gap;
        }
    }

    /** Move the selection in front of the other objects of its section, or behind them. */
    reorder(toFront) {
        const elements = this.selectedElements();
        for (const section of this.state.definition.sections) {
            const moved = section.elements.filter((element) => elements.includes(element));
            if (moved.length) {
                const others = section.elements.filter((element) => !elements.includes(element));
                section.elements = toFront ? [...others, ...moved] : [...moved, ...others];
            }
        }
    }

    copy() {
        this.clipboard = this.selectedElements().map((element) => ({
            sectionKey: getSectionKey(this.find(element.id).section),
            element: JSON.stringify(element),
        }));
    }

    /** Paste in the selected section or, if there is none, in the one of each object. */
    paste() {
        const selection = this.selection();
        const target = selection && !selection.elementIds.length && this.selectedSection();
        const ids = [];
        let sectionKey;
        for (const copied of this.clipboard) {
            const element = { ...JSON.parse(copied.element), id: this.generateId() };
            let section = target || this.getSection(copied.sectionKey) || this.getSection("detail");
            if (!this.canPlace(element, section)) {
                section = this.getSection("report_footer");
            }
            sectionKey = getSectionKey(section);
            if (sectionKey === copied.sectionKey) {
                // Do not hide the original
                element.x += GAP;
                element.y += GAP;
            }
            section.elements.push(element);
            const added = section.elements.at(-1);
            this.adaptElement(added, section);
            this.setPosition(added, section, element);
            ids.push(element.id);
        }
        if (ids.length) {
            this.select(sectionKey, ...ids);
        }
    }

    copyStyle() {
        this.copiedStyle.set(
            this.copiedStyle() ? null : { ...this.selectedElements().at(-1).style }
        );
    }

    /** Some objects are only valid in certain sections. */
    adaptElement(element, section) {
        if (element.type === "summary" && !this.canSummarize(section)) {
            this.setOperation(element, "");
        }
        if (element.special === "group_name" && !section.group) {
            element.special = "report_name";
        }
        if (["text", "barcode", "subreport"].includes(element.type) && !section.group) {
            element.text = element.text.replaceAll("{:group_name}", "{:report_name}");
        }
        if (["page_header", "page_footer"].includes(section.type)) {
            delete element.can_grow;
        }
        this.cleanPercentages();
    }

    // -------------------------------------------------------------------------
    // Groups and summaries
    // -------------------------------------------------------------------------

    /** Print a summary of the field instead of its value, or its value without `operation`. */
    setOperation(element, operation) {
        const kind = this.getFormatKind(element);
        if (operation) {
            element.type = "summary";
            element.operation = operation;
        } else {
            element.type = "field";
            delete element.operation;
        }
        this.cleanPercentages();
        if (this.getFormatKind(element) !== kind) {
            element.format = {};
        }
    }

    /** Return "number", "date", "datetime" or null. */
    getFormatKind({ type, field, special, operation }) {
        if (special) {
            return special === "print_date" ? "date" : null;
        }
        if (!["field", "summary"].includes(type)) {
            return null;
        }
        const fieldType = this.fieldTypes[field];
        if (operation === "count" || NUMERIC_TYPES.includes(fieldType)) {
            return "number";
        }
        return DATE_TYPES.includes(fieldType) ? fieldType : null;
    }

    /** Copy a field of the details, as a summary, below its column in every footer. */
    addSummaries(element, operation) {
        for (const section of this.state.definition.sections) {
            if (!["group_footer", "report_footer"].includes(section.type)) {
                continue;
            }
            const summary = {
                ...element,
                id: this.generateId(),
                y: 0,
                style: { ...element.style, bold: true },
            };
            delete summary.can_grow;
            // They depend on each record
            delete summary.conditions;
            this.setOperation(summary, operation);
            delete summary.percent_of;
            section.elements.push(summary);
            this.fitSection(section);
        }
    }

    addGroup(field) {
        const { groups, sections } = this.state.definition;
        const ids = groups.map(({ id }) => id);
        let number = 1;
        while (ids.includes(`group_${number}`)) {
            number++;
        }
        const id = `group_${number}`;
        groups.push({
            id,
            field,
            interval: null,
            direction: "asc",
            keep_together: false,
            repeat_header: false,
            sort: null,
            limit: null,
            others: false,
            hierarchical: false,
        });
        const detail = sections.findIndex(({ type }) => type === "detail");
        const name = this.createElement({ kind: "special", name: "group_name" });
        name.y = 2.83;
        name.style.bold = true;
        const height = DEFAULT_HEIGHT + 5.67;
        sections.splice(
            detail,
            1,
            { type: "group_header", group: id, height, elements: [name] },
            sections[detail],
            { type: "group_footer", group: id, height, elements: [] }
        );
        return groups.at(-1);
    }

    removeGroup(groupId) {
        const { definition } = this.state;
        this.selection.set(null);
        definition.groups = definition.groups.filter(({ id }) => id !== groupId);
        definition.sections = definition.sections.filter(({ group }) => group !== groupId);
        for (const total of definition.running_totals) {
            if (total.reset === groupId) {
                total.reset = null;
            }
        }
        this.cleanPercentages();
    }

    /** Return the groups that contain the one of a section, whose total can be the 100 % of its summaries. */
    getOuterGroups({ group }) {
        const { groups } = this.state.definition;
        return groups.slice(0, Math.max(groups.findIndex(({ id }) => id === group), 0));
    }

    /** Show again the amount of the summaries whose 100 % is no longer right. */
    cleanPercentages() {
        for (const section of this.state.definition.sections) {
            const allowed = ["report", ...this.getOuterGroups(section).map(({ id }) => id)];
            for (const element of section.elements) {
                if (
                    element.percent_of &&
                    (!["sum", "count"].includes(element.operation) || !allowed.includes(element.percent_of))
                ) {
                    delete element.percent_of;
                }
            }
        }
    }

    /** Move a group one level up, that is, outside the previous one. */
    raiseGroup(index) {
        const { definition } = this.state;
        const groups = [...definition.groups];
        groups.splice(index - 1, 2, groups[index], groups[index - 1]);
        const find = (type, { id }) => this.getSection(getSectionKey({ type, group: id }));
        const single = (type) => this.getSection(type);
        definition.sections = [
            single("report_header"),
            single("page_header"),
            ...groups.map((group) => find("group_header", group)),
            single("detail"),
            ...groups.toReversed().map((group) => find("group_footer", group)),
            single("report_footer"),
            single("page_footer"),
        ];
        definition.groups = groups;
        this.cleanPercentages();
    }

    resizeSection(section, height) {
        section.height = roundPoints(clamp(height, 0, MAX_LENGTH));
        this.fitSection(section);
    }

    /** A section is never shorter than its objects. */
    fitSection(section) {
        const bottoms = section.elements.map(({ y, height }) => roundPoints(y + height));
        section.height = Math.max(section.height, ...bottoms);
    }
}
