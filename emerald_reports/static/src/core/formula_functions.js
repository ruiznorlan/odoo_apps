// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";

/** Must match FUNCTIONS in engine/formulas.py: [what is inserted, description] */
export const FORMULA_FUNCTIONS = [
    {
        label: _t("Conditions"),
        items: [
            ["If … Then … Else …", _t("One value or another")],
            ["Select … Case …: … Default: …", _t("A value for each case")],
            ["IsNull(…)", _t("Whether there is no value")],
            ["Coalesce(…, …)", _t("The first one with a value")],
            ["… In [\"a\", \"b\"]", _t("Whether it is one of the list")],
            ["… And …", _t("Both conditions")],
            ["… Or …", _t("One of the conditions")],
            ["Not …", _t("The opposite")],
        ],
    },
    {
        label: _t("Totals"),
        items: [
            ["Sum(…)", _t("Total of the report. With a second field, that of its group")],
            ["Average(…)", _t("Average")],
            ["Count(…)", _t("Number of values")],
            ["Minimum(…)", _t("Smallest value")],
            ["Maximum(…)", _t("Largest value")],
        ],
    },
    {
        label: _t("Texts"),
        items: [
            ["… & …", _t("Join values as text")],
            ["ToText(…, 2)", _t("Text of a value, with its decimals")],
            ["ToNumber(…)", _t("Number written in a text")],
            ["Upper(…)", _t("Uppercase")],
            ["Lower(…)", _t("Lowercase")],
            ["Proper(…)", _t("Capitalize each word")],
            ["Trim(…)", _t("Remove the spaces around")],
            ["Left(…, 3)", _t("First characters")],
            ["Right(…, 3)", _t("Last characters")],
            ["Mid(…, 1, 3)", _t("Characters from a position")],
            ["Length(…)", _t("Number of characters")],
            ["Replace(…, \"a\", \"b\")", _t("Replace a text")],
            ["Contains(…, \"a\")", _t("Whether it contains a text")],
            ["StartsWith(…, \"a\")", _t("Whether it starts with a text")],
            ["EndsWith(…, \"a\")", _t("Whether it ends with a text")],
            ["InStr(…, \"a\")", _t("Position of a text")],
            ["Replicate(\"-\", 10)", _t("Repeat a text")],
            ["InWords(…)", _t("Number or amount in words")],
            ["Code(…)", _t("Internal value of a list, or id of a record")],
        ],
    },
    {
        label: _t("Numbers"),
        items: [
            ["Round(…, 2)", _t("Round")],
            ["RoundUp(…, 0)", _t("Round up")],
            ["Truncate(…, 0)", _t("Remove decimals")],
            ["Floor(…)", _t("Previous integer")],
            ["Ceiling(…)", _t("Next integer")],
            ["Abs(…)", _t("Without its sign")],
            ["Sqr(…)", _t("Square root")],
            ["… Mod …", _t("Remainder of a division")],
            ["Greatest(…, …)", _t("The largest of several values")],
            ["Least(…, …)", _t("The smallest of several values")],
            ["Amount(…)", _t("Number of an amount, without its currency")],
            ["Currency(…)", _t("Currency of an amount")],
        ],
    },
    {
        label: _t("Dates"),
        items: [
            ["Today", _t("Current date")],
            ["Now", _t("Current date and time")],
            ["Date(2026, 1, 31)", _t("A date. With a single value, its day")],
            ["Year(…)", _t("Year")],
            ["Month(…)", _t("Month")],
            ["Day(…)", _t("Day")],
            ["Hour(…)", _t("Hour")],
            ["Minute(…)", _t("Minute")],
            ["WeekDay(…)", _t("Day of the week: 1 is Monday")],
            ["MonthName(Month(…))", _t("Name of a month")],
            ["WeekdayName(WeekDay(…))", _t("Name of a day")],
            ["LastDay(…)", _t("Last day of its month")],
            ["DateAdd(\"month\", 1, …)", _t("Add days, weeks, months, quarters or years")],
            ["DateDiff(\"day\", …, …)", _t("Time between two dates")],
        ],
    },
];

/** Must match ELEMENT_CONDITIONS and SECTION_CONDITIONS in engine/definition.py */
export const CONDITIONS = {
    hidden: { label: _t("Hide"), type: "boolean" },
    color: { label: _t("Color"), type: "color" },
    background: { label: _t("Background"), type: "color" },
    border_color: { label: _t("Border color"), type: "color" },
    bold: { label: _t("Bold"), type: "boolean" },
    italic: { label: _t("Italic"), type: "boolean" },
    underline: { label: _t("Underline"), type: "boolean" },
    new_page_before: { label: _t("New page before"), type: "boolean" },
    new_page_after: { label: _t("New page after"), type: "boolean" },
    alert: { label: _t("Condition"), type: "boolean" },
};

/** Formula of a text or of a value typed by the user, according to the type of its field. */
export function toLiteral(value, fieldType) {
    switch (fieldType) {
        case "integer":
        case "float":
        case "monetary": {
            const number = Number(value);
            return value.trim() && Number.isFinite(number) ? String(number) : null;
        }
        case "date":
        case "datetime": {
            const match = value.match(/^(\d{4})-(\d{2})-(\d{2})$/);
            return match && `Date(${match.slice(1).map(Number).join(", ")})`;
        }
        case "boolean":
            return value === "true" ? "true" : "false";
    }
    return `"${value.replaceAll('"', '""')}"`;
}
