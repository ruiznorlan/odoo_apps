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
