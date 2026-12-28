// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { SECTION_LABELS, SPECIAL_FIELDS } from "../../core/report_design";
import { POINTS_PER_CM } from "../../core/units";

const ARROW_MOVES = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
};

/** Draws the sections of the report and their objects at their real size. */
export class DesignCanvas extends Component {
    static template = "emerald_reports.DesignCanvas";

    props = useProps({
        design: t.object(),
    });

    sectionLabels = SECTION_LABELS;

    get design() {
        return this.props.design;
    }

    getRulerMarks(points) {
        return Array.from({ length: Math.floor(points / POINTS_PER_CM) + 1 }, (_, cm) => cm);
    }

    isSectionSelected(section) {
        const selection = this.design.selection();
        return selection?.sectionType === section.type && !selection.elementId;
    }

    getElementLabel(element) {
        switch (element.type) {
            case "text":
                return element.text;
            case "field":
                return this.design.fieldLabels[element.field] || element.field;
            case "special":
                return SPECIAL_FIELDS[element.special].label;
        }
        return "";
    }

    getElementStyle({ type, x, y, width, height, style }) {
        const box = `left: ${x}pt; top: ${y}pt; width: ${width}pt; height: ${height}pt;`;
        if (type === "line") {
            return `${box} background-color: ${style.color};`;
        }
        return [
            box,
            `font-size: ${style.font_size}pt;`,
            `font-weight: ${style.bold ? 700 : 400};`,
            `font-style: ${style.italic ? "italic" : "normal"};`,
            `text-decoration: ${style.underline ? "underline" : "none"};`,
            `text-align: ${style.align};`,
            `color: ${style.color};`,
        ].join(" ");
    }

    onElementKeydown(ev, section, element) {
        if (ev.key === "Delete" || ev.key === "Backspace") {
            ev.preventDefault();
            this.design.select(section.type, element.id);
            this.design.removeSelectedElement();
        } else if (ev.key in ARROW_MOVES) {
            ev.preventDefault();
            const [dx, dy] = ARROW_MOVES[ev.key];
            const step = POINTS_PER_CM / 10;
            this.design.moveElement(element.id, section.type, {
                x: element.x + dx * step,
                y: element.y + dy * step,
            });
        }
    }
}
