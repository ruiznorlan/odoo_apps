// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";
import { getOpacity, getScale, getTooltip, getValueColor } from "./common";

const MAX_NAMES = 3;
// The colors and their two amounts, at the left of the map
const SCALE_WIDTH = 72;
// The zones of each map that is loaded, and the box where each one is: its west, south, east and north
const zones = {};
const loading = {};
// The smallest part of the world that is shown, in degrees, to know which one it is
const MIN_WIDTH = 70;
const MIN_HEIGHT = 40;
// The island of Coco, far away in the ocean, would leave the rest of Costa Rica tiny
const COSTA_RICA = [
    [-86.1, 11.3],
    [-82.5, 8],
];

function getBox({ coordinates }) {
    const points = coordinates.flat(Infinity);
    const box = [Infinity, Infinity, -Infinity, -Infinity];
    points.forEach((value, index) => {
        const side = index % 2;
        box[side] = Math.min(box[side], value);
        box[side + 2] = Math.max(box[side + 2], value);
    });
    return box;
}

/** The part of the map with data: a small country could not be seen in the whole world. */
function getBounds(map, rows) {
    if (map === "cr") {
        return COSTA_RICA;
    }
    if (!rows.length) {
        return;
    }
    const boxes = rows.map((row) => zones[map].get(row.code));
    const [west, south] = [0, 1].map((side) => Math.min(...boxes.map((box) => box[side])));
    const [east, north] = [2, 3].map((side) => Math.max(...boxes.map((box) => box[side])));
    const marginX = Math.max(5, (MIN_WIDTH - (east - west)) / 2);
    const marginY = Math.max(5, (MIN_HEIGHT - (north - south)) / 2);
    return [
        [Math.max(-180, west - marginX), Math.min(84, north + marginY)],
        [Math.min(180, east + marginX), Math.max(-57, south - marginY)],
    ];
}

async function loadMap(name) {
    const response = await fetch(`/sapphire_boards/static/lib/maps/${name}.json`);
    if (!response.ok) {
        throw new Error(`The map ${name} could not be loaded.`);
    }
    const map = await response.json();
    window.echarts.registerMap(name, map);
    zones[name] = new Map(map.features.map(({ properties, geometry }) => [properties.name, getBox(geometry)]));
}

pieceTypes.add(
    "map",
    {
        label: _t("Map"),
        icon: "map",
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
                        boundingCoords: getBounds(data.map, rows),
                        left: rows.length ? SCALE_WIDTH : 4,
                        right: 4,
                        top: 4,
                        bottom: 4,
                        selectedMode: false,
                        itemStyle: { areaColor: colors.empty, borderColor: colors.card, borderWidth: 0.5 },
                        label: { show: false },
                        emphasis: { label: { show: hasLabels }, itemStyle: { areaColor: undefined, borderColor: colors.text, borderWidth: 1 } },
                        data: rows.map((row) => ({
                            name: row.code,
                            value: row.value,
                            row,
                            itemStyle: { opacity: getOpacity(row, selected) },
                            label: {
                                show: hasLabels,
                                color: getValueColor(row, scale, context),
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
