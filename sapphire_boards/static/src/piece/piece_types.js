// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { registry } from "@web/core/registry";

/**
 * The types of piece. Each one is described in a single file, that nothing else needs to know:
 *
 * - `label`: its name for the user.
 * - `icon`: among those of Odoo.
 * - `component`: what draws it, that is `Chart` unless it says another one.
 * - `size`: the width and the height of a new piece, in cells of the grid.
 * - `source`: "total", "rows" or "own", if its contents are not data of Odoo.
 * - `isOffered(group)`: if the panel offers it for a way to split the data. By default, always.
 * - `options`: what can be chosen of how it looks: "color", "labels", "unit" and "shape".
 * - `hasLabels`: if the values are written when nobody chose it.
 * - `needs`: "groupby2", "measure2" or "goal", what the panel asks for besides the usual.
 * - `hasLimit`: false if it always shows everything.
 * - `canCompare(group)`: if it can show another period beside.
 * - `isEmpty(data)`: by default, without rows.
 * - `getProblem(data)`: why some data cannot be drawn, if there is a reason.
 *
 * And those that are charts, see `charts/`:
 *
 * - `getOptions(data, context)`: the options of ECharts. The items of the series with a `row` can be clicked.
 * - `clickAxis`: "x" or "y" if the click is on the whole strip of a category.
 * - `getMinHeight(data)`: the piece scrolls if it is lower.
 * - `getNote(data)`: what is not shown. It replaces the usual note.
 * - `load(data)`: a promise if something has to be loaded before, and nothing afterwards.
 */
export const pieceTypes = registry.category("sapphire_piece_types");

/** What the server needs to calculate a piece. */
export const DATA_FIELDS = [
    "piece_type",
    "model",
    "domain",
    "measure",
    "groupby",
    "limit",
    "sort",
    "date_field",
    "compare",
    "groupby2",
    "measure2",
    "goal",
    "goal_per",
];

export function pick(values, names) {
    return Object.fromEntries(names.filter((name) => name in values).map((name) => [name, values[name]]));
}

/** If two groups, clicked or received, are the same. Those of a heat map have two keys. */
export function isSameGroup(group, other) {
    return Boolean(group && other) && group.key === other.key && group.key2 === other.key2;
}

/** The chart that usually answers best, by the type of what splits the data. */
export function suggestType(group) {
    if (!group) {
        return "kpi";
    }
    return { date: "line", boolean: "donut" }[group.type] || "bar";
}
