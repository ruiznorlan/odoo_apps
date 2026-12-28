// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

const saved = [];

/** Keep the names of the files, that the browser of the tests would only leave in a folder. */
function keepFiles() {
    const click = HTMLAnchorElement.prototype.click;
    HTMLAnchorElement.prototype.click = function () {
        if (this.hasAttribute("download")) {
            saved.push(this.getAttribute("download"));
        } else {
            click.call(this);
        }
    };
}

const waitForFile = (name) => ({
    content: `${name} is saved`,
    trigger: ".o_sapphire_board",
    run: async () => {
        for (let tries = 0; !saved.includes(name); tries++) {
            if (tries === 100) {
                throw new Error(`${name} was not saved, only: ${saved.join(", ")}`);
            }
            await new Promise((resolve) => setTimeout(resolve, 100));
        }
    },
});

const place = { x: 0, y: 0, w: 8, h: 8 };
const IMPORTED = JSON.stringify({
    sapphire_boards: 1,
    name: "Imported",
    period: "all",
    pieces: [
        { name: "Contacts", model: "res.partner", ...place },
        { name: "Broken", model: "sapphire.nothing", ...place, x: 8 },
    ],
});

registry.category("web_tour.tours").add("sapphire_boards_share", {
    steps: () => [
        { trigger: ".o_sapphire_home_template[data-id=contacts]", run: "click" },
        { content: "It opens with its own period", trigger: ".o_sapphire_period:value(year)" },
        { trigger: ".o_sapphire_chart svg", run: keepFiles },
        { trigger: ".o_sapphire_piece:has(.o_sapphire_chart) .o_sapphire_save_as", run: "click" },
        { trigger: ".o_sapphire_save_excel", run: "click" },
        waitForFile("By country.xlsx"),
        { trigger: ".o_sapphire_piece:has(.o_sapphire_chart) .o_sapphire_save_as", run: "click" },
        { trigger: ".o_sapphire_save_image", run: "click" },
        waitForFile("By country.png"),
        { trigger: ".o_sapphire_menu", run: "click" },
        { trigger: ".o_sapphire_menu_export", run: "click" },
        waitForFile("People.json"),
        { trigger: ".breadcrumb-item a, .o_back_button", run: "click" },
        {
            trigger: ".o_sapphire_import",
            run: ({ inputFiles }) =>
                inputFiles(".o_sapphire_home input[type=file]", [new File([IMPORTED], "board.json", { type: "application/json" })]),
        },
        { content: "What was left out is explained", trigger: ".modal li:contains(Broken)" },
        { trigger: ".modal .btn-primary", run: "click" },
        { trigger: "h1.o_sapphire_title:contains(Imported)" },
        { trigger: ".o_sapphire_kpi" },
        { trigger: ".o_sapphire_menu", run: "click" },
        { trigger: ".o_sapphire_menu_tv", run: "click" },
        { trigger: ".o_sapphire_tv_boards label:contains(People) input", run: "check" },
        { trigger: ".o_sapphire_tv_start", run: "click" },
        { trigger: ".o_sapphire_tv h1:contains(Imported)" },
        { trigger: ".o_sapphire_tv:not(:has(.o_sapphire_menu, .o_sapphire_add, .o_sapphire_filters))" },
        { trigger: ".o_sapphire_tv", run: "press ArrowRight" },
        { trigger: ".o_sapphire_tv h1:contains(People)" },
        { trigger: ".o_sapphire_tv .o_sapphire_chart svg" },
        { trigger: ".o_sapphire_tv", run: "press Escape" },
        { trigger: "body:not(:has(.o_sapphire_tv)) .o_sapphire_menu", run: "click" },
        { trigger: ".o_sapphire_menu_delete", run: "click" },
        { trigger: ".modal .btn-primary:contains(Delete)", run: "click" },
        { content: "The other board is still there", trigger: ".o_sapphire_home_board:contains(Imported)" },
    ],
});
