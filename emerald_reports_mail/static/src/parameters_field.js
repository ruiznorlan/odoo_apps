// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, useEffect, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { ParameterForm } from "@emerald_reports/components/parameter_form/parameter_form";

/** Values of the parameters of a scheduled report. The dates can be relative to each delivery. */
export class ParametersField extends Component {
    static template = "emerald_reports_mail.ParametersField";
    static components = { ParameterForm };

    props = useProps(standardFieldProps);
    state = proxy({ parameters: [], values: {} });

    setup() {
        this.orm = useService("orm");
        let loading;
        useEffect(() => {
            loading = this.load(this.props.record.data.report_id?.id);
        });
        onWillStart(() => loading);
    }

    async load(reportId) {
        if (reportId === this.reportId) {
            return;
        }
        // The values are of the previous report
        const stored = (this.reportId === undefined && this.props.record.data[this.props.name]) || {};
        this.reportId = reportId;
        const parameters = reportId ? await this.orm.call("emerald.report", "get_parameters", [[reportId]], { values: stored }) : [];
        if (reportId === this.reportId) {
            this.state.values = Object.fromEntries(parameters.map(({ name, initial }) => [name, stored[name] ?? initial]));
            this.state.parameters = parameters;
        }
    }

    /** Only the ones that are not the initial ones, that could change in the report. */
    onChange() {
        const values = this.state.parameters
            .filter(({ name, initial }) => JSON.stringify(this.state.values[name]) !== JSON.stringify(initial))
            .map(({ name }) => [name, this.state.values[name]]);
        this.props.record.update({ [this.props.name]: JSON.parse(JSON.stringify(Object.fromEntries(values))) });
    }
}

registry.category("fields").add("emerald_reports_parameters", {
    component: ParametersField,
    supportedTypes: ["json"],
});
