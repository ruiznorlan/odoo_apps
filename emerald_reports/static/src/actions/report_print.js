// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { download } from "@web/core/network/download";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { PrintParametersDialog } from "../components/parameter_form/print_parameters";

/** Download a report from the Print menu, with only the selected records. */
async function printReport(env, { params }) {
    const print = async (parameters) => {
        env.services.ui.block();
        try {
            await download({
                url: `/emerald_reports/${params.report_id}/pdf`,
                data: {
                    company_ids: user.activeCompanies.map(({ id }) => id).join(","),
                    record_ids: params.record_ids.join(","),
                    ...(parameters && { parameters: JSON.stringify(parameters) }),
                },
            });
        } finally {
            env.services.ui.unblock();
        }
    };
    if (params.has_parameters) {
        env.services.dialog.add(PrintParametersDialog, {
            reportId: params.report_id,
            title: params.name,
            onPrint: print,
        });
    } else {
        await print();
    }
}

registry.category("actions").add("emerald_reports.print", printReport);
