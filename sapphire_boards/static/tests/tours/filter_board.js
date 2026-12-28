// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

const row = (country) => `.o_sapphire_row:contains(${country})`;
const total = (value) => `.o_sapphire_kpi:contains(/^${value}$/)`;

registry.category("web_tour.tours").add("sapphire_boards_filter", {
    steps: () => [
        { trigger: ".o_sapphire_home_board:contains(Countries)", run: "click" },
        { trigger: total(3) },
        { content: "A click filters the other pieces", trigger: row("Costa Rica"), run: "click" },
        { trigger: ".o_sapphire_chip:contains(Costa Rica)" },
        { trigger: total(2) },
        { content: "The one that was clicked keeps its groups", trigger: row("Panama"), run: "click" },
        { trigger: total(1) },
        { content: "The records are those of the figure", trigger: ".o_sapphire_piece:has(.o_sapphire_kpi) .o_sapphire_records", run: "click" },
        { trigger: ".o_data_row:contains(Sapphire 3)" },
        { trigger: ".o_list_view:not(:has(.o_data_row:contains(Sapphire 1)))" },
        { content: "The filter is still there after going back", trigger: ".breadcrumb-item a:contains(Countries)", run: "click" },
        { trigger: total(1) },
        { trigger: ".o_sapphire_chip:contains(Panama)", run: "click" },
        { trigger: total(3) },
        { trigger: ".o_sapphire_period", run: "select last_year" },
        { trigger: total(0) },
        { trigger: ".o_sapphire_period", run: "select year" },
        { trigger: total(3) },
        { trigger: ".o_sapphire_compare" },
        { trigger: ".o_sapphire_edit", run: "click" },
        { trigger: ".o_sapphire_add_filter:has(option:contains(Country))", run: "selectByIndex 1" },
        { trigger: ".o_sapphire_filter[data-field=country_id]" },
        { trigger: ".o_sapphire_refresh", run: "select 5" },
        { trigger: ".o_sapphire_edit", run: "click" },
        { trigger: ".o_sapphire_filter[data-field=country_id] input", run: "edit Panam" },
        { trigger: ".o-autocomplete--dropdown-item:contains(Panama)", run: "click" },
        { trigger: total(1) },
    ],
});
