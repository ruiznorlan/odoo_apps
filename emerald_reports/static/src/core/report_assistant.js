// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { DATE_TYPES, FIELD_WIDTHS, NUMERIC_TYPES, PAGE_FORMATS } from "./report_design";
import { applyReportStyle } from "./report_styles";
import { fromCm, roundPoints } from "./units";

const MARGIN = 42.52; // 1.5 cm
const GAP = 6;
const TOP = 2.83;
const ROW_HEIGHT = 17.01;
const TEXT_HEIGHT = 13;
/** How much the columns can be narrowed before turning the page, and widened to fill it */
const MIN_SCALE = 0.75;
const MAX_SCALE = 1.6;
/** So that the rounding does not leave the last row of labels for the next page */
const SLACK = 1;

/** Usual sheets of labels, in centimeters */
export const LABEL_SHEETS = {
    letter_30: { format: "letter", columns: 3, rows: 10, width: 6.67, height: 2.54, gap: 0.32, top: 1.27 },
    letter_20: { format: "letter", columns: 2, rows: 10, width: 10.16, height: 2.54, gap: 0.48, top: 1.27 },
    letter_10: { format: "letter", columns: 2, rows: 5, width: 10.16, height: 5.08, gap: 0.48, top: 1.27 },
    letter_6: { format: "letter", columns: 2, rows: 3, width: 10.16, height: 8.47, gap: 0.48, top: 1.27 },
    a4_24: { format: "a4", columns: 3, rows: 8, width: 6.35, height: 3.39, gap: 0.25, top: 1.29 },
    a4_21: { format: "a4", columns: 3, rows: 7, width: 6.35, height: 3.81, gap: 0.25, top: 1.51 },
    a4_14: { format: "a4", columns: 2, rows: 7, width: 9.91, height: 3.81, gap: 0.25, top: 1.51 },
    a4_8: { format: "a4", columns: 2, rows: 4, width: 9.91, height: 6.77, gap: 0.25, top: 1.31 },
};

/**
 * Return the page for a sheet of labels, or `null` if they do not fit in the paper.
 * They are centered across it.
 */
export function getLabelPage({ format, columns, rows, width, height, gap, top }) {
    const paper = PAGE_FORMATS[format];
    const side = (paper.width - fromCm(columns * width + (columns - 1) * gap)) / 2;
    const bottom = paper.height - fromCm(top + rows * height) - SLACK;
    if (![side, bottom].every((margin) => Number.isFinite(margin) && margin >= -SLACK) || !(top >= 0) || !(gap >= 0)) {
        return null;
    }
    return {
        format,
        orientation: "portrait",
        margin_left: roundPoints(Math.max(side, 0)),
        margin_right: roundPoints(Math.max(side, 0)),
        margin_top: fromCm(top),
        margin_bottom: roundPoints(Math.max(bottom, 0)),
        columns,
        column_gap: columns > 1 ? fromCm(gap) : 0,
    };
}

/** Remove what the assistant writes. The filter, the formulas and the parameters stay. */
function clear(design) {
    const { definition } = design.state;
    design.selection.set(null);
    for (const { id } of [...definition.groups]) {
        design.removeGroup(id);
    }
    for (const type of ["page_header", "detail", "report_footer"]) {
        const section = design.getSection(type);
        Object.assign(section, { elements: [], hidden: false, background: null, height: type === "detail" ? ROW_HEIGHT : 0 });
        delete section.conditions;
        if (type !== "page_header") {
            Object.assign(section, { suppress_blank: false, new_page_before: false, new_page_after: false });
        }
    }
    design.getSection("detail").alternate_background = null;
}

/** Leave a normal page, with its title and its number, after a sheet of labels. */
function restorePage(design) {
    if (design.state.definition.page.columns > 1) {
        const margins = Object.fromEntries(["top", "bottom", "left", "right"].map((side) => [`margin_${side}`, MARGIN]));
        design.updatePage({ ...margins, columns: 1, column_gap: 0 });
    }
    const header = design.getSection("report_header");
    if (!header.elements.length) {
        const title = add(design, header, { kind: "special", name: "report_name" }, { y: 4, width: design.contentWidth(), height: 24 });
        Object.assign(title.style, { font_size: 16, bold: true });
        header.height = MARGIN;
        header.hidden = false;
    }
    const footer = design.getSection("page_footer");
    if (!footer.elements.length) {
        const number = add(design, footer, { kind: "special", name: "page_n_of_m" }, { y: 4 });
        number.x = roundPoints(design.contentWidth() - number.width);
        number.style.font_size = 8;
        footer.height = 22.68;
        footer.hidden = false;
    }
}

function add(design, section, item, values) {
    section.elements.push(Object.assign(design.createElement(item), values));
    return section.elements.at(-1);
}

/** Return the width of the columns so that they fill the page, and turn it if they are too many. */
function fitColumns(design, fields) {
    const widths = fields.map((name) => FIELD_WIDTHS[design.fieldTypes[name]] || FIELD_WIDTHS.char);
    const total = widths.reduce((sum, width) => sum + width, 0);
    const getScale = () => (design.contentWidth() - GAP * (fields.length - 1)) / total;
    if (getScale() < MIN_SCALE) {
        design.updatePage({ orientation: "landscape" });
    }
    const scale = Math.min(getScale(), MAX_SCALE);
    // Always inside the page, even if they are too narrow to be read
    return widths.map((width) => Math.max(Math.floor(width * scale * 100) / 100, 1));
}

/**
 * A list with a title for each column, groups and totals.
 *
 * @param {import("./report_design").ReportDesign} design
 * @param {{ fields: string[], groups: string[], totals: string[], style: string }} options
 */
export function buildList(design, { fields, groups, totals, style }) {
    clear(design);
    restorePage(design);
    for (const field of groups) {
        const group = design.addGroup(field);
        group.interval = DATE_TYPES.includes(design.fieldTypes[field]) ? "month" : null;
        group.repeat_header = true;
    }
    const header = design.getSection("page_header");
    const detail = design.getSection("detail");
    header.height = 22.68;
    const widths = fitColumns(design, fields);
    let x = 0;
    const summed = [];
    for (const [index, name] of fields.entries()) {
        const fieldType = design.fieldTypes[name];
        const element = add(design, detail, { kind: "field", name, fieldType }, { x: roundPoints(x), y: TOP, width: widths[index] });
        if (["char", "text", "many2one"].includes(fieldType)) {
            element.can_grow = true;
        }
        design.addColumnTitle(element, design.getFieldLabel(name));
        const title = header.elements.at(-1);
        title.y = roundPoints((header.height - TEXT_HEIGHT) / 2);
        delete title.can_grow;
        if (totals.includes(name)) {
            design.addSummaries(element, "sum");
            summed.push(element);
        }
        x += widths[index] + GAP;
    }
    const start = Math.min(...summed.map((element) => element.x));
    for (const section of design.state.definition.sections) {
        if (!["group_footer", "report_footer"].includes(section.type)) {
            continue;
        }
        section.height = summed.length ? ROW_HEIGHT + TOP : 0;
        for (const element of section.elements) {
            element.y = TOP;
        }
        // Only if there is room before the first total
        if (summed.length && start > FIELD_WIDTHS.boolean) {
            const text = section.group ? `${_t("Total")} {:group_name}` : _t("Total").toString();
            const label = add(design, section, { kind: "text" }, { y: TOP, width: roundPoints(start - GAP), text });
            label.style.bold = true;
        }
    }
    applyReportStyle(design, style);
}

/**
 * A cross-tab on its own, without the list of the records.
 *
 * @param {{ row: string, column?: string, value: string, operation: string, style: string }} options
 */
export function buildCrosstab(design, { row, column, value, operation, style }) {
    clear(design);
    restorePage(design);
    design.getSection("detail").hidden = true;
    const footer = design.getSection("report_footer");
    const makeDimension = (field) => ({
        field,
        interval: DATE_TYPES.includes(design.fieldTypes[field]) ? "month" : null,
        direction: "asc",
    });
    const summary = { field: value, operation };
    const element = add(design, footer, { kind: "crosstab" }, {
        rows: [{ ...makeDimension(row), label: design.getFieldLabel(row) }],
        column: column ? makeDimension(column) : null,
        values: [{ ...summary, format: {}, label: design.getValueLabel(summary) }],
    });
    footer.height = element.height;
    applyReportStyle(design, style);
}

/**
 * Labels: each record in one of them, with a field in each line.
 *
 * @param {{ fields: string[], sheet: Object }} options with the measures of `LABEL_SHEETS`
 */
export function buildLabels(design, { fields, sheet }) {
    clear(design);
    for (const type of ["report_header", "page_footer"]) {
        Object.assign(design.getSection(type), { elements: [], height: 0, background: null });
    }
    design.updatePage(getLabelPage(sheet));
    const detail = design.getSection("detail");
    const height = fromCm(sheet.height);
    const padding = Math.min(2 * TOP, height / 10);
    const line = Math.min((height - 2 * padding) / fields.length, 1.35 * TEXT_HEIGHT);
    for (const [index, name] of fields.entries()) {
        const element = add(design, detail, { kind: "field", name, fieldType: design.fieldTypes[name] }, {
            x: roundPoints(padding),
            y: roundPoints(padding + index * line),
            width: roundPoints(design.detailWidth() - 2 * padding),
            height: roundPoints(Math.min(line, TEXT_HEIGHT)),
        });
        element.style.align = "left";
        element.style.bold = !index;
        element.style.font_size = Math.max(4, Math.min(10, Math.floor(line / 1.3)));
    }
    detail.height = height;
}

/** Whether the report still has only what a new one has. */
export function isEmptyDesign({ state: { definition } }) {
    return !definition.groups.length && definition.sections.every(({ elements }) => elements.every(({ type }) => type === "special"));
}

export function canSum(design, field) {
    return NUMERIC_TYPES.includes(design.fieldTypes[field]);
}
