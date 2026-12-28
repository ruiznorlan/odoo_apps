// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getOpacity, getScale, getTextColor, getTooltip } from "./common";

const MAX_NAMES = 3;
// The zones of each map that is loaded
const zones = {};
const loading = {};
// The island of Coco, far away in the ocean, would leave the rest of Costa Rica tiny
const BOUNDS = {
    cr: [
        [-86.1, 11.3],
        [-82.5, 8],
    ],
};

async function loadMap(name) {
    const response = await fetch(`/sapphire_boards/static/lib/maps/${name}.json`);
    if (!response.ok) {
        throw new Error(`The map ${name} could not be loaded.`);
    }
    const map = await response.json();
    window.echarts.registerMap(name, map);
    zones[name] = new Set(map.features.map(({ properties }) => properties.name));
}

pieceTypes.add(
    "map",
    {
        label: _t("Map"),
        size: { w: 12, h: 17 },
        source: "rows",
        hasLimit: false,
        options: ["color", "labels", "unit"],
        isOffered: (group) => ["res.country", "res.country.state"].includes(group.relation),
        load({ map }) {
            if (zones[map]) {
                return;
            }
            loading[map] ||= loadMap(map).finally(() => delete loading[map]);
            return loading[map];
        },
        getOptions(data, context) {
            const { colors, hasLabels, selected } = context;
            const rows = data.rows.filter((row) => zones[data.map].has(row.code));
            const scale = getScale(rows.length ? rows : [{ value: 0 }], data, context);
            return {
                visualMap: { ...scale.getOptions({ left: 0, bottom: 0 }), show: rows.length > 0 },
                series: [
                    {
                        type: "map",
                        map: data.map,
                        boundingCoords: BOUNDS[data.map],
                        left: 4,
                        right: 4,
                        top: 4,
                        bottom: 4,
                        selectedMode: false,
                        itemStyle: { areaColor: colors.line, borderColor: colors.card, borderWidth: 0.5 },
                        label: { show: false },
                        emphasis: { label: { show: hasLabels }, itemStyle: { areaColor: undefined, borderColor: colors.text, borderWidth: 1 } },
                        data: rows.map((row) => ({
                            name: row.code,
                            value: row.value,
                            row,
                            itemStyle: { opacity: getOpacity(row, selected) },
                            label: {
                                show: hasLabels,
                                color: getTextColor(scale.getColor(row.value)),
                                formatter: () => formatValue(row.value, data, { short: true }),
                            },
                        })),
                        labelLayout: { hideOverlap: true },
                        tooltip: {
                            formatter: ({ data: item }) => (item?.row ? getTooltip(`${item.row.label}: ${formatValue(item.row.value, data)}`) : ""),
                        },
                    },
                ],
            };
        },
        /** What has no place on the map is said, for the figures to add up. */
        getNote(data) {
            const outside = data.rows.filter((row) => !zones[data.map]?.has(row.code));
            if (!zones[data.map] || !outside.length) {
                return "";
            }
            const names = outside.slice(0, MAX_NAMES).map((row) => `${row.label} (${formatValue(row.value, data, { short: true })})`);
            if (outside.length > MAX_NAMES) {
                names.push(_t("%s more", outside.length - MAX_NAMES));
            }
            return _t("Not on the map: %s", names.join(", "));
        },
    },
    { sequence: 110 }
);
