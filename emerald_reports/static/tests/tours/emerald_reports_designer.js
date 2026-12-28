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

const property = (name) => `.o_emerald_reports_properties [name=${name}]`;

registry.category("web_tour.tours").add("emerald_reports_objects", {
    steps: () => [
        {
            content: "Decimals of a number",
            trigger: object("color"),
            run: "click",
        },
        { trigger: property("decimals"), run: "select 2" },
        { trigger: property("zero_blank"), run: "click" },
        {
            content: "Insert fields in a text",
            trigger: object("text"),
            run: "click",
        },
        { trigger: property("text"), run: "edit Dear:" },
        { trigger: ".o_emerald_reports_insert_field", run: "click" },
        selectField("name"),
        { trigger: `${object("text")}:contains({name})` },
        { trigger: property("insert_special"), run: "select {:page_number}" },
        { trigger: `${object("text")}:contains({:page_number})` },
        { trigger: property("border_width"), run: "edit 1 && press Tab" },
        {
            trigger: ".o_emerald_reports_item[data-kind=box]",
            run: dropAtCenter(body("report_header")),
        },
        {
            content: "A box is placed behind the other objects",
            trigger: `${body("report_header")} .o_emerald_reports_element:first-child.o_emerald_reports_element_box`,
        },
        { trigger: property("to_front"), run: "click" },
        {
            trigger: `${body("report_header")} .o_emerald_reports_element_text + .o_emerald_reports_element_box`,
        },
        {
            trigger: ".o_emerald_reports_item[data-kind=image]",
            run: dropAtCenter(body("page_footer")),
        },
        { trigger: `${body("page_footer")} img[src*='/web/image/res.company']` },
        { trigger: property("source"), run: "select file" },
        { trigger: ".o_emerald_reports_properties .o_file_input" },
        { trigger: property("source"), run: "select company_logo" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page image[href^='data:image/']" },
        { trigger: ".o_emerald_reports_page text:contains(Dear:AAA Emerald Customer1)" },
        { trigger: ".o_emerald_reports_page text:contains(7.00)" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_columns", {
    steps: () => [
        { trigger: object("a"), run: "click" },
        addToSelection("heading"),
        { trigger: ".o_emerald_reports_properties h3:contains(2 selected objects)" },
        addToSelection("heading"),
        {
            content: "The field of the details still cannot be summarized",
            trigger:
                ".o_emerald_reports_properties:has([name=decimals], [name=bold]):not(:has([name=operation]))",
        },
        {
            content: "The arrows of the explorer do not move the selection",
            trigger: item("country_id"),
            run: ({ anchor }) =>
                anchor.dispatchEvent(
                    new KeyboardEvent("keydown", {
                        key: "ArrowRight",
                        bubbles: true,
                        cancelable: true,
                    })
                ),
        },
        { trigger: item("country_id.code") },
        { trigger: `${object("a")}[style*='left: 0pt']` },
        { trigger: object("stacked"), run: "click" },
        pressKey("ArrowRight"),
        {
            content: "The title belongs to the other field of the column",
            trigger: `${object("stacked")}[style*='left: 2.83pt']`,
        },
        { trigger: object("a"), run: "click" },
        addToSelection("b"),
        addToSelection("c"),
        addToSelection("d"),
        { trigger: toolbar("distribute_x"), run: "click" },
        { trigger: `${object("title_c")}[style*='left: 280pt']` },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_sql", {
    steps: () => [
        { trigger: ".o_list_button_add", run: "click" },
        { trigger: ".o_field_widget[name=name] input", run: "edit Countries by SQL" },
        { trigger: ".o_field_widget[name=source_type] input[data-value=sql]", run: "click" },
        {
            trigger: ".o_field_widget[name=sql_query] textarea",
            run: "edit SELECT code, phone_code FROM res_country WHERE code = 'CR'",
        },
        { trigger: "button[name=action_test_query]", run: "click" },
        { trigger: ".o_notification:contains(2 columns and 1 rows)" },
        { trigger: ".alert:contains(:company_ids)" },
        { trigger: "button[name=action_open_designer]:visible", run: "click" },
        {
            trigger: `.o_emerald_reports_designer ${item("phone_code")}`,
            run: dropAtCenter(body("detail")),
        },
        { trigger: ".o_emerald_reports_canvas", run: "click" },
        pressKey("Escape"),
        { trigger: ".o_emerald_reports_add_group", run: "click" },
        { trigger: ".o_emerald_reports_columns [data-name=code]", run: "click" },
        { trigger: ".o_emerald_reports_group:contains(Code)" },
        { trigger: ".o_emerald_reports_properties:not(:has(.o_emerald_reports_filter))" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page text:contains(506)" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_formulas", {
    steps: () => [
        { trigger: ".o_emerald_reports_add_formula", run: "click" },
        { trigger: ".modal input[name=formula_name]", run: "edit Año doble && click body" },
        { trigger: ".modal textarea[name=formula_text]", run: "edit {color} * + 2" },
        { trigger: ".o_emerald_reports_formula_check", run: "click" },
        { trigger: ".o_emerald_reports_formula_result:contains(a number)" },
        { trigger: ".modal textarea[name=formula_text]", run: "edit {color} * (" },
        { trigger: ".o_emerald_reports_formula_save", run: "click" },
        { trigger: ".o_emerald_reports_formula_error:contains(incomplete)" },
        { trigger: ".modal textarea[name=formula_text]", run: "edit {color} * 2" },
        { trigger: ".o_emerald_reports_formula_save", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        { trigger: item("@Ano_doble"), run: "dblclick" },
        { trigger: `${body("detail")} .o_emerald_reports_element:contains(Ano_doble)` },
        { trigger: `${body("page_header")} .o_emerald_reports_element:contains(Ano_doble)` },
        {
            content: "Rename it: what uses it is also changed",
            trigger: `${item("@Ano_doble")} .o_emerald_reports_edit_formula`,
            run: "click",
        },
        { trigger: ".modal input[name=formula_name]", run: "edit double && click body" },
        { trigger: ".o_emerald_reports_formula_save", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        { trigger: `${item("@double")} .o_emerald_reports_remove_formula`, run: "click" },
        { trigger: ".o_notification:contains(Remove first what uses it)" },
        { trigger: `${body("detail")} .o_emerald_reports_element:contains(double)`, run: "click" },
        { trigger: "button[name=highlight]", run: "click" },
        { trigger: ".modal button[name=rule_field]:contains(double)" },
        { trigger: ".modal input[name=rule_value]", run: "edit 10" },
        { trigger: ".modal input[name=rule_bold]", run: "click" },
        { trigger: ".o_emerald_reports_highlight_save", run: "click" },
        { trigger: "button[name=condition_color].fw-bold" },
        { trigger: "button[name=condition_hidden]", run: "click" },
        { trigger: ".modal textarea[name=formula_text]", run: "edit {color} = 1" },
        { trigger: ".o_emerald_reports_formula_save", run: "click" },
        { trigger: "button[name=condition_hidden].fw-bold" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page text[fill='#C00000']:contains(14)" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_parameters", {
    steps: () => [
        { trigger: ".o_emerald_reports_ask", run: "click" },
        { trigger: ".o_emerald_reports_add_rule", run: "click" },
        { trigger: ".o_model_field_selector_popover_search input", run: "edit country_id" },
        selectField("country_id"),
        { trigger: ".modal input[name=parameter_name]:value(country)" },
        { trigger: ".modal input[name=parameter_label]:value(Country)" },
        { trigger: ".modal input[name=parameter_multiple]", run: "click" },
        { trigger: ".o_emerald_reports_parameter_save", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        {
            content: "Another one without a field, only to print it",
            trigger: ".o_emerald_reports_add_parameter",
            run: "click",
        },
        { trigger: ".modal input[name=parameter_label]", run: "edit Título del reporte && click body" },
        { trigger: ".modal input[name=parameter_name]:value(titulo_del_reporte)" },
        { trigger: ".modal input[name=parameter_required]", run: "click" },
        { trigger: ".o_emerald_reports_parameter_save", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        { trigger: item("?titulo_del_reporte"), run: dropAtCenter(body("report_header")) },
        { trigger: `${item("?titulo_del_reporte")} .o_emerald_reports_edit_parameter`, run: "click" },
        { trigger: ".modal input[name=parameter_name]", run: "edit title && click body" },
        { trigger: ".o_emerald_reports_parameter_save", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        { trigger: `${item("?title")} .o_emerald_reports_remove_parameter`, run: "click" },
        { trigger: ".o_notification:contains(Remove first what uses it)" },
        { trigger: ".o_emerald_reports_add_running_total", run: "click" },
        { trigger: ".modal button[name=total_field]", run: "click" },
        { trigger: ".o_model_field_selector_popover_search input", run: "edit color" },
        selectField("color"),
        { trigger: ".modal input[name=total_name]:value(total_color)" },
        { trigger: ".modal button[name=total_condition]", run: "click" },
        { trigger: ".modal textarea[name=formula_text]", run: "edit {color} > 1" },
        { trigger: ".o_emerald_reports_formula_save", run: "click" },
        { trigger: ".modal code:contains({color} > 1)" },
        { trigger: ".o_emerald_reports_total_save", run: "click" },
        { trigger: "body:not(:has(.modal))" },
        { trigger: item("#total_color"), run: "dblclick" },
        { trigger: `${body("detail")} .o_emerald_reports_element:contains(total_color)` },
        {
            content: "Groups with the largest total",
            trigger: `[data-section=detail] .o_emerald_reports_section_name`,
            run: "click",
        },
        { trigger: ".o_emerald_reports_canvas", run: "press Escape" },
        { trigger: ".o_emerald_reports_group select[name=group_sort]", run: "select sum" },
        { trigger: ".o_emerald_reports_group button[name=sort_field]:contains(Color)" },
        { trigger: ".o_emerald_reports_group input[name=group_limit]", run: "edit 1 && click body" },
        { trigger: ".o_emerald_reports_group input[name=group_others]", run: "click" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_pages .alert:contains(Fill in “Título del reporte”)" },
        { trigger: ".o_emerald_reports_parameter[data-name=title] input", run: "edit Los mejores && click body" },
        { trigger: ".o_emerald_reports_apply", run: "click" },
        { trigger: ".o_emerald_reports_page text:contains(Los mejores)" },
        { trigger: ".o_emerald_reports_page text:contains(Others)" },
        { trigger: ".o_emerald_reports_page text:contains(Emerald 1)" },
        { trigger: ".o_emerald_reports_parameter[data-name=country] input", run: "edit Costa Rica" },
        { trigger: ".dropdown-item:contains(Costa Rica)", run: "click" },
        { trigger: ".o_emerald_reports_apply", run: "click" },
        { trigger: ".o_emerald_reports_pages:not(:has(text:contains(Emerald 1)))" },
        { trigger: ".o_emerald_reports_page text:contains(Emerald 7)" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
        {
            content: "The preview remembers the values",
            trigger: ".o_emerald_reports_tab_design",
            run: "click",
        },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page text:contains(Los mejores)" },
    ],
});

registry.category("web_tour.tours").add("emerald_reports_pivots", {
    steps: () => [
        {
            content: "A chart is not allowed in the details: it goes to the end of the report",
            trigger: ".o_emerald_reports_item[data-kind=chart]",
            run: dropAtCenter(body("detail")),
        },
        { trigger: `${body("report_footer")} .o_emerald_reports_element_chart [data-icon=bar_chart]` },
        { trigger: property("chart_kind"), run: "select horizontal_bar" },
        { trigger: property("chart_title"), run: "edit By city && click body" },
        { trigger: property("chart_category"), run: "click" },
        { trigger: ".o_model_field_selector_popover_search input", run: "edit city" },
        selectField("city"),
        { trigger: `${property("chart_category")}:contains(City)` },
        { trigger: property("chart_series"), run: "click" },
        { trigger: ".o_model_field_selector_popover_search input", run: "edit function" },
        selectField("function"),
        { trigger: property("remove_series") },
        { trigger: property("chart_sort"), run: "select value desc" },
        { trigger: property("chart_limit"), run: "edit 2 && press Tab" },
        { trigger: property("chart_others"), run: "click" },
        { trigger: property("chart_stacked"), run: "click" },
        { trigger: ".o_emerald_reports_item[data-kind=crosstab]", run: "dblclick" },
        { trigger: `${body("report_footer")} .o_emerald_reports_element_crosstab [data-icon=table_chart]` },
        { trigger: property("crosstab_row"), run: "click" },
        { trigger: ".o_model_field_selector_popover_search input", run: "edit city" },
        selectField("city"),
        { trigger: `${property("crosstab_row")}:contains(City)` },
        { trigger: property("crosstab_column"), run: "click" },
        { trigger: ".o_model_field_selector_popover_search input", run: "edit create_date" },
        selectField("create_date"),
        { trigger: property("column_interval"), run: "select year" },
        { trigger: property("add_value"), run: "click" },
        { trigger: ".o_emerald_reports_item[data-kind=barcode]", run: dropAtCenter(body("page_footer")) },
        { trigger: `${body("page_footer")} .o_emerald_reports_element_barcode [data-icon=qr_code]` },
        { trigger: property("symbology"), run: "select code128" },
        { trigger: property("text"), run: "edit PAGE-{:page_number}" },
        { trigger: ".o_emerald_reports_tab_preview", run: "click" },
        { trigger: ".o_emerald_reports_page text:contains(By city)" },
        { trigger: ".o_emerald_reports_page text:contains(Others)" },
        { trigger: ".o_emerald_reports_page text:contains(PAGE-1)" },
        { trigger: ".o_emerald_reports_page:has(path[d^=M])" },
        { trigger: ".o_emerald_reports_save", run: "click" },
        { trigger: ".o_emerald_reports_save:not(:enabled)" },
    ],
});
