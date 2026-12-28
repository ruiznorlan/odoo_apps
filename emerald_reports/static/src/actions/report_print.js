// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { download } from "@web/core/network/download";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";

/** Download a report from the Print menu, with only the selected records. */
async function printReport(env, { params }) {
    env.services.ui.block();
    try {
        await download({
            url: `/emerald_reports/${params.report_id}/pdf`,
            data: {
                company_ids: user.activeCompanies.map(({ id }) => id).join(","),
                record_ids: params.record_ids.join(","),
            },
        });
    } finally {
        env.services.ui.unblock();
    }
}

registry.category("actions").add("emerald_reports.print", printReport);
