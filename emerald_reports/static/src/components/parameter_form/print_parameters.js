// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { isEmptyValue } from "../../core/parameters";
import { ParameterForm } from "./parameter_form";

const getStorageKey = (reportId) => `emerald_reports.parameters.${user.userId}.${reportId}`;

/**
 * Parameters of a report, with the last values that the user chose in this browser.
 *
 * @param {number} reportId
 * @param {() => Object | undefined} getDefinition the one that is not saved yet, if any
 * @param {Object} [initialValues] to use them instead of the last ones, that are kept
 */
export function useParameters(reportId, getDefinition = () => undefined, initialValues = undefined) {
    const orm = useService("orm");
    const state = proxy({ parameters: [], values: {} });
    onWillStart(async () => {
        let stored = initialValues || {};
        try {
            stored = initialValues || JSON.parse(browser.localStorage.getItem(getStorageKey(reportId))) || {};
        } catch {
            // They are only a convenience
        }
        const definition = getDefinition();
        state.parameters = await orm.call("emerald.report", "get_parameters", [[reportId]], {
            values: stored,
            definition,
        });
        state.values = Object.fromEntries(state.parameters.map(({ name, value }) => [name, value]));
    });
    return {
        state,
        /** Return the label of the first parameter that has to be filled in. */
        getMissing: () =>
            state.parameters.find(
                (parameter) => parameter.required && isEmptyValue(parameter, state.values[parameter.name])
            )?.label,
        save() {
            const serialized = JSON.stringify(state.values);
            if (initialValues) {
                return JSON.parse(serialized);
            }
            try {
                browser.localStorage.setItem(getStorageKey(reportId), serialized);
            } catch {
                // The storage is full or disabled
            }
            return JSON.parse(serialized);
        },
    };
}

export function getMissingMessage(label) {
    return _t("Fill in “%s” to open this report.", label);
}

/** Asks for the parameters before printing from the Print menu. */
export class PrintParametersDialog extends Component {
    static template = "emerald_reports.PrintParametersDialog";
    static components = { Dialog, ParameterForm };

    props = useProps({
        close: t.function(),
        reportId: t.number(),
        title: t.string(),
        onPrint: t.function(),
    });
    state = proxy({ error: "" });

    setup() {
        this.parameters = useParameters(this.props.reportId);
    }

    onClickPrint() {
        const missing = this.parameters.getMissing();
        if (missing) {
            this.state.error = getMissingMessage(missing);
            return;
        }
        this.props.onPrint(this.parameters.save());
        this.props.close();
    }
}
