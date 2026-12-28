// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { _t } from "@web/core/l10n/translation";
import { deserializeDate, serializeDate } from "@web/core/l10n/dates";
import { MultiRecordSelector } from "@web/core/record_selectors/multi_record_selector";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { parseValue } from "../../core/parameters";

/** Asks for the value of a parameter, or for one of the ends of its range. */
export class ParameterInput extends Component {
    static template = "emerald_reports.ParameterInput";
    static components = { DateTimeInput, MultiRecordSelector, RecordSelector };

    props = useProps({
        /** As described by the server */
        parameter: t.object(),
        value: t.any(),
        /** Records to choose from */
        domain: t.array().optional(() => []),
        label: t.string().optional(),
        update: t.function(),
    });

    get label() {
        return this.props.label || this.props.parameter.label;
    }

    get kind() {
        const { type, multiple, options } = this.props.parameter;
        if (type === "record") {
            return multiple ? "records" : "record";
        }
        if (options.length) {
            return multiple ? "checkboxes" : "select";
        }
        if (type === "boolean") {
            return "select";
        }
        return multiple ? "lines" : type;
    }

    get options() {
        const { type, options } = this.props.parameter;
        return type === "boolean"
            ? [
                  { value: true, label: _t("Yes") },
                  { value: false, label: _t("No") },
              ]
            : options;
    }

    get selectedIndex() {
        return this.options.findIndex(({ value }) => value === this.props.value);
    }

    get date() {
        return this.props.value ? deserializeDate(this.props.value) : false;
    }

    onDateChange(value) {
        this.props.update(value ? serializeDate(value) : null);
    }

    onSelect(ev) {
        const option = this.options[ev.target.value];
        this.props.update(option ? option.value : null);
    }

    onToggle(option, isChecked) {
        const values = (this.props.value || []).filter((value) => value !== option.value);
        this.props.update(isChecked ? [...values, option.value] : values);
    }

    onChange(ev) {
        const value = parseValue(this.props.parameter.type, ev.target.value);
        this.props.update(value === undefined ? null : value);
    }

    onLinesChange(ev) {
        const values = ev.target.value
            .split("\n")
            .map((line) => parseValue(this.props.parameter.type, line))
            .filter((value) => value !== undefined);
        this.props.update(values);
        ev.target.value = values.join("\n");
    }
}
