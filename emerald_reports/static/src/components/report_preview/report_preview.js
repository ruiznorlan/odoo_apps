// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onMounted, proxy, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { download } from "@web/core/network/download";
import { RPCError } from "@web/core/network/rpc";
import { Pager } from "@web/core/pager/pager";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { ParameterForm } from "../parameter_form/parameter_form";
import { getMissingMessage, useParameters } from "../parameter_form/print_parameters";
import { PIXELS_PER_POINT } from "../../core/units";

const EXPORT_FORMATS = [
    ["xlsx", _t("Excel, with the design")],
    ["xlsx_data", _t("Excel, only data")],
    ["csv", _t("CSV, only data")],
    ["docx", _t("Word")],
    ["html", _t("Web page (HTML)")],
];

/**
 * What other modules add to the menu to export: ``{ label, run(env, { reportId, reportName, parameters }) }``.
 * They work with the saved report.
 */
const exportActions = registry.category("emerald_reports.export_actions");

/**
 * Shows the pages composed by the server, one at a time. The PDF is made from
 * the same composition.
 */
export class ReportPreview extends Component {
    static template = "emerald_reports.ReportPreview";
    static components = { Dropdown, DropdownItem, Pager, ParameterForm };

    props = useProps({
        reportId: t.number(),
        /** Unsaved definition to preview, the stored one by default */
        definition: t.object().optional(),
        /** Records to print, all of them by default */
        recordIds: t.array().optional(),
        /** Values of the parameters, the last ones of the user by default */
        initialValues: t.object().optional(),
        /** Awaited before the download; it cancels the download by returning false */
        beforeDownload: t.function().optional(),
    });

    exportFormats = EXPORT_FORMATS;
    zoomLevels = [50, 75, 100, 125, 150, 200];
    state = proxy({
        page: null,
        error: "",
        zoom: 100,
        isLoading: false,
        isDownloading: false,
        showParameters: true,
        groups: [],
        alerts: [],
        showGroups: false,
        /** Text that has been searched for, where it is and which one is being shown */
        searched: "",
        matches: [],
        match: 0,
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.keepLast = new KeepLast();
        this.parameters = useParameters(this.props.reportId, () => this.props.definition, this.props.initialValues);
        // After the one of the parameters. The panel is not left waiting for the first page
        onMounted(() => this.applyParameters());
    }

    /** They work with the whole report. */
    get exportActions() {
        return this.props.recordIds ? [] : exportActions.getEntries();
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
        this.state.searched = "";
        this.state.matches = [];
        await this.loadPage(1, true);
    }

    /** Arguments that identify what is being shown. */
    get execution() {
        return { definition: this.props.definition, parameters: this.values, record_ids: this.props.recordIds };
    }

    /** The errors are shown in place of the page, to keep the designer usable. */
    async loadPage(number, withGroups = false) {
        await this.load(async () => {
            const page = await this.keepLast.add(
                this.orm.call("emerald.report", "get_page", [this.props.reportId], {
                    number,
                    with_groups: withGroups,
                    ...this.execution,
                })
            );
            this.state.page = page;
            if (withGroups) {
                this.state.groups = page.groups;
                this.state.alerts = page.alerts;
            }
        });
    }

    async load(callback) {
        this.state.isLoading = true;
        this.state.error = "";
        try {
            await callback();
        } catch (error) {
            if (!(error instanceof RPCError)) {
                throw error;
            }
            this.state.page = null;
            this.state.alerts = [];
            this.state.error = error.data?.message || error.message;
        } finally {
            this.state.isLoading = false;
        }
    }

    // -------------------------------------------------------------------------
    // Search
    // -------------------------------------------------------------------------

    async onSearchKeydown(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        const text = ev.target.value.trim();
        if (text === this.state.searched) {
            await this.showMatch(this.state.match + (ev.shiftKey ? -1 : 1));
            return;
        }
        // If there is an error, the previous ones would hide it
        this.state.matches = [];
        this.state.searched = "";
        await this.load(async () => {
            const matches = await this.keepLast.add(
                this.orm.call("emerald.report", "find_text", [this.props.reportId, text], this.execution)
            );
            this.state.searched = text;
            this.state.matches = matches;
        });
        // From the page that is being read
        const next = this.state.matches.findIndex(({ page }) => page >= (this.state.page?.number || 1));
        await this.showMatch(Math.max(next, 0));
    }

    async showMatch(index) {
        const { matches, page } = this.state;
        if (matches.length) {
            this.state.match = (index + matches.length) % matches.length;
            const { page: number } = matches[this.state.match];
            if (number !== page?.number) {
                await this.loadPage(number);
            }
        }
    }

    /** Return the found texts of the page: ``[{ item, isCurrent }]``. */
    get highlights() {
        const { matches, match, page } = this.state;
        return matches.flatMap(({ page: number, item }, index) =>
            number === page.number && page.items[item] ? [{ item: page.items[item], isCurrent: index === match }] : []
        );
    }

    /** Read aloud when the page changes. */
    get pageStatus() {
        const { page } = this.state;
        return page ? _t("Page %(number)s of %(total)s", { number: page.number, total: page.page_count }) : "";
    }

    get searchStatus() {
        const { searched, matches, match } = this.state;
        if (!searched) {
            return "";
        }
        return matches.length ? _t("%(number)s of %(total)s", { number: match + 1, total: matches.length }) : _t("Not found");
    }

    // -------------------------------------------------------------------------
    // Detail
    // -------------------------------------------------------------------------

    getLinkTitle({ record, subreport }) {
        if (subreport) {
            return _t("Open the subreport");
        }
        return record ? _t("Open the record") : _t("See the records of this total");
    }

    async openLink({ record, model, group, subreport, index }) {
        if (subreport) {
            await this.action.doAction(
                await this.orm.call("emerald.report", "get_subreport_action", [this.props.reportId, subreport, index], this.execution)
            );
            return;
        }
        if (record) {
            await this.action.doAction({
                type: "ir.actions.act_window",
                res_model: model || this.state.page.model,
                res_id: record,
                views: [[false, "form"]],
            });
            return;
        }
        await this.action.doAction(
            await this.orm.call("emerald.report", "get_group_action", [this.props.reportId, group], this.execution)
        );
    }

    async openAlert({ name, ids }) {
        await this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: this.state.page.model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [["id", "in", ids]],
            context: { active_test: false, create: false },
        });
    }

    onZoomChange(ev) {
        this.state.zoom = Number(ev.target.value);
    }

    getSvgStyle({ width, height }) {
        const scale = (PIXELS_PER_POINT * this.state.zoom) / 100;
        return `width: ${width * scale}px; height: ${height * scale}px;`;
    }

    /** Run something with the saved report. */
    async withSavedReport(callback) {
        this.state.isDownloading = true;
        try {
            if ((await this.props.beforeDownload?.()) === false) {
                return;
            }
            await callback();
        } finally {
            this.state.isDownloading = false;
        }
    }

    async downloadFile(format) {
        await this.withSavedReport(() =>
            download({
                url: `/emerald_reports/${this.props.reportId}/${format}`,
                data: {
                    company_ids: user.activeCompanies.map(({ id }) => id).join(","),
                    ...(this.props.recordIds && { record_ids: this.props.recordIds.join(",") }),
                    ...(this.values && { parameters: JSON.stringify(this.values) }),
                },
            })
        );
    }

    async runExportAction(action) {
        await this.withSavedReport(() =>
            action.run(this.env, { reportId: this.props.reportId, parameters: this.values || {} })
        );
    }
}
