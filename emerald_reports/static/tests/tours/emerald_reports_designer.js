// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

const item = (name) => `.o_emerald_reports_item[data-name='${name}']`;
const body = (section) => `[data-section=${section}] .o_emerald_reports_section_body`;
// By default tours drop just above the target, which is the previous section
const dropAtCenter =
    (selector) =>
    ({ drag_and_drop }) =>
        drag_and_drop(selector, {});

registry.category("web_tour.tours").add("emerald_reports_designer", {
    steps: () => [
        { trigger: ".o_list_button_add", run: "click" },
        { trigger: ".o_field_widget[name=name] input", run: "edit Tour Report" },
        { trigger: ".o_field_widget[name=model_id] input", run: "edit Contact" },
        { trigger: ".dropdown-item:text(Contact)", run: "click" },
        { trigger: "button[name=action_open_designer]", run: "click" },
        {
            content: "Drag a field to the details",
            trigger: `.o_emerald_reports_designer ${item("name")}`,
            run: dropAtCenter(body("detail")),
        },
        { trigger: `${body("detail")} .o_emerald_reports_element:contains(Name)` },
        {
            content: "The title of the column was added to the page header",
            trigger: `${body("page_header")} .o_emerald_reports_element:contains(Name)`,
        },
        { trigger: ".o_emerald_reports_search", run: "edit country" },
        { trigger: `${item("country_id")} .o_emerald_reports_toggle`, run: "click" },
        { trigger: ".o_emerald_reports_search", run: "edit country_id.code" },
        {
            content: "Add a field of a related model with a double click",
            trigger: item("country_id.code"),
            run: "dblclick",
        },
        { trigger: `${body("detail")}:has(.o_emerald_reports_element:nth-child(2))` },
        {
            trigger: ".o_emerald_reports_item[data-kind=text]",
            run: dropAtCenter(body("report_footer")),
        },
        { trigger: ".o_emerald_reports_properties textarea[name=text]", run: "edit The end" },
        { trigger: ".o_emerald_reports_properties button[name=bold]", run: "click" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        {
            content: "The preview shows the unsaved changes with real data",
            trigger: ".o_emerald_reports_page text:contains(AAA Emerald Customer)",
        },
        { trigger: "select.o_emerald_reports_zoom", run: "select 50" },
        { trigger: ".o_emerald_reports_page[style*='width: 408px']" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
        { trigger: ".o_emerald_reports_tab_design", run: "click" },
        { trigger: ".o_emerald_reports_canvas" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_preview_error", {
    steps: () => [
        {
            content: "The sections do not fit in the page",
            trigger: ".o_emerald_reports_tab_preview",
            run: "click",
        },
        { trigger: ".o_emerald_reports_preview .alert:contains(taller than the page)" },
        {
            content: "The designer still works: fix the report",
            trigger: ".o_emerald_reports_tab_design",
            run: "click",
        },
        { trigger: "[data-section=detail] .o_emerald_reports_section_name", run: "click" },
        {
            trigger: ".o_emerald_reports_properties input[name=section_height]",
            run: "edit 1 && press Tab",
        },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page" },
        {
            content: "Discarding updates the preview",
            trigger: ".o_emerald_reports_discard",
            run: "click",
        },
        { trigger: ".o_emerald_reports_preview .alert:contains(taller than the page)" },
    ],
});

const selectField = (name) => ({
    trigger: `.o_model_field_selector_popover_item[data-name=${name}] .o_model_field_selector_popover_item_name`,
    run: "click",
});

registry.category("web_tour.tours").add("emerald_reports_groups", {
    steps: () => [
        { trigger: ".o_emerald_reports_add_group", run: "click" },
        {
            content: "Looking at the fields of a relation does not add a group",
            trigger:
                ".o_model_field_selector_popover_item[data-name=country_id] .o_model_field_selector_popover_item_relation",
            run: "click",
        },
        { trigger: ".o_model_field_selector_popover_title:contains(Country)" },
        { trigger: ".o_model_field_selector_popover_close", run: "click" },
        { trigger: "body:not(:has(.o_model_field_selector_popover)):not(:has(.o_emerald_reports_group))" },
        { trigger: ".o_emerald_reports_add_group", run: "click" },
        selectField("country_id"),
        { trigger: ".o_emerald_reports_group:contains(Country)" },
        {
            content: "The group has its own sections",
            trigger: "[data-section='group_header:group_1']:contains(Group Header 1: Country)",
        },
        { trigger: ".o_emerald_reports_group input[name=repeat_header]", run: "click" },
        { trigger: ".o_emerald_reports_add_group", run: "click" },
        selectField("create_date"),
        {
            content: "Dates are grouped by month by default",
            trigger: ".o_emerald_reports_group:eq(1) select[name=interval]:value(month)",
            run: "select year",
        },
        {
            content: "Group first by the date",
            trigger: ".o_emerald_reports_group:eq(1) .o_emerald_reports_raise_group",
            run: "click",
        },
        { trigger: ".o_emerald_reports_group:eq(0):contains(Created on)" },
        { trigger: ".o_emerald_reports_add_order", run: "click" },
        selectField("name"),
        { trigger: ".o_emerald_reports_order .o_emerald_reports_direction", run: "click" },
        { trigger: ".o_emerald_reports_order [data-direction=desc]" },
        {
            content: "Summarize a column",
            trigger: `${body("detail")} .o_emerald_reports_element`,
            run: "click",
        },
        { trigger: ".o_emerald_reports_properties select[name=add_summaries]", run: "select count" },
        { trigger: "[data-section='group_footer:group_1'] .o_emerald_reports_element:contains(Count)" },
        { trigger: "[data-section='group_footer:group_2'] .o_emerald_reports_element:contains(Count)" },
        { trigger: `${body("report_footer")} .o_emerald_reports_element:contains(Count)` },
        { trigger: "[data-section=detail] .o_emerald_reports_section_name", run: "click" },
        { trigger: ".o_emerald_reports_properties input[name=hidden]", run: "click" },
        { trigger: "[data-section=detail].o_emerald_reports_hidden" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page text:contains(Costa Rica)" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});

const object = (id) => `.o_emerald_reports_element[data-id=${id}]`;
const toolbar = (name) => `.o_emerald_reports_toolbar button[name=${name}]`;
const addToSelection = (id) => ({
    content: `Add ${id} to the selection`,
    trigger: object(id),
    run: ({ anchor }) => {
        for (const type of ["pointerdown", "pointerup", "click"]) {
            const EventType = type === "click" ? MouseEvent : PointerEvent;
            anchor.dispatchEvent(new EventType(type, { bubbles: true, ctrlKey: true, button: 0 }));
        }
    },
});
const pressKey = (key, options = {}) => ({
    content: `Press ${key}`,
    trigger: ".o_emerald_reports_canvas",
    run: () =>
        document.body.dispatchEvent(
            new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...options })
        ),
});

registry.category("web_tour.tours").add("emerald_reports_editing", {
    steps: () => [
        { trigger: `${toolbar("undo")}:not(:enabled)` },
        { trigger: object("a"), run: "click" },
        pressKey("ArrowRight"),
        { trigger: `${object("title_a")}[style*='left: 2.83pt']` },
        { content: "Undo moves the column back", trigger: toolbar("undo"), run: "click" },
        { trigger: `${object("title_a")}[style*='left: 0pt']` },
        { trigger: toolbar("redo"), run: "click" },
        { trigger: `${object("a")}[style*='left: 2.83pt']` },
        { trigger: `${toolbar("align_left")}:not(:enabled)` },
        addToSelection("b"),
        { trigger: `${toolbar("distribute_x")}:not(:enabled)` },
        addToSelection("c"),
        { trigger: toolbar("distribute_x"), run: "click" },
        { trigger: `${object("title_b")}[style*='left: 201.42pt']` },
        { trigger: ".o_emerald_reports_properties h3:contains(3 selected objects)" },
        { trigger: ".o_emerald_reports_properties button[name=bold]", run: "click" },
        pressKey("c", { ctrlKey: true }),
        pressKey("v", { ctrlKey: true }),
        { trigger: `${body("detail")}:has(.o_emerald_reports_element:nth-child(6).o_selected)` },
        pressKey("z", { ctrlKey: true }),
        { trigger: `${body("detail")}:not(:has(.o_emerald_reports_element:nth-child(4)))` },
        { trigger: object("a"), run: "click" },
        { trigger: toolbar("copy_style"), run: "click" },
        { trigger: object("title_b"), run: "click" },
        { trigger: `${toolbar("copy_style")}:not(.active)` },
        {
            content: "Typing a text is undone at once",
            trigger: ".o_emerald_reports_properties textarea[name=text]",
            run: "edit Another title && press Tab",
        },
        { trigger: `${object("title_b")}:contains(Another title)` },
        { trigger: toolbar("undo"), run: "click" },
        { trigger: `${object("title_b")}:contains(Title B)` },
        { trigger: "select[name=design_zoom]", run: "select 200" },
        { trigger: `${object("a")}[style*='width: 200pt']` },
        {
            content: "Drag also works with zoom",
            trigger: object("c"),
            run: dropAtCenter(body("report_footer")),
        },
        { trigger: `${body("report_footer")} ${object("c")}` },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});
