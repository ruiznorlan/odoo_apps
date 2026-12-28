// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("emerald_reports_viewer", {
    steps: () => [
        { trigger: ".o_emerald_reports_page[data-page='1']" },
        { trigger: ".o_emerald_reports_toggle_groups", run: "click" },
        { trigger: ".o_emerald_reports_outline button:contains(City 2)", run: "click" },
        { trigger: ".o_emerald_reports_page:not([data-page='1']) text:contains(City 2)" },
        {
            content: "A text of the first page, without its accents and case",
            trigger: ".o_emerald_reports_find",
            run: "edit VÍEWER 0",
        },
        { trigger: ".o_emerald_reports_find", run: "press Enter" },
        { trigger: ".o_emerald_reports_find_status:contains(1 of 10)" },
        { trigger: ".o_emerald_reports_page[data-page='1'] .o_emerald_reports_match.o_current" },
        { trigger: ".o_emerald_reports_find", run: "press Enter" },
        { trigger: ".o_emerald_reports_find_status:contains(2 of 10)" },
        { trigger: ".o_emerald_reports_find", run: "edit nothing like this" },
        { trigger: ".o_emerald_reports_find", run: "press Enter" },
        { trigger: ".o_emerald_reports_find_status:contains(Not found)" },
        { trigger: ".o_emerald_reports_export", run: "click" },
        { trigger: ".o_emerald_reports_export_docx" },
        { trigger: ".o_emerald_reports_export_xlsx" },
        { trigger: ".o_emerald_reports_outline button:contains(City 1)", run: "click" },
        {
            content: "The records behind a total, the one of the first city",
            trigger: ".o_emerald_reports_page .o_emerald_reports_link:contains(/^See the records of this total30$/)",
            // The helper of the tours cannot focus the elements of an SVG
            run: ({ anchor }) => anchor.dispatchEvent(new MouseEvent("click", { bubbles: true })),
        },
        { trigger: ".o_list_view .o_data_row:contains(Viewer 29)" },
        { trigger: ".o_list_view:not(:contains(Viewer 30))" },
    ],
});
