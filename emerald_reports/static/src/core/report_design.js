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

export const SECTION_LABELS = {
    report_header: _t("Report Header"),
    page_header: _t("Page Header"),
    detail: _t("Details"),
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
};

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
const NUMERIC_TYPES = ["integer", "float", "monetary"];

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
    /** @type {{ sectionType: string, elementId?: string } | null} */
    selection = signal(null);
    /** Description of the field paths, for display only */
    fieldLabels = proxy({});
    savedDefinition = signal("");

    constructor(definition) {
        this.state = proxy({ definition });
        this.markAsSaved();
    }

    isDirty = computed(() => this.serialize() !== this.savedDefinition());

    contentWidth = computed(() => this.getContentSize(this.state.definition.page).width);

    selectedSection = computed(() => {
        const selection = this.selection();
        return selection ? this.getSection(selection.sectionType) : null;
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

    getSection(type) {
        return this.state.definition.sections.find((section) => section.type === type);
    }

    select(sectionType, elementId) {
        this.selection.set(sectionType ? { sectionType, elementId } : null);
    }

    /**
     * @param {{ kind: string, name?: string, label?: string, fieldType?: string }} item
     * @param {string} sectionType
     * @param {{ x: number, y: number }} [position] next to the last object by default
     */
    addItem(item, sectionType, position) {
        const section = this.getSection(sectionType);
        const element = this.createElement(item);
        if (!position) {
            const ends = section.elements.map(({ x, width }) => x + width);
            position = { x: ends.length ? Math.max(...ends) + GAP : 0, y: 0 };
        }
        this.placeElement(element, section, position);
        section.elements.push(element);
        if (item.kind === "field" && sectionType === "detail") {
            this.addColumnTitle(element, item.label);
        }
        this.select(sectionType, element.id);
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

    moveElement(elementId, sectionType, position) {
        const origin = this.state.definition.sections.find(({ elements }) =>
            elements.some(({ id }) => id === elementId)
        );
        const target = this.getSection(sectionType);
        const index = origin.elements.findIndex(({ id }) => id === elementId);
        const element = origin.elements[index];
        this.placeElement(element, target, position);
        if (origin !== target) {
            origin.elements.splice(index, 1);
            target.elements.push(element);
        }
        this.select(sectionType, elementId);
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
        const { sectionType, elementId } = this.selection();
        const { elements } = this.getSection(sectionType);
        elements.splice(
            elements.findIndex(({ id }) => id === elementId),
            1
        );
        this.select(sectionType);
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
