// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onMounted, proxy, t, useProps } from "@odoo/owl";
import { download } from "@web/core/network/download";
import { RPCError } from "@web/core/network/rpc";
import { Pager } from "@web/core/pager/pager";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { ParameterForm } from "../parameter_form/parameter_form";
import { getMissingMessage, useParameters } from "../parameter_form/print_parameters";
import { PIXELS_PER_POINT } from "../../core/units";

/**
 * Shows the pages composed by the server, one at a time. The PDF is made from
 * the same composition.
 */
export class ReportPreview extends Component {
    static template = "emerald_reports.ReportPreview";
    static components = { Pager, ParameterForm };

    props = useProps({
        reportId: t.number(),
        /** Unsaved definition to preview, the stored one by default */
        definition: t.object().optional(),
        /** Awaited before the download; it cancels the download by returning false */
        beforeDownload: t.function().optional(),
    });

    zoomLevels = [50, 75, 100, 125, 150, 200];
    state = proxy({ page: null, error: "", zoom: 100, isLoading: false, isDownloading: false, showParameters: true });

    setup() {
        this.orm = useService("orm");
        this.keepLast = new KeepLast();
        this.parameters = useParameters(this.props.reportId, () => this.props.definition);
        // After the one of the parameters. The panel is not left waiting for the first page
        onMounted(() => this.applyParameters());
    }

    get hasParameters() {
        return this.parameters.state.parameters.length > 0;
    }

    /** Open the report with the values of the panel. */
    async applyParameters() {
        const missing = this.parameters.getMissing();
        if (missing) {
            this.state.page = null;
            this.state.error = getMissingMessage(missing);
            return;
        }
        // The following pages and the PDF have these ones, even if the panel changes
        this.values = this.hasParameters ? this.parameters.save() : undefined;
        await this.loadPage(1);
    }

    /** The errors are shown in place of the page, to keep the designer usable. */
    async loadPage(number) {
        this.state.isLoading = true;
        this.state.error = "";
        try {
            this.state.page = await this.keepLast.add(
                this.orm.call("emerald.report", "get_page", [this.props.reportId], {
                    number,
                    definition: this.props.definition,
                    parameters: this.values,
                })
            );
        } catch (error) {
            if (!(error instanceof RPCError)) {
                throw error;
            }
            this.state.page = null;
            this.state.error = error.data?.message || error.message;
        } finally {
            this.state.isLoading = false;
        }
    }

    onZoomChange(ev) {
        this.state.zoom = Number(ev.target.value);
    }

    getSvgStyle({ width, height }) {
        const scale = (PIXELS_PER_POINT * this.state.zoom) / 100;
        return `width: ${width * scale}px; height: ${height * scale}px;`;
    }

    async downloadPdf() {
        this.state.isDownloading = true;
        try {
            if ((await this.props.beforeDownload?.()) === false) {
                return;
            }
            await download({
                url: `/emerald_reports/${this.props.reportId}/pdf`,
                data: {
                    company_ids: user.activeCompanies.map(({ id }) => id).join(","),
                    ...(this.values && { parameters: JSON.stringify(this.values) }),
                },
            });
        } finally {
            this.state.isDownloading = false;
        }
    }
}
