// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

/** The definition uses points; the designer shows centimeters. */
export const POINTS_PER_CM = 72 / 2.54;
export const PIXELS_PER_POINT = 96 / 72;

const GRID_CM = 0.1;

export function roundPoints(points) {
    return Math.round(points * 100) / 100;
}

export function snap(points) {
    const cells = Math.round(points / POINTS_PER_CM / GRID_CM);
    return roundPoints(cells * GRID_CM * POINTS_PER_CM);
}

export function toCm(points) {
    return Math.round((points / POINTS_PER_CM) * 100) / 100;
}

export function fromCm(cm) {
    return roundPoints(cm * POINTS_PER_CM);
}
