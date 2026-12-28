// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { RELATIVE_DATES } from "../../core/parameters";
import { ParameterInput } from "../parameter_input/parameter_input";

/** Asks for the values of all the parameters of a report. */
export class ParameterForm extends Component {
    static template = "emerald_reports.ParameterForm";
    static components = { ParameterInput };

    props = useProps({
        parameters: t.array(),
        /** Proxy that is changed here */
        values: t.object(),
        /** Also accept dates like “start of this month”, that are not the same each time */
        hasRelativeDates: t.boolean().optional(false),
        onChange: t.function().optional(() => () => {}),
    });
    relativeDates = RELATIVE_DATES;
    ends = { from: _t("From"), to: _t("To") };

    /** Return the records to choose from, given the value of the parameter that this one depends on. */
    getDomain({ domain, parent, parent_field: field }) {
        const value = this.props.values[parent];
        const ids = Array.isArray(value) ? value : value ? [value] : [];
        return ids.length ? [...domain, [field, "in", ids]] : domain;
    }

    update({ name }, value) {
        this.props.values[name] = value;
        this.clearChildren(name);
        this.props.onChange();
    }

    getValue({ name }, end) {
        return end ? this.props.values[name]?.[end] : this.props.values[name];
    }

    setValue(parameter, end, value) {
        if (end) {
            this.updateEnd(parameter, end, value);
        } else {
            this.update(parameter, value);
        }
    }

    canBeRelative({ type, multiple, options }) {
        return this.props.hasRelativeDates && type === "date" && !multiple && !options.length;
    }

    isRelative(value) {
        return RELATIVE_DATES.some(([name]) => name === value);
    }

    clearChildren(name) {
        for (const child of this.props.parameters.filter(({ parent }) => parent === name)) {
            this.props.values[child.name] = child.multiple ? [] : null;
            this.clearChildren(child.name);
        }
    }

    updateEnd({ name }, end, value) {
        this.props.values[name] = { ...this.props.values[name], [end]: value };
        this.props.onChange();
    }
}
