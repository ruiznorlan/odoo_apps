// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

/** Asks for the format of a file that is going to be generated in the background. */
export class BackgroundDialog extends Component {
    static template = "emerald_reports_mail.BackgroundDialog";
    static components = { Dialog };

    props = useProps({ close: t.function(), onConfirm: t.function() });
    title = _t("Generate in the background");
    formats = [
        ["pdf", _t("PDF")],
        ["xlsx", _t("Excel, with the design")],
        ["xlsx_data", _t("Excel, only data")],
        ["csv", _t("CSV, only data")],
        ["docx", _t("Word")],
        ["html", _t("Web page (HTML)")],
    ];
    state = proxy({ format: "pdf" });

    onClickConfirm() {
        this.props.onConfirm(this.state.format);
        this.props.close();
    }
}

async function callAction(env, method, args) {
    const { action, orm } = env.services;
    await action.doAction(await orm.call("emerald.report", method, args));
}

registry
    .category("emerald_reports.export_actions")
    .add("background", {
        label: _t("Generate in the background..."),
        run(env, { reportId, parameters }) {
            env.services.dialog.add(BackgroundDialog, {
                onConfirm: (format) => callAction(env, "action_run_in_background", [reportId, format, parameters]),
            });
        },
    })
    .add("schedule", {
        label: _t("Send on a schedule..."),
        run: (env, { reportId, parameters }) => callAction(env, "action_schedule", [reportId, parameters]),
    });
