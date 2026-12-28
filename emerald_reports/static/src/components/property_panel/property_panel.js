// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { PAGE_FORMATS, SECTION_LABELS, SPECIAL_FIELDS } from "../../core/report_design";
import { fromCm, toCm } from "../../core/units";

/** Edits the selected object or section, or the page when nothing is selected. */
export class PropertyPanel extends Component {
    static template = "emerald_reports.PropertyPanel";

    props = useProps({
        design: t.object(),
    });

    pageFormats = PAGE_FORMATS;
    sectionLabels = SECTION_LABELS;
    toCm = toCm;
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

    onFontSizeChange(ev, { style }) {
        const value = this.readNumber(ev, style.font_size, { min: 4, max: 96 });
        if (value !== null) {
            style.font_size = value;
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
