// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

const body = (section) => `[data-section='${section}'] .o_emerald_reports_section_body`;
const property = (name) => `.o_emerald_reports_properties [name=${name}]`;
const chooseField = (button, name) => [
    { trigger: button, run: "click" },
    { trigger: ".o_model_field_selector_popover_search input", run: `edit ${name}` },
    { trigger: `.o_model_field_selector_popover_item[data-name=${name}] .o_model_field_selector_popover_item_name`, run: "click" },
    { trigger: "body:not(:has(.o_model_field_selector_popover))" },
];
// The helper of the tours cannot focus the elements of an SVG
const clickInPage = ({ anchor }) => anchor.dispatchEvent(new MouseEvent("click", { bubbles: true }));

const pressOn = (keys) => async (helpers) => {
    helpers.anchor.focus();
    await helpers.press(keys);
};

registry.category("web_tour.tours").add("emerald_reports_assistant", {
    steps: () => [
        { trigger: ".o_emerald_reports_welcome button", run: "click" },
        { trigger: ".o_emerald_reports_assistant_apply", run: "click" },
        { trigger: ".o_emerald_reports_assistant [role=alert]" },
        ...chooseField("[name=add_fields]", "name"),
        ...chooseField("[name=add_fields]", "color"),
        { trigger: ".o_emerald_reports_assistant_field[data-name=color] [name=assistant_total]", run: "click" },
        ...chooseField("[name=add_groups]", "city"),
        { trigger: "[name=style_corporate]", run: "click" },
        { trigger: ".o_emerald_reports_assistant_apply", run: "click" },
        { trigger: `${body("group_footer:group_1")} .o_emerald_reports_element_summary` },
        { trigger: "body:not(:has(.o_emerald_reports_welcome))" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page text:contains(Total City 1)" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_translations", {
    steps: () => [
        { trigger: ".o_emerald_reports_toolbar [name=translate]", run: "click" },
        { trigger: "[name=translation_lang]", run: "select fr_FR" },
        { trigger: ".o_emerald_reports_translations textarea[lang=fr-FR]:first", run: "edit Nom : {email}" },
        { trigger: ".o_emerald_reports_translation_save", run: "click" },
        { trigger: ".modal [role=alert]:contains({email})" },
        { trigger: ".o_emerald_reports_translations textarea:first", run: "edit Nom : {name}" },
        { trigger: ".o_emerald_reports_translation_save", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
        { trigger: ".o_emerald_reports_toolbar [name=translate]", run: "click" },
        { trigger: ".o_emerald_reports_translations textarea:first:value(Nom : {name})" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_keyboard", {
    steps: () => [
        { trigger: "[data-section=report_header] .o_emerald_reports_section_name", run: pressOn("Enter") },
        { trigger: "[data-section=report_header] .o_emerald_reports_section_name[aria-pressed=true]" },
        { trigger: ".o_emerald_reports_item[data-kind=line]", run: pressOn("Enter") },
        { trigger: `${body("report_header")} .o_emerald_reports_element_line[aria-pressed=true]`, run: pressOn("Shift+ArrowLeft") },
        { trigger: `${body("report_header")} .o_emerald_reports_element_line`, run: pressOn("Shift+ArrowDown") },
        { trigger: ".o_emerald_reports_item[data-kind=box]", run: pressOn("Enter") },
        { trigger: `${body("report_header")} .o_emerald_reports_element_box[aria-pressed=true]`, run: pressOn("Shift+ArrowDown") },
        { trigger: `${body("report_header")} .o_emerald_reports_element_box`, run: pressOn("ArrowRight") },
        { trigger: ".o_emerald_reports_save", run: pressOn("Enter") },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
        { trigger: ".o_emerald_reports_tab_preview", run: pressOn("Enter") },
        { trigger: ".o_emerald_reports_page[role=group][aria-label='Page 1 of 1']" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_labels", {
    steps: () => [
        { trigger: ".o_emerald_reports_toolbar [name=assistant]", run: "click" },
        { trigger: "[name=kind_labels]", run: "click" },
        ...chooseField("[name=add_fields]", "name"),
        { trigger: "[name=assistant_sheet]", run: "select a4_21" },
        { trigger: ".o_emerald_reports_assistant_apply", run: "click" },
        { trigger: `${body("detail")}:has(.o_emerald_reports_column:nth-child(3))` },
        { trigger: `${property("columns")}:value(3)` },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page text:contains(Emerald 1)" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_subreport", {
    steps: () => [
        { trigger: ".o_emerald_reports_add_alert", run: "click" },
        { trigger: "[name=alert_name]", run: "edit High color" },
        { trigger: "[name=alert_condition]", run: "click" },
        { trigger: "textarea[name=formula_text]", run: "edit {color} > 5" },
        { trigger: ".o_emerald_reports_formula_save", run: "click" },
        { trigger: "[name=alert_condition]:contains({color} > 5)" },
        { trigger: "[name=alert_message]", run: "edit Look at {name}" },
        { trigger: ".o_emerald_reports_alert_save", run: "click" },
        { trigger: ".o_emerald_reports_alert_item:contains(High color)" },
        { trigger: ".o_emerald_reports_item[data-kind=subreport]", run: "dblclick" },
        { trigger: `${body("detail")} .o_emerald_reports_element_subreport` },
        { trigger: property("subreport"), run: "selectByLabel Contacts of a city" },
        ...chooseField(property("link_field"), "city"),
        ...chooseField(property("link_value"), "city"),
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_alert:contains(High color):contains((1)):contains(Look at Emerald 7)" },
        { trigger: ".o_emerald_reports_page text:contains(In Emerald 7)" },
        { trigger: ".o_emerald_reports_tab_design", run: "click" },
        { trigger: `${body("detail")} .o_emerald_reports_element_subreport`, run: "click" },
        { trigger: property("on_demand"), run: "click" },
        { trigger: property("text"), run: "edit Contacts of {city}" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page .o_emerald_reports_link:contains(Contacts of City 7)", run: clickInPage },
        {
            content: "The subreport has only the records of the link",
            trigger: ".o_emerald_reports_viewer .o_emerald_reports_page text:contains(In Emerald 7)",
        },
        { trigger: ".o_emerald_reports_viewer:not(:contains(In Emerald 1))" },
    ],
});
