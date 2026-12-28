// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { PIVOT_TYPES } from "./report_design";

const BLACK = "#1F2937";

/** Colors of the parts of a report. `null` is no background. */
export const REPORT_STYLES = {
    emerald: {
        label: _t("Emerald"), title: "#0B5E55", header: "#0B7A6E", headerText: "#FFFFFF", group: "#DDF1EE", groupText: "#0B5E55",
        stripe: "#F4FAF9", total: "#DDF1EE",
    },
    corporate: {
        label: _t("Corporate"), title: "#1E3A5F", header: "#1E3A5F", headerText: "#FFFFFF", group: "#E3EAF3", groupText: "#1E3A5F",
        stripe: "#F6F8FB", total: "#E3EAF3",
    },
    warm: {
        label: _t("Warm"), title: "#8A3B12", header: "#F6E3D3", headerText: "#7A330F", group: "#FBF1E8", groupText: "#8A3B12",
        stripe: null, total: "#F6E3D3",
    },
    plain: {
        label: _t("Black and white"), title: "#000000", header: null, headerText: "#000000", group: null, groupText: "#000000",
        stripe: null, total: null,
    },
};

/**
 * Give the colors of a style to the whole report. Neither the data nor the position of the objects change.
 *
 * @param {import("./report_design").ReportDesign} design
 * @param {string} name one of `REPORT_STYLES`
 */
export function applyReportStyle(design, name) {
    const style = REPORT_STYLES[name];
    const parts = {
        report_header: { color: style.title },
        page_header: { color: style.headerText, background: style.header, bold: true },
        group_header: { color: style.groupText, background: style.group, bold: true },
        detail: { color: BLACK },
        group_footer: { color: style.groupText, bold: true },
        report_footer: { color: style.groupText, background: style.total, bold: true },
    };
    for (const section of design.state.definition.sections) {
        const part = parts[section.type];
        if (!part) {
            continue;
        }
        const texts = section.elements.filter(({ type }) => ["text", "field", "summary", "special"].includes(type));
        const pivots = section.elements.filter(({ type }) => PIVOT_TYPES.includes(type));
        section.background = (texts.length && !pivots.length && part.background) || null;
        if (section.type === "detail") {
            section.alternate_background = style.stripe;
        }
        for (const { style: textStyle } of texts) {
            textStyle.color = part.color;
            textStyle.bold = part.bold ?? textStyle.bold;
        }
        for (const pivot of pivots) {
            if (pivot.type === "chart") {
                pivot.chart_color = style.title;
            } else {
                // The titles of the cross-tabs have the color of their text
                pivot.header_background = style.group;
            }
        }
    }
}
