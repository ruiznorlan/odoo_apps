// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import {
    BARCODE_SYMBOLOGIES,
    DATE_FORMATS,
    FIELD_WIDTHS,
    IMAGE_SOURCES,
    MAX_COLUMNS,
    PAGE_FORMATS,
    PIVOT_TYPES,
    SPECIAL_FIELDS,
} from "../../core/report_design";
import { FileInput } from "@web/core/file_input/file_input";
import { CONDITIONS } from "../../core/formula_functions";
import { useFieldChooser } from "../column_popover/column_popover";
import { DataPanel } from "../data_panel/data_panel";
import { FormulaDialog } from "../formula_dialog/formula_dialog";
import { HighlightDialog } from "../highlight_dialog/highlight_dialog";
import { PivotPanel } from "../pivot_panel/pivot_panel";
import { SubreportPanel } from "../subreport_panel/subreport_panel";
import { fromCm, toCm } from "../../core/units";

/** Edits the selected object or section, or the page when nothing is selected. */
export class PropertyPanel extends Component {
    static template = "emerald_reports.PropertyPanel";
    static components = { DataPanel, FileInput, PivotPanel, SubreportPanel };

    props = useProps({
        design: t.object(),
        resModel: t.string(),
        columns: t.array().optional(),
        reportId: t.number(),
    });

    imageSources = IMAGE_SOURCES;
    symbologies = Object.entries(BARCODE_SYMBOLOGIES);
    pivotTypes = PIVOT_TYPES;
    maxColumns = MAX_COLUMNS;
    specialFields = Object.entries(SPECIAL_FIELDS);
    numberOptions = [
        ["thousands", _t("Thousands separator"), true],
        ["symbol", _t("Currency symbol"), true],
        ["zero_blank", _t("Hide zeros"), false],
        ["negative_red", _t("Negatives in red"), false],
    ];
    pageFormats = PAGE_FORMATS;
    toCm = toCm;
    backgroundLabel = _t("Background");
    alternateLabel = _t("Background of alternate rows");
    margins = [
        ["margin_top", _t("Top")],
        ["margin_bottom", _t("Bottom")],
        ["margin_left", _t("Left")],
        ["margin_right", _t("Right")],
    ];
    fontStyles = [
        ["bold", _t("Bold"), "B"],
        ["italic", _t("Italic"), "I"],
        ["underline", _t("Underline"), "U"],
    ];
    alignments = [
        ["left", _t("Align left")],
        ["center", _t("Align center")],
        ["right", _t("Align right")],
    ];

    setup() {
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.chooseField = useFieldChooser(() => this.props);
    }

    get design() {
        return this.props.design;
    }

    sectionOptions = [
        ["hidden", _t("Hide")],
        ["suppress_blank", _t("Hide if blank")],
        ["new_page_before", _t("New page before")],
        ["new_page_after", _t("New page after")],
    ];

    getSectionOptions({ type }) {
        return ["page_header", "page_footer"].includes(type)
            ? this.sectionOptions.slice(0, 1)
            : this.sectionOptions;
    }

    hasText({ type, on_demand: onDemand }) {
        return ["text", "barcode"].includes(type) || (type === "subreport" && onDemand);
    }

    /** The subreports have their own style, unless only their text is printed. */
    isDrawn({ type, on_demand: onDemand }) {
        return type !== "subreport" || onDemand;
    }

    canGrow({ type }, section) {
        return ["text", "field"].includes(type) && !["page_header", "page_footer"].includes(section.type);
    }

    /** Operations allowed by the type of the field. */
    getOperations({ field }) {
        return this.design.getOperations(field);
    }

    /** The parameters and the running totals are not summarized. */
    canSummarize({ type, field }) {
        return ["field", "summary"].includes(type) && !["?", "#"].includes(field[0]);
    }

    getPercentages(section) {
        return [
            ["report", _t("% of the report")],
            ...this.design
                .getOuterGroups(section)
                .map(({ id, field }) => [id, _t("% of %s", this.design.fieldLabels[field] || field)]),
        ];
    }

    onPercentageChange(ev, element) {
        if (ev.target.value) {
            element.percent_of = ev.target.value;
        } else {
            delete element.percent_of;
        }
    }

    onAddSummaries(ev, element) {
        if (ev.target.value) {
            this.design.addSummaries(element, ev.target.value);
            this.notification.add(_t("Summary added to the footers"), { type: "success" });
            ev.target.value = "";
        }
    }

    // -------------------------------------------------------------------------
    // Conditions
    // -------------------------------------------------------------------------

    /** Return the properties of an object or a section that can depend on a formula. */
    getConditions({ type, elements, on_demand: onDemand }) {
        let names;
        if (type === "subreport" && !onDemand) {
            names = ["hidden"];
        } else if (elements) {
            names = ["page_header", "page_footer"].includes(type)
                ? ["hidden", "background"]
                : ["hidden", "background", "new_page_before", "new_page_after"];
        } else if (type === "line") {
            names = ["hidden", "color"];
        } else if (["box", "image"].includes(type)) {
            names = ["hidden", "background", "border_color"];
        } else if (type === "chart") {
            names = ["hidden", "color", "background", "border_color"];
        } else if (type === "crosstab") {
            names = ["hidden", "color"];
        } else if (type === "barcode") {
            names = ["hidden", "color", "background", "border_color"];
        } else {
            names = ["hidden", "color", "background", "border_color", "bold", "italic", "underline"];
        }
        return names.map((name) => ({ name, label: CONDITIONS[name].label }));
    }

    onEditCondition(item, { name, label }) {
        const { columns, design, reportId, resModel } = this.props;
        this.dialog.add(FormulaDialog, {
            design,
            reportId,
            resModel,
            columns,
            condition: name,
            title: label.toString(),
            hint:
                CONDITIONS[name].type === "color"
                    ? _t('It must give a color, as "red" or "#C00000". An empty text keeps the one of the design.')
                    : _t("It must give true or false, as in {field} > 100."),
            text: item.conditions?.[name],
            onSave: ({ text }) => design.setCondition(item, name, text),
        });
    }

    canHighlight({ type, on_demand: onDemand }) {
        return (type !== "subreport" || onDemand) && !["line", "box", "image", "barcode", ...PIVOT_TYPES].includes(type);
    }

    onClickHighlight(element) {
        const { columns, design, resModel } = this.props;
        this.dialog.add(HighlightDialog, {
            design,
            resModel,
            columns,
            field: element.type === "field" ? element.field : undefined,
            onSave: (conditions) => {
                for (const name of ["color", "background", "bold"]) {
                    design.setCondition(element, name, conditions[name]);
                }
            },
        });
    }

    // -------------------------------------------------------------------------
    // Formats
    // -------------------------------------------------------------------------

    /** Only the values that are not the default ones are stored. */
    setFormat(element, name, value, defaultValue) {
        const format = { ...element.format, [name]: value };
        if (value === defaultValue) {
            delete format[name];
        }
        element.format = format;
    }

    getDateFormats() {
        const now = luxon.DateTime.now();
        const patterns = {
            short: luxon.DateTime.DATE_SHORT,
            medium: luxon.DateTime.DATE_MED,
            long: luxon.DateTime.DATE_FULL,
            full: luxon.DateTime.DATE_HUGE,
            month_year: { month: "long", year: "numeric" },
            year: { year: "numeric" },
        };
        return DATE_FORMATS.map((name) => [
            name,
            name === "iso" ? now.toISODate() : now.toLocaleString(patterns[name]),
        ]);
    }

    // -------------------------------------------------------------------------
    // Texts and images
    // -------------------------------------------------------------------------

    onClickInsertField(ev, element) {
        const textarea = ev.currentTarget.closest(".o_emerald_reports_text").querySelector("textarea");
        const { selectionStart, selectionEnd } = textarea;
        this.chooseField(
            ev.currentTarget,
            (path) => this.insertInText(element, `{${path}}`, selectionStart, selectionEnd),
            { filter: ({ type }) => type in FIELD_WIDTHS && type !== "binary" }
        );
    }

    onInsertSpecial(ev, element) {
        const { value } = ev.target;
        ev.target.value = "";
        if (value) {
            const textarea = ev.target.closest(".o_emerald_reports_text").querySelector("textarea");
            this.insertInText(
                element,
                value,
                textarea.selectionStart,
                textarea.selectionEnd
            );
        }
    }

    insertInText(element, reference, start, end) {
        element.text = element.text.slice(0, start) + reference + element.text.slice(end);
    }

    getSpecialFields({ group }) {
        return this.specialFields.filter(([name]) => name !== "group_name" || group);
    }

    onSourceChange(ev, element) {
        element.source = ev.target.value;
        if (element.source === "file") {
            element.attachment_id = null;
        } else {
            delete element.attachment_id;
        }
    }

    onUploadImage([file], element) {
        if (file?.error || !file?.mimetype?.startsWith("image/") || file.mimetype.includes("svg")) {
            this.notification.add(file?.error || _t("Choose a PNG, JPEG, GIF or WebP image."), {
                type: "danger",
            });
            return;
        }
        element.attachment_id = file.id;
    }

    onBorderWidthChange(ev, style) {
        const value = this.readNumber(ev, style.border_width, { max: 10 });
        if (value !== null) {
            this.design.setStyle({ border_width: value });
        }
    }

    getElementTitle({ type, field, special }) {
        switch (type) {
            case "text":
                return _t("Text");
            case "line":
                return _t("Line");
            case "box":
                return _t("Box");
            case "image":
                return field ? this.design.fieldLabels[field] || field : _t("Image");
            case "barcode":
                return _t("Barcode");
            case "chart":
                return _t("Chart");
            case "crosstab":
                return _t("Cross-tab");
            case "subreport":
                return _t("Subreport");
            case "special":
                return SPECIAL_FIELDS[special].label;
        }
        return this.design.fieldLabels[field] || field;
    }

    /** Return the typed number, or restore the previous one when it is not valid. */
    readNumber(ev, previous, { min = 0, max = Infinity } = {}) {
        const value = ev.target.valueAsNumber;
        const isValid = Number.isFinite(value) && value >= min && value <= max;
        if (!isValid) {
            ev.target.value = previous;
        }
        return isValid ? value : null;
    }

    // The object comes from the template: when the focus leaves the input because
    // another object was clicked, that one is already the selected object.

    onPositionChange(ev, element, section, axis) {
        const value = this.readNumber(ev, toCm(element[axis]));
        if (value !== null) {
            this.design.setPosition(element, section, { [axis]: fromCm(value) });
            ev.target.value = toCm(element[axis]);
        }
    }

    onSizeChange(ev, element, section, dimension) {
        const value = this.readNumber(ev, toCm(element[dimension]), { min: 0.01 });
        if (value !== null) {
            this.design.resizeElement(element, section, { [dimension]: fromCm(value) });
            ev.target.value = toCm(element[dimension]);
        }
    }

    onFontSizeChange(ev, style) {
        const value = this.readNumber(ev, style.font_size, { min: 4, max: 96 });
        if (value !== null) {
            this.design.setStyle({ font_size: value });
        }
    }

    onSectionHeightChange(ev, section) {
        const value = this.readNumber(ev, toCm(section.height));
        if (value !== null) {
            this.design.resizeSection(section, fromCm(value));
            ev.target.value = toCm(section.height);
        }
    }

    onMarginChange(ev, margin) {
        const previous = toCm(this.design.state.definition.page[margin] || 0);
        const value = this.readNumber(ev, previous, { max: 10 });
        if (value !== null) {
            this.updatePage(ev, { [margin]: fromCm(value) }, previous);
        }
    }

    onColumnsChange(ev) {
        const { columns: previous = 1 } = this.design.state.definition.page;
        const value = Math.round(this.readNumber(ev, previous, { min: 1, max: MAX_COLUMNS }) ?? previous);
        const { elements } = this.design.getSection("detail");
        if (value > 1 && elements.some(({ type, on_demand: onDemand }) => type === "subreport" && !onDemand)) {
            ev.target.value = previous;
            this.notification.add(_t("The details have a subreport: they can only have one column."), { type: "warning" });
            return;
        }
        ev.target.value = value;
        this.updatePage(ev, { columns: value }, previous);
    }

    updatePage(ev, values, previous) {
        if (!this.design.updatePage(values)) {
            ev.target.value = previous;
            this.notification.add(_t("The margins leave no room to print."), { type: "warning" });
        }
    }
}
