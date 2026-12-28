// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { session } from "@web/session";

/** The periods that the server understands. */
export const PERIODS = {
    all: _t("All dates"),
    day: _t("Today"),
    week: _t("This week"),
    month: _t("This month"),
    quarter: _t("This quarter"),
    year: _t("This year"),
    last_30_days: _t("Last 30 days"),
    last_month: _t("Last month"),
    last_quarter: _t("Last quarter"),
    last_year: _t("Last year"),
    custom: _t("Other dates..."),
};

function getStorageKey(boardId) {
    return `sapphire_boards.query.${session.db}.${user.userId}.${boardId}`;
}

function read(storage, boardId) {
    try {
        return JSON.parse(storage.getItem(getStorageKey(boardId))) || {};
    } catch {
        return {};
    }
}

/**
 * What a person chose the last time: the period and the filters stay in the browser, and the clicks on the charts only
 * until it is closed.
 *
 * @param {string} boardPeriod the one that the board opens with. It is used until another one is chosen
 */
export function readChoices(boardId, boardPeriod) {
    const { period, values } = read(localStorage, boardId);
    const { clicks } = read(sessionStorage, boardId);
    return {
        period: period?.id in PERIODS ? period : { id: boardPeriod },
        values: values && typeof values === "object" ? values : {},
        clicks: Array.isArray(clicks) ? clicks.filter((click) => click?.pieceId) : [],
    };
}

export function saveChoices(boardId, { period, values, clicks }, boardPeriod) {
    // Who did not choose follows the period of the board, also when it changes
    const chosen = period.id === boardPeriod ? undefined : period;
    localStorage.setItem(getStorageKey(boardId), JSON.stringify({ period: chosen, values }));
    sessionStorage.setItem(getStorageKey(boardId), JSON.stringify({ clicks }));
}

export function getFilterKey({ model, field }) {
    return `${model}.${field}`;
}

/**
 * What a piece asks the server for. The chart that was clicked keeps all its groups, to be able to choose another one.
 *
 * @returns {{ query: object, key: string, labels: string[] }} the key is the query as text, and the labels are those of the filters, in the same order
 */
export function getQuery({ period, values, clicks }, boardFilters, pieceId) {
    const filters = [];
    const labels = [];
    for (const boardFilter of boardFilters) {
        const chosen = values[getFilterKey(boardFilter)];
        if (chosen?.length) {
            filters.push({ model: boardFilter.model, groupby: boardFilter.field, values: [...chosen] });
            labels.push(boardFilter.label);
        }
    }
    for (const click of clicks) {
        if (click.pieceId !== pieceId) {
            filters.push({ model: click.model, groupby: click.groupby, values: [click.key] });
            labels.push(click.groupLabel);
            if (click.groupby2) {
                filters.push({ model: click.model, groupby: click.groupby2, values: [click.key2] });
                labels.push(click.groupLabel2);
            }
        }
    }
    const query = { period: { ...period }, filters };
    return { query, key: JSON.stringify(query), labels };
}
