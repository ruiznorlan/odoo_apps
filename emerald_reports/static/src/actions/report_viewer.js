// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ReportPreview } from "../components/report_preview/report_preview";

export class ReportViewer extends Component {
    static template = "emerald_reports.ReportViewer";
    static components = { ControlPanel, ReportPreview };

    props = useProps(standardActionServiceProps);

    /** What a subreport on demand is opened with. `null` are all the records. */
    get options() {
        const { record_ids: recordIds, parameters } = this.props.action.params || {};
        return { record_ids: recordIds ?? undefined, parameters };
    }
}

registry.category("actions").add("emerald_reports.viewer", ReportViewer);
