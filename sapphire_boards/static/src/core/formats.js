// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { formatCurrency, getCurrency } from "@web/core/currency";
import { localization } from "@web/core/l10n/localization";
import { user } from "@web/core/user";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";

// Odoo writes 1.2G for a thousand millions: here it is written as in the language of the user. With the separators of
// Odoo, that can be others: the comma cannot mean thousands in a table and decimals in the chart next to it.
function formatShort(value) {
    const separators = { decimal: localization.decimalPoint, group: localization.thousandsSep };
    return new Intl.NumberFormat(user.lang, { notation: "compact", maximumFractionDigits: 1 })
        .formatToParts(value)
        .map((part) => separators[part.type] ?? part.value)
        .join("");
}

function addSymbol(text, currencyId) {
    const currency = getCurrency(currencyId);
    if (!currency) {
        return text;
    }
    return currency.position === "after" ? `${text}\u00a0${currency.symbol}` : `${currency.symbol}\u00a0${text}`;
}

/**
 * @param {number} value
 * @param {{ type: string, currency_id?: number, unit?: string }} data the answer of the server for a piece, and the unit that the user wrote
 * @param {{ short?: boolean }} [options] `short` writes 1.2 M instead of 1,200,000
 */
export function formatValue(value, data, options) {
    const text = formatNumber(value, data, options);
    return data.unit ? `${text}\u00a0${data.unit}` : text;
}

function formatNumber(value, data, { short = false } = {}) {
    if (short && Math.abs(value) >= 1000) {
        const text = formatShort(value);
        return data.type === "monetary" ? addSymbol(text, data.currency_id) : text;
    }
    if (data.type === "monetary") {
        const digits = short && Number.isInteger(value) ? [69, 0] : undefined;
        return formatCurrency(value, data.currency_id, { digits });
    }
    if (data.type === "integer") {
        return formatInteger(value);
    }
    return formatFloat(value);
}
