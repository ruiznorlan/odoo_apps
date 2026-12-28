// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { BARCODE_SYMBOLOGIES, CHART_KINDS, getSectionKey, OPERATIONS, SPECIAL_FIELDS } from "../../core/report_design";
import { POINTS_PER_CM } from "../../core/units";

/** Draws the sections of the report and their objects at their real size. */
export class DesignCanvas extends Component {
    static template = "emerald_reports.DesignCanvas";

    props = useProps({
        design: t.object(),
    });

    getSectionKey = getSectionKey;

    get design() {
        return this.props.design;
    }

    getRulerMarks(points) {
        return Array.from({ length: Math.floor(points / POINTS_PER_CM) + 1 }, (_, cm) => cm);
    }

    isSectionSelected(section) {
        const selection = this.design.selection();
        return selection?.sectionKey === getSectionKey(section) && !selection.elementIds.length;
    }

    getElementLabel(element) {
        switch (element.type) {
            case "text":
                return element.text;
            case "barcode":
                return `${BARCODE_SYMBOLOGIES[element.symbology]}: ${element.text}`;
            case "chart": {
                const { category, kind, title, value } = element;
                return `${title || CHART_KINDS[kind]} (${this.design.getValueLabel(value)} / ${this.design.getFieldLabel(category.field)})`;
            }
            case "crosstab": {
                const fields = [...element.rows, element.column].filter(Boolean);
                const values = element.values.map((value) => value.label || this.design.getValueLabel(value));
                return `${fields.map(({ field }) => this.design.getFieldLabel(field)).join(" × ")}: ${values.join(", ")}`;
            }
            case "subreport": {
                const name = this.design.subreports().find(({ id }) => id === element.report_id)?.name;
                return element.on_demand && element.text ? element.text : _t("Subreport: %s", name || _t("not chosen"));
            }
            case "field":
                return this.design.fieldLabels[element.field] || element.field;
            case "summary": {
                const label = this.design.fieldLabels[element.field] || element.field;
                return `${OPERATIONS[element.operation]}: ${label}${element.percent_of ? " (%)" : ""}`;
            }
            case "image":
                return element.source === "field"
                    ? this.design.fieldLabels[element.field] || element.field
                    : "";
            case "special":
                return SPECIAL_FIELDS[element.special].label;
        }
        return "";
    }

    /** Return the icon of the objects whose content is only seen in the preview. */
    getElementIcon({ type, kind, symbology }) {
        switch (type) {
            case "barcode":
                return symbology === "qr" ? "qr_code" : "barcode";
            case "chart":
                return kind === "pie" ? "pie_chart" : "bar_chart";
            case "crosstab":
                return "table_chart";
        }
        return null;
    }

    /** Return a length of the paper in the current zoom, as CSS. */
    toCss(points) {
        return `${(points * this.design.zoom()) / 100}pt`;
    }

    /** Return where the other columns of the details go. */
    getOtherColumns({ type }) {
        const { columns = 1, column_gap: gap = 0 } = this.design.state.definition.page;
        const width = this.design.detailWidth();
        return type === "detail" ? Array.from({ length: columns - 1 }, (_, index) => ({ x: (index + 1) * (width + gap), width })) : [];
    }

    getSectionStyle({ height, background }) {
        const color = background ? `background-color: ${background};` : "";
        return `width: ${this.toCss(this.design.contentWidth())}; height: ${this.toCss(height)}; ${color}`;
    }

    /** Return the address of the images that are the same in all of the records. */
    getImageUrl({ source, attachment_id: attachmentId }) {
        if (source === "company_logo") {
            return `/web/image/res.company/${user.activeCompany.id}/logo`;
        }
        return source === "file" && attachmentId ? `/web/image/${attachmentId}` : null;
    }

    getElementStyle({ type, x, y, width, height, style }) {
        const box = [
            `left: ${this.toCss(x)};`,
            `top: ${this.toCss(y)};`,
            `width: ${this.toCss(width)};`,
            `height: ${this.toCss(height)};`,
        ].join(" ");
        if (type === "line") {
            return `${box} background-color: ${style.color};`;
        }
        return [
            box,
            `font-size: ${this.toCss(style.font_size)};`,
            `font-weight: ${style.bold ? 700 : 400};`,
            `font-style: ${style.italic ? "italic" : "normal"};`,
            `text-decoration: ${style.underline ? "underline" : "none"};`,
            `text-align: ${style.align};`,
            `color: ${style.color};`,
            style.background ? `background-color: ${style.background};` : "",
            style.border_width
                ? `border: ${this.toCss(style.border_width)} solid ${style.border_color};`
                : "",
            // As get_padding in engine/text_layout.py
            style.border_width || style.background ? `padding: 0 ${this.toCss(2)};` : "",
        ].join(" ");
    }

    onElementPointerDown(ev, section, element) {
        const style = this.design.copiedStyle();
        if (style) {
            this.design.select(getSectionKey(section), element.id);
            this.design.setStyle(style);
            this.design.copiedStyle.set(null);
        } else if (ev.ctrlKey || ev.metaKey || ev.shiftKey) {
            this.design.toggleSelection(getSectionKey(section), element.id);
        } else if (!this.design.isSelected(element.id)) {
            this.design.select(getSectionKey(section), element.id);
        }
    }

    onElementClick(ev, section, element) {
        // Not after a drag, that moves the whole selection
        if (!ev.ctrlKey && !ev.metaKey && !ev.shiftKey) {
            this.design.select(getSectionKey(section), element.id);
        }
    }

    /** The keys act on the selection: include the object that was focused with the keyboard. */
    onElementKeydown(ev, section, element) {
        const isAction = ["Enter", " ", "Delete", "Backspace"].includes(ev.key) || ev.key.startsWith("Arrow");
        if (isAction && !this.design.isSelected(element.id)) {
            this.design.select(getSectionKey(section), element.id);
        }
    }
}
