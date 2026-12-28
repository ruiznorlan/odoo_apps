// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { computed, proxy, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { clamp } from "@web/core/utils/numbers";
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

/** Field types that can be printed, with the initial width of their column */
export const FIELD_WIDTHS = {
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

const DEFAULT_FONT_SIZE = 10;
const DEFAULT_HEIGHT = 13;
const GAP = 6;

const DEFAULT_STYLE = {
    font_size: DEFAULT_FONT_SIZE,
    bold: false,
    italic: false,
    underline: false,
    color: "#000000",
    align: "left",
};

/** Report being designed: its definition, the selection and the operations on them. */
export class ReportDesign {
    /** @type {{ sectionKey: string, elementId?: string } | null} */
    selection = signal(null);
    /** Description of the field paths, for display only */
    fieldLabels = proxy({});
    fieldTypes = proxy({});
    savedDefinition = signal("");

    constructor(definition) {
        this.state = proxy({ definition });
        this.markAsSaved();
    }

    isDirty = computed(() => this.serialize() !== this.savedDefinition());

    contentWidth = computed(() => this.getContentSize(this.state.definition.page).width);

    selectedSection = computed(() => {
        const selection = this.selection();
        return selection ? this.getSection(selection.sectionKey) : null;
    });

    selectedElement = computed(() => {
        const elementId = this.selection()?.elementId;
        return this.selectedSection()?.elements.find(({ id }) => id === elementId) || null;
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
        if (width < MIN_PRINTABLE_LENGTH || height < MIN_PRINTABLE_LENGTH) {
            return false;
        }
        Object.assign(this.state.definition.page, values);
        for (const { elements } of this.state.definition.sections) {
            for (const element of elements) {
                element.width = Math.min(element.width, width);
                element.x = roundPoints(Math.min(element.x, width - element.width));
            }
        }
        return true;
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

    select(sectionKey, elementId) {
        this.selection.set(sectionKey ? { sectionKey, elementId } : null);
    }

    /**
     * @param {{ kind: string, name?: string, label?: string, fieldType?: string }} item
     * @param {string} sectionKey
     * @param {{ x: number, y: number }} [position] next to the last object by default
     */
    addItem(item, sectionKey, position) {
        const section = this.getSection(sectionKey);
        const element = this.createElement(item);
        if (!position) {
            const ends = section.elements.map(({ x, width }) => x + width);
            position = { x: ends.length ? Math.max(...ends) + GAP : 0, y: 0 };
        }
        this.placeElement(element, section, position);
        section.elements.push(element);
        if (item.kind === "field" && sectionKey === "detail") {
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
        if (kind === "field") {
            element.field = name;
            element.width = FIELD_WIDTHS[fieldType];
            element.style.align = NUMERIC_TYPES.includes(fieldType) ? "right" : "left";
        } else if (kind === "special") {
            element.special = name;
            element.width = SPECIAL_FIELDS[name].width;
            element.style.align = SPECIAL_FIELDS[name].align || "left";
        } else if (kind === "text") {
            element.text = _t("Text").toString();
        } else if (kind === "line") {
            element.width = this.contentWidth();
            element.height = 0.75;
        }
        return element;
    }

    /** A field dropped in the details gets its title in the page header. */
    addColumnTitle(element, label) {
        const pageHeader = this.getSection("page_header");
        pageHeader.elements.push({
            ...element,
            id: this.generateId(),
            type: "text",
            field: undefined,
            text: label,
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

    moveElement(elementId, sectionKey, position) {
        const origin = this.state.definition.sections.find(({ elements }) =>
            elements.some(({ id }) => id === elementId)
        );
        const target = this.getSection(sectionKey);
        const index = origin.elements.findIndex(({ id }) => id === elementId);
        const element = origin.elements[index];
        this.placeElement(element, target, position);
        if (origin !== target) {
            origin.elements.splice(index, 1);
            target.elements.push(element);
        }
        this.adaptElement(element, target);
        this.select(sectionKey, elementId);
    }

    placeElement(element, section, { x, y }) {
        element.width = Math.min(element.width, this.contentWidth());
        element.x = roundPoints(clamp(snap(x), 0, this.contentWidth() - element.width));
        element.y = roundPoints(clamp(snap(y), 0, Math.max(0, section.height - element.height)));
        this.fitSection(section);
    }

    setPosition(element, section, { x = element.x, y = element.y }) {
        element.x = roundPoints(clamp(x, 0, this.contentWidth() - element.width));
        element.y = roundPoints(clamp(y, 0, MAX_LENGTH - element.height));
        this.fitSection(section);
    }

    resizeElement(element, section, { width = element.width, height = element.height }) {
        element.width = roundPoints(clamp(width, 0.25, this.contentWidth() - element.x));
        element.height = roundPoints(clamp(height, 0.25, MAX_LENGTH - element.y));
        this.fitSection(section);
    }

    removeSelectedElement() {
        const { sectionKey, elementId } = this.selection();
        const { elements } = this.getSection(sectionKey);
        elements.splice(
            elements.findIndex(({ id }) => id === elementId),
            1
        );
        this.select(sectionKey);
    }

    /** Some objects are only valid in certain sections. */
    adaptElement(element, section) {
        if (element.type === "summary" && !this.canSummarize(section)) {
            this.setOperation(element, "");
        }
        if (element.special === "group_name" && !section.group) {
            element.special = "report_name";
        }
        if (["page_header", "page_footer"].includes(section.type)) {
            delete element.can_grow;
        }
    }

    // -------------------------------------------------------------------------
    // Groups and summaries
    // -------------------------------------------------------------------------

    /** Print a summary of the field instead of its value, or its value without `operation`. */
    setOperation(element, operation) {
        if (operation) {
            element.type = "summary";
            element.operation = operation;
        } else {
            element.type = "field";
            delete element.operation;
        }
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
            this.setOperation(summary, operation);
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
