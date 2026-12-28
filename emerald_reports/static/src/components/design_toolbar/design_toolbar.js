// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { applyReportStyle, REPORT_STYLES } from "../../core/report_styles";

/** Actions on the selected objects and on the canvas. */
export class DesignToolbar extends Component {
    static template = "emerald_reports.DesignToolbar";

    props = useProps({
        design: t.object(),
        onOpenAssistant: t.function(),
        onTranslate: t.function(),
    });

    styles = Object.entries(REPORT_STYLES);
    zoomLevels = [50, 75, 100, 125, 150, 200];

    /** Rectangles `[x, y, width, height]` of a 16 x 16 icon, as Odoo has none for these */
    alignments = [
        ["left", _t("Align the left sides"), [[1, 1, 2, 14], [4, 3, 11, 4], [4, 9, 6, 4]]],
        ["center", _t("Align the centers"), [[7, 1, 2, 14], [1, 3, 14, 4], [4, 9, 8, 4]]],
        ["right", _t("Align the right sides"), [[13, 1, 2, 14], [1, 3, 11, 4], [6, 9, 6, 4]]],
        ["top", _t("Align the tops"), [[1, 1, 14, 2], [3, 4, 4, 11], [9, 4, 4, 6]]],
        ["middle", _t("Align the middles"), [[1, 7, 14, 2], [3, 1, 4, 14], [9, 4, 4, 8]]],
        ["bottom", _t("Align the bottoms"), [[1, 13, 14, 2], [3, 1, 4, 11], [9, 6, 4, 6]]],
        ["width", _t("Same width"), [[1, 3, 14, 3], [1, 10, 14, 3], [1, 7, 1, 2], [14, 7, 1, 2]]],
        ["height", _t("Same height"), [[3, 1, 3, 14], [10, 1, 3, 14], [7, 1, 2, 1], [7, 14, 2, 1]]],
    ];
    distributions = [
        ["x", _t("Distribute horizontally"), [[1, 1, 2, 14], [6, 4, 4, 8], [13, 1, 2, 14]]],
        ["y", _t("Distribute vertically"), [[1, 1, 14, 2], [4, 6, 8, 4], [1, 13, 14, 2]]],
    ];
    pasteIcon = [[2, 2, 3, 13], [11, 2, 3, 13], [2, 13, 12, 2], [5, 1, 6, 4]];
    columnIcon = [[5, 1, 6, 3], [5, 6, 6, 2], [5, 9, 6, 2], [5, 12, 6, 3]];

    get design() {
        return this.props.design;
    }

    get selectionSize() {
        return this.design.selectedElements().length;
    }

    onStyleChange(ev) {
        applyReportStyle(this.design, ev.target.value);
        ev.target.value = "";
    }

    onZoomChange(ev) {
        this.design.zoom.set(Number(ev.target.value));
    }
}
