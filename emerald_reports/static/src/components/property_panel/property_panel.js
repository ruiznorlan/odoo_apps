// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import {
    DATE_TYPES,
    NUMERIC_TYPES,
    OPERATIONS,
    PAGE_FORMATS,
    SPECIAL_FIELDS,
} from "../../core/report_design";
import { DataPanel } from "../data_panel/data_panel";
import { fromCm, toCm } from "../../core/units";

/** Edits the selected object or section, or the page when nothing is selected. */
export class PropertyPanel extends Component {
    static template = "emerald_reports.PropertyPanel";
    static components = { DataPanel };

    props = useProps({
        design: t.object(),
        resModel: t.string(),
    });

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
        this.notification = useService("notification");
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

    canGrow({ type }, section) {
        return ["text", "field"].includes(type) && !["page_header", "page_footer"].includes(section.type);
    }

    /** Operations allowed by the type of the field. */
    getOperations({ field }) {
        const type = this.design.fieldTypes[field];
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

    onAddSummaries(ev, element) {
        if (ev.target.value) {
            this.design.addSummaries(element, ev.target.value);
            this.notification.add(_t("Summary added to the footers"), { type: "success" });
            ev.target.value = "";
        }
    }

    getElementTitle({ type, field, special }) {
        switch (type) {
            case "text":
                return _t("Text");
            case "line":
                return _t("Line");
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
        const previous = toCm(this.design.state.definition.page[margin]);
        const value = this.readNumber(ev, previous, { max: 10 });
        if (value !== null) {
            this.updatePage(ev, { [margin]: fromCm(value) }, previous);
        }
    }

    updatePage(ev, values, previous) {
        if (!this.design.updatePage(values)) {
            ev.target.value = previous;
            this.notification.add(_t("The margins leave no room to print."), { type: "warning" });
        }
    }
}
