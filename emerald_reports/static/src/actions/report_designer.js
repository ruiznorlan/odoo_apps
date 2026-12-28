// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, effect, onWillDestroy, onWillStart, proxy, signal, useListener, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useDraggable } from "@web/core/utils/draggable";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { useSetupAction } from "@web/search/action_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { AssistantDialog } from "../components/assistant_dialog/assistant_dialog";
import { DesignCanvas } from "../components/design_canvas/design_canvas";
import { DesignToolbar } from "../components/design_toolbar/design_toolbar";
import { FieldExplorer } from "../components/field_explorer/field_explorer";
import { PropertyPanel } from "../components/property_panel/property_panel";
import { ReportPreview } from "../components/report_preview/report_preview";
import { TranslationDialog } from "../components/translation_dialog/translation_dialog";
import { useResizeHandle } from "../core/draggable";
import { isEmptyDesign } from "../core/report_assistant";
import { getOtherFields, isField, ReportDesign } from "../core/report_design";
import { PIXELS_PER_POINT, POINTS_PER_CM, snap } from "../core/units";

const ARROW_MOVES = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
};

export class ReportDesigner extends Component {
    static template = "emerald_reports.ReportDesigner";
    static components = {
        ControlPanel,
        DesignCanvas,
        DesignToolbar,
        FieldExplorer,
        PropertyPanel,
        ReportPreview,
    };

    props = useProps(standardActionServiceProps);
    rootRef = signal.ref();
    state = proxy({ tab: "design", isSaving: false, previewKey: 0 });

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.fieldService = useService("field");
        this.notification = useService("notification");
        this.reportId = this.props.action.context.active_id;

        onWillStart(() => this.loadReport());
        onWillDestroy(() => this.stopRecording?.());
        useListener(window, "keydown", (ev) => this.onKeydown(ev));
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
            onDrag: ({ element }) => this.onElementDrag(element),
            onDrop: ({ element }) => this.onElementDrop(element),
            onDragEnd: () => this.design.guide.set(null),
        });
        useResizeHandle({
            ref: this.rootRef,
            elements: ".o_emerald_reports_handle",
            tolerance: 1,
            onDragStart: () => this.onResizeStart(),
            onDrag: ({ element, x, y }) => this.onResize(element, x, y),
            onDragEnd: () => this.onResizeEnd(),
        });
    }

    async loadReport() {
        const [report] = await this.orm.read(
            "emerald.report",
            [this.reportId],
            ["name", "model", "definition", "source_type"]
        );
        this.report = report;
        // The columns of an SQL report replace the fields of the model
        this.columns =
            report.source_type === "sql"
                ? await this.orm.call("emerald.report", "get_sql_fields", [this.reportId])
                : undefined;
        this.design = new ReportDesign(report.definition);
        this.design.subreports.set(await this.orm.call("emerald.report", "get_available_subreports", [this.reportId]));
        await this.loadFormulas(report.definition);
        await this.loadFieldLabels(report);
        this.design.loadNames();
        this.design.isChanging = () =>
            this.isResizing || document.activeElement?.matches("textarea, input[type=color]");
        this.stopRecording = effect(() => this.design.recordChange());
    }

    async loadFormulas({ formulas }) {
        if (formulas.length) {
            const types = await this.orm.call("emerald.report", "get_formula_types", [this.reportId]);
            for (const { name } of formulas) {
                this.design.fieldTypes[`@${name}`] = types[name];
            }
        }
    }

    async loadFieldLabels({ model, definition }) {
        if (this.columns) {
            for (const { name, string, type } of this.columns) {
                this.design.fieldLabels[name] = string;
                this.design.fieldTypes[name] = type;
            }
            return;
        }
        const paths = [
            ...definition.groups.map(({ field }) => field),
            ...definition.groups.flatMap(({ sort }) => (sort ? [sort.field] : [])),
            ...definition.data.order.map(({ field }) => field),
            ...definition.data.rules.map(({ field }) => field),
            ...definition.running_totals.map(({ field }) => field),
            ...definition.sections.flatMap(({ elements }) =>
                elements.flatMap((element) => (element.field ? [element.field] : getOtherFields(element)))
            ),
        ];
        await Promise.all(
            [...new Set(paths)].filter(isField).map((path) => this.design.loadField(this.fieldService, model, path))
        );
    }

    get isEmpty() {
        return isEmptyDesign(this.design);
    }

    openAssistant() {
        this.dialog.add(AssistantDialog, { design: this.design, resModel: this.report.model || "", columns: this.columns });
    }

    openTranslations() {
        this.dialog.add(TranslationDialog, { design: this.design });
    }

    // -------------------------------------------------------------------------
    // Drag and drop
    // -------------------------------------------------------------------------

    get pixelsPerPoint() {
        return (PIXELS_PER_POINT * this.design.zoom()) / 100;
    }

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
                        x: (x - left) / this.pixelsPerPoint,
                        y: (y - top) / this.pixelsPerPoint,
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

    /** Show where the object would stick to the others. */
    onElementDrag(node) {
        const { left, top, height } = node.getBoundingClientRect();
        const x = this.locate(left + 1, top + height / 2)?.position.x;
        const { element } = this.design.find(node.dataset.id);
        const elements = [element, ...this.design.selectedElements()];
        const excluded = [...elements, ...this.design.getColumns(elements)];
        const guide = x === undefined ? null : this.design.getGuide(element, x, excluded);
        this.design.guide.set(guide ? guide.guide : null);
    }

    onElementDrop(element) {
        const { left, top, height } = element.getBoundingClientRect();
        // The middle of the object tells its section, its corner the position
        const target = this.locate(left + 1, top + height / 2);
        if (target) {
            const { x, y } = target.position;
            this.design.moveElement(element.dataset.id, target.sectionKey, {
                x,
                y: y - height / 2 / this.pixelsPerPoint,
            });
        }
    }

    onResizeStart() {
        this.isResizing = true;
        const element = this.design.selectedElement();
        // Found now: later, other objects could have the same width by chance
        this.resizedColumns = element ? this.design.getColumns([element]) : [];
    }

    onResizeEnd() {
        this.isResizing = false;
        this.design.record();
    }

    onResize(handle, x, y) {
        const { left, top } = handle.parentElement.getBoundingClientRect();
        const width = snap((x - left) / this.pixelsPerPoint);
        const height = snap((y - top) / this.pixelsPerPoint);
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
            this.design.resizeElement(
                element,
                this.design.selectedSection(),
                { width, height },
                this.resizedColumns
            );
        }
    }

    // -------------------------------------------------------------------------
    // Keyboard
    // -------------------------------------------------------------------------

    onKeydown(ev) {
        const isEditing = ev.target.closest?.("input, textarea, select, .modal, .o_popover");
        if (this.state.tab !== "design" || ev.defaultPrevented || ev.altKey || isEditing) {
            return;
        }
        const action = this.getKeyAction(ev);
        if (action) {
            ev.preventDefault();
            action();
        }
    }

    getKeyAction(ev) {
        const { design } = this;
        const hasSelection = design.selectedElements().length > 0;
        if (ev.ctrlKey || ev.metaKey) {
            switch (ev.key.toLowerCase()) {
                case "z":
                    return () => (ev.shiftKey ? design.redo() : design.undo());
                case "y":
                    return () => design.redo();
                case "a":
                    return () => design.selectAll();
                case "c":
                    return hasSelection && (() => design.copy());
                case "x":
                    return (
                        hasSelection &&
                        (() => {
                            design.copy();
                            design.removeSelectedElements();
                        })
                    );
                case "v":
                    return () => design.paste();
            }
            return null;
        }
        if (ev.key === "Escape" && design.selection()) {
            return () => {
                design.copiedStyle.set(null);
                design.select(null);
            };
        }
        if (hasSelection && ["Delete", "Backspace"].includes(ev.key)) {
            return () => design.removeSelectedElements();
        }
        if (hasSelection && ev.key in ARROW_MOVES) {
            const [dx, dy] = ARROW_MOVES[ev.key];
            const step = POINTS_PER_CM / 10;
            return () => (ev.shiftKey ? design.grow(dx * step, dy * step) : design.nudge(dx * step, dy * step));
        }
        return null;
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
