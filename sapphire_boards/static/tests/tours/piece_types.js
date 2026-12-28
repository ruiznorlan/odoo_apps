// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

const piece = (title) => `section[aria-label="${title}"]`;
const CHARTS = ["Donut", "Pie", "Funnel", "Area", "Scatter", "Heat map", "Flow", "Map"];

registry.category("web_tour.tours").add("sapphire_boards_types", {
    steps: () => [
        { trigger: ".o_sapphire_home_board:contains(Types)", run: "click" },
        { trigger: `${piece("Goal")} .o_sapphire_goal` },
        ...CHARTS.map((title) => ({ trigger: `${piece(title)} .o_sapphire_chart svg` })),
        { trigger: `${piece("Negatives")} .o_sapphire_message:contains(negative)` },
        { trigger: `${piece("To do")} input[name=name]`, run: "edit Call" },
        { trigger: `${piece("To do")} form button`, run: "click" },
        { trigger: `${piece("To do")} li:contains(Call) input[type=checkbox]`, run: "click" },
        { trigger: `${piece("To do")} li.o_sapphire_done:contains(Call)` },
        { trigger: ".o_sapphire_edit", run: "click" },
        { trigger: `${piece("Goal")} .o_sapphire_modify`, run: "click" },
        { trigger: ".o_sapphire_panel [name=goal]", run: "edit 20" },
        { trigger: ".o_sapphire_more summary", run: "click" },
        { trigger: ".o_sapphire_panel [name=shape]", run: "select gauge" },
        { trigger: ".o_sapphire_save", run: "click" },
        { trigger: `${piece("Goal")} .o_sapphire_goal_gauge` },
        { trigger: ".o_sapphire_add", run: "click" },
        { trigger: ".o_sapphire_step_model [data-value=task]", run: "click" },
        { trigger: ".o_sapphire_save", run: "click" },
        { trigger: piece("Task list") },
    ],
});
