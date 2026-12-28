// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("emerald_reports_mail_viewer", {
    steps: () => [
        { trigger: ".o_emerald_reports_parameter[data-name=person] input", run: "edit ana && click body" },
        { trigger: ".o_emerald_reports_apply", run: "click" },
        { trigger: ".o_emerald_reports_page:not(:has(text:contains(Bea)))" },
        { trigger: ".o_emerald_reports_export", run: "click" },
        { trigger: ".o_emerald_reports_export_background", run: "click" },
        { trigger: "select[name=background_format]", run: "select xlsx" },
        { trigger: ".o_emerald_reports_background", run: "click" },
        { trigger: ".o_notification:contains(is being generated)" },
        { trigger: ".o_emerald_reports_export:enabled", run: "click" },
        { trigger: ".o_emerald_reports_export_schedule", run: "click" },
        { trigger: ".o_field_widget[name=partner_ids] input", run: "edit Ana" },
        { trigger: ".dropdown-item:contains(Ana)", run: "click" },
        { trigger: ".o_field_widget[name=partner_ids] .o_tag:contains(Ana)" },
        {
            content: "The values of the viewer are kept, and the dates are still relative",
            trigger: ".o_emerald_reports_parameter[data-name=person] input:value(ana)",
        },
        {
            trigger: ".o_emerald_reports_parameter[data-name=since] select[name=relative_date]:value(month_start)",
            run: "select previous_month_start",
        },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_saved" },
    ],
});

const person = ".o_emerald_reports_parameter[data-name=person] input";

registry.category("web_tour.tours").add("emerald_reports_mail_schedule", {
    steps: () => [
        { trigger: ".o_data_cell:contains(Schedule 1)", run: "click" },
        { trigger: `${person}:value(one)` },
        { content: "The values are the ones of each schedule", trigger: ".o_pager_next", run: "click" },
        { trigger: `${person}:value(two)`, run: "edit discarded && click body" },
        { trigger: ".o_form_button_cancel", run: "click" },
        { trigger: `${person}:value(two)`, run: "edit changed && click body" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_saved" },
        { trigger: ".o_pager_next", run: "click" },
        { content: "Empty on purpose", trigger: `${person}:value(/^$/)` },
    ],
});
