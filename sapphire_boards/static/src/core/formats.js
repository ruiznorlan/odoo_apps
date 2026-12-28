// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { formatCurrency } from "@web/core/currency";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";

/**
 * @param {number} value
 * @param {{ type: string, currency_id?: number }} data the answer of the server for a piece
 * @param {{ short?: boolean }} [options] `short` writes 1.2M instead of 1,200,000
 */
export function formatValue(value, data, { short = false } = {}) {
    const humanReadable = short && Math.abs(value) >= 1000;
    if (data.type === "monetary") {
        const digits = humanReadable ? [69, 1] : short && Number.isInteger(value) ? [69, 0] : undefined;
        return formatCurrency(value, data.currency_id, { humanReadable, digits });
    }
    if (data.type === "integer") {
        return formatInteger(value, { humanReadable, decimals: 1 });
    }
    return formatFloat(value, { humanReadable, decimals: 1 });
}
