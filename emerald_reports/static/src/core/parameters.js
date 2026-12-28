// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";

export const PARAMETER_TYPES = {
    text: _t("Text"),
    number: _t("Number"),
    date: _t("Date"),
    boolean: _t("Yes or no"),
    record: _t("Records"),
};

/** Type of a parameter as a field, to know how to print it. Must match FIELD_TYPES in engine/parameters.py */
const FIELD_TYPES = { text: "char", number: "float", date: "date", boolean: "boolean", record: "char" };

/** Type of the parameter that asks for a value of a field */
export const TYPES_BY_FIELD = {
    char: "text",
    text: "text",
    selection: "text",
    integer: "number",
    float: "number",
    monetary: "number",
    date: "date",
    datetime: "date",
    boolean: "boolean",
    many2one: "record",
};

/** Must match RELATIVE_DATES in engine/definition.py */
export const RELATIVE_DATES = [
    ["today", _t("Today")],
    ["yesterday", _t("Yesterday")],
    ["tomorrow", _t("Tomorrow")],
    ["week_start", _t("Start of this week")],
    ["week_end", _t("End of this week")],
    ["previous_week_start", _t("Start of the previous week")],
    ["previous_week_end", _t("End of the previous week")],
    ["month_start", _t("Start of this month")],
    ["month_end", _t("End of this month")],
    ["previous_month_start", _t("Start of the previous month")],
    ["previous_month_end", _t("End of the previous month")],
    ["quarter_start", _t("Start of this quarter")],
    ["quarter_end", _t("End of this quarter")],
    ["previous_quarter_start", _t("Start of the previous quarter")],
    ["previous_quarter_end", _t("End of the previous quarter")],
    ["year_start", _t("Start of this year")],
    ["year_end", _t("End of this year")],
    ["previous_year_start", _t("Start of the previous year")],
    ["previous_year_end", _t("End of the previous year")],
];

export const RULE_OPERATORS = {
    "=": _t("is"),
    "!=": _t("is not"),
    ilike: _t("contains"),
    child_of: _t("is, or depends on it"),
    "<": _t("less than"),
    "<=": _t("up to"),
    ">": _t("greater than"),
    ">=": _t("from"),
};

export function getParameterFieldType({ type, multiple, range }) {
    return multiple || range ? "char" : FIELD_TYPES[type];
}

/** Must match _rules in engine/definition.py */
export function getRuleOperators({ type, multiple, range }) {
    if (range) {
        return ["="];
    }
    if (type === "record") {
        return ["=", "!=", "child_of"];
    }
    if (multiple) {
        return ["=", "!="];
    }
    if (type === "text") {
        return ["=", "!=", "ilike"];
    }
    return type === "boolean" ? ["=", "!="] : ["=", "!=", "<", "<=", ">", ">="];
}

export function isEmptyValue({ range, multiple }, value) {
    if (range) {
        return [value?.from, value?.to].some((item) => item === null || item === undefined || item === "");
    }
    return multiple ? !value?.length : value === null || value === undefined || value === "";
}

/** Return the value written as text, or undefined if it is not valid. */
export function parseValue(type, text) {
    text = text.trim();
    if (type === "number") {
        const number = Number(text.replace(",", "."));
        return text && Number.isFinite(number) ? number : undefined;
    }
    if (type === "date") {
        return luxon.DateTime.fromISO(text).isValid ? text : undefined;
    }
    return text || undefined;
}
