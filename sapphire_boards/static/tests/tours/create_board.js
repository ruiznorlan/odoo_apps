// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("sapphire_boards_create", {
    steps: () => [
        { trigger: ".o_sapphire_home_new", run: "click" },
        { trigger: ".o_sapphire_empty" },
        { trigger: ".o_sapphire_add", run: "click" },
        { content: "The total is shown without choosing anything", trigger: ".o_sapphire_preview .o_sapphire_kpi" },
        { trigger: ".o_sapphire_save", run: "click" },
        { trigger: ".grid-stack .o_sapphire_kpi" },
        { trigger: ".o_sapphire_board:not(:has(.o_sapphire_panel)) .o_sapphire_add", run: "click" },
        { trigger: ".o_sapphire_step_group .o_sapphire_link", run: "click" },
        { trigger: ".o_sapphire_step_group [data-value=country_id]", run: "click" },
        { trigger: ".o_sapphire_step_type [data-value=bar][aria-pressed=true]" },
        { trigger: ".o_sapphire_preview .o_sapphire_chart svg" },
        { content: "Back to the total: the rows are no longer valid", trigger: ".o_sapphire_step_group [data-value='']", run: "click" },
        { trigger: ".o_sapphire_preview .o_sapphire_kpi" },
        { trigger: ".o_sapphire_step_group [data-value=country_id]", run: "click" },
        { trigger: ".o_sapphire_preview .o_sapphire_chart svg" },
        { trigger: ".o_sapphire_save", run: "click" },
        { trigger: ".grid-stack .o_sapphire_chart svg" },
        { trigger: ".o_sapphire_edit", run: "click" },
        { trigger: ".o_sapphire_arranging .o_sapphire_tidy", run: "click" },
        { content: "Modify and save", trigger: ".grid-stack-item:has(.o_sapphire_chart) .o_sapphire_modify", run: "click" },
        { trigger: ".o_sapphire_step_type [data-value=donut]", run: "click" },
        { trigger: ".o_sapphire_save", run: "click" },
        { trigger: ".o_sapphire_board:not(:has(.o_sapphire_panel)) .grid-stack .o_sapphire_chart svg" },
        { content: "Removing a piece also closes its panel", trigger: ".grid-stack-item:has(.o_sapphire_kpi) .o_sapphire_modify", run: "click" },
        { trigger: ".o_sapphire_panel" },
        { trigger: ".grid-stack-item:has(.o_sapphire_kpi) .o_sapphire_remove", run: "click" },
        { trigger: ".modal .btn-primary", run: "click" },
        { trigger: ".o_sapphire_board:not(:has(.o_sapphire_panel)):not(:has(.grid-stack .o_sapphire_kpi))" },
        { trigger: "input.o_sapphire_title", run: "edit Contacts of the company && press Tab" },
        { trigger: ".o_sapphire_edit", run: "click" },
        { trigger: "h1.o_sapphire_title:contains(Contacts of the company)" },
        { trigger: ".o_sapphire_toggle_dark", run: "click" },
        { trigger: ".o_sapphire_dark .grid-stack .o_sapphire_chart svg" },
        { trigger: ".breadcrumb-item a, .o_back_button", run: "click" },
        { trigger: ".o_sapphire_home_board:contains(Contacts of the company)" },
    ],
});
