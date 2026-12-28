// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, signal, useListener, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useDraggable } from "@web/core/utils/draggable";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { useSetupAction } from "@web/search/action_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { DesignCanvas } from "../components/design_canvas/design_canvas";
import { FieldExplorer } from "../components/field_explorer/field_explorer";
import { PropertyPanel } from "../components/property_panel/property_panel";
import { ReportPreview } from "../components/report_preview/report_preview";
import { useResizeHandle } from "../core/draggable";
import { ReportDesign } from "../core/report_design";
import { PIXELS_PER_POINT, snap } from "../core/units";

export class ReportDesigner extends Component {
    static template = "emerald_reports.ReportDesigner";
    static components = { ControlPanel, DesignCanvas, FieldExplorer, PropertyPanel, ReportPreview };

    props = useProps(standardActionServiceProps);
    rootRef = signal.ref();
    state = proxy({ tab: "design", isSaving: false, previewKey: 0 });

    setup() {
        this.orm = useService("orm");
        this.fieldService = useService("field");
        this.notification = useService("notification");
        this.reportId = this.props.action.context.active_id;

        onWillStart(() => this.loadReport());
        useSetupAction({ beforeLeave: () => this.saveBeforeLeaving() });
        useListener(window, "beforeunload", (ev) => {
            if (this.design?.isDirty()) {
                ev.preventDefault();
            }
        });

        useDraggable({
            ref: this.rootRef,
            elements: ".o_emerald_reports_item",
            ignore: ".o_emerald_reports_toggle",
            cursor: "grabbing",
            tolerance: 4,
            onDrop: ({ element, x, y }) => this.onItemDrop(element.dataset, x, y),
        });
        useDraggable({
            ref: this.rootRef,
            elements: ".o_emerald_reports_element",
            ignore: ".o_emerald_reports_handle",
            cursor: "move",
            tolerance: 4,
            onDrop: ({ element }) => this.onElementDrop(element),
        });
        useResizeHandle({
            ref: this.rootRef,
            elements: ".o_emerald_reports_handle",
            tolerance: 1,
            onDrag: ({ element, x, y }) => this.onResize(element, x, y),
        });
    }

    async loadReport() {
        const [report] = await this.orm.read(
            "emerald.report",
            [this.reportId],
            ["name", "model", "definition"]
        );
        this.report = report;
        this.design = new ReportDesign(report.definition);
        await this.loadFieldLabels(report);
    }

    async loadFieldLabels({ model, definition }) {
        const paths = [
            ...definition.groups.map(({ field }) => field),
            ...definition.data.order.map(({ field }) => field),
            ...definition.sections.flatMap(({ elements }) =>
                elements.filter(({ field }) => field).map(({ field }) => field)
            ),
        ];
        await Promise.all(
            [...new Set(paths)].map((path) => this.design.loadField(this.fieldService, model, path))
        );
    }

    // -------------------------------------------------------------------------
    // Drag and drop
    // -------------------------------------------------------------------------

    /** Return the section under a point of the screen, and the position inside it in points. */
    locate(x, y) {
        for (const section of this.rootRef().querySelectorAll(".o_emerald_reports_section")) {
            const rect = section.getBoundingClientRect();
            // The whole band is a target, with its name and the border below it
            if (x >= rect.left && x <= rect.right && y >= rect.top && y < rect.bottom) {
                const body = section.querySelector(".o_emerald_reports_section_body");
                const { left, top } = body.getBoundingClientRect();
                return {
                    sectionKey: section.dataset.section,
                    position: {
                        x: (x - left) / PIXELS_PER_POINT,
                        y: (y - top) / PIXELS_PER_POINT,
                    },
                };
            }
        }
        return null;
    }

    onItemDrop({ kind, name, label, fieldType }, x, y) {
        const target = this.locate(x, y);
        if (target) {
            this.addItem({ kind, name, label, fieldType }, target.sectionKey, target.position);
        }
    }

    addItem(item, sectionKey = "detail", position) {
        if (item.kind === "field") {
            this.design.fieldLabels[item.name] ||= item.label;
            this.design.fieldTypes[item.name] ||= item.fieldType;
        }
        this.design.addItem(item, sectionKey, position);
        this.design.adaptElement(this.design.selectedElement(), this.design.selectedSection());
    }

    onElementDrop(element) {
        const { left, top, height } = element.getBoundingClientRect();
        // The middle of the object tells its section, its corner the position
        const target = this.locate(left + 1, top + height / 2);
        if (target) {
            const { x, y } = target.position;
            this.design.moveElement(element.dataset.id, target.sectionKey, {
                x,
                y: y - height / 2 / PIXELS_PER_POINT,
            });
        }
    }

    onResize(handle, x, y) {
        const { left, top } = handle.parentElement.getBoundingClientRect();
        const width = snap((x - left) / PIXELS_PER_POINT);
        const height = snap((y - top) / PIXELS_PER_POINT);
        const element = this.design.selectedElement();
        if (handle.classList.contains("o_emerald_reports_handle_section")) {
            const { section } = handle.closest(".o_emerald_reports_section").dataset;
            this.design.resizeSection(this.design.getSection(section), height);
        } else if (element.type === "line") {
            // Lines keep their thickness: they grow along their direction
            const isHorizontal = element.width >= element.height;
            this.design.resizeElement(
                element,
                this.design.selectedSection(),
                isHorizontal ? { width } : { height }
            );
        } else {
            this.design.resizeElement(element, this.design.selectedSection(), { width, height });
        }
    }

    // -------------------------------------------------------------------------
    // Saving
    // -------------------------------------------------------------------------

    async save() {
        if (!this.design.isDirty()) {
            return true;
        }
        this.state.isSaving = true;
        try {
            const serialized = this.design.serialize();
            await this.orm.write("emerald.report", [this.reportId], {
                definition: JSON.parse(serialized),
            });
            this.design.savedDefinition.set(serialized);
        } finally {
            this.state.isSaving = false;
        }
        return true;
    }

    async saveBeforeLeaving() {
        // The report can still be edited while it is being saved
        while (this.design.isDirty()) {
            await this.save();
        }
        return true;
    }

    onClickDiscard() {
        this.design.discard();
        // Load again the preview, that was showing the discarded changes
        this.state.previewKey++;
    }

    async onClickSave() {
        await this.save();
        this.notification.add(_t("Report saved"), { type: "success" });
    }

    getUnsavedDefinition() {
        return this.design.isDirty() ? JSON.parse(this.design.serialize()) : undefined;
    }
}

registry.category("actions").add("emerald_reports.designer", ReportDesigner);
