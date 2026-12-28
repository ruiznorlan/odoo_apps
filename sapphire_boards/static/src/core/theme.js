// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

const DARK_KEY = "sapphire_boards.dark";

/** The colors of the charts, checked for color blindness on the background of each mode. */
const COLORS = {
    light: {
        series: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"],
        other: "#a9b1bd",
        text: "#1d2430",
        muted: "#5d6675",
        line: "#e1e5eb",
        card: "#ffffff",
    },
    dark: {
        series: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"],
        other: "#5b6473",
        text: "#eceff4",
        muted: "#a3abb8",
        line: "#333842",
        card: "#1f2229",
    },
};

/** For each color of the charts: a deep one, where the white is read, and a background where the texts are read. */
const DEEP = ["#1f62b5", "#b4490f", "#00755e", "#8a5a00", "#b03a72"];
const PIECE_COLORS = {
    light: { tint: ["#e3eefc", "#fde8dc", "#d9f4ed", "#fcefcf", "#fce4ee"], onTint: DEEP, up: "#00755e", down: "#b3261e" },
    dark: {
        tint: ["#1b2f4b", "#40271a", "#13372e", "#3a2c10", "#42212f"],
        onTint: ["#7db7f7", "#ffa377", "#4fd6b8", "#f0bb4d", "#f79abf"],
        up: "#3fd0ae",
        down: "#ff9086",
    },
};
export const COLOR_COUNT = DEEP.length;
const WHITE = "#ffffff";
const looks = new Map();

export function getColors(isDark) {
    return COLORS[isDark ? "dark" : "light"];
}

/**
 * How a piece looks in the style of its board. Always the same object for the same choices, not to draw the charts again.
 *
 * @param {boolean} isDark
 * @param {"plain" | "soft" | "header" | "bold"} style
 * @param {number} [color] the position of the chosen one
 * @param {boolean} [isTotal] if it is a figure, that is what the bold style fills
 * @returns {{ colors: object, css: string }} the colors for the charts, with the `main` and the `empty` ones, and those of its frame
 */
export function getLook(isDark, style, color = 0, isTotal = false) {
    const key = [isDark, style, color, isTotal].join();
    if (!looks.has(key)) {
        looks.set(key, createLook(isDark, style, color, isTotal));
    }
    return looks.get(key);
}

function createLook(isDark, style, color, isTotal) {
    const base = getColors(isDark);
    const { tint, onTint, up, down } = PIECE_COLORS[isDark ? "dark" : "light"];
    const deep = DEEP[color];
    // `empty` is what has no data in a map: it cannot look like a low value
    let colors = { ...base, main: base.series[color], empty: base.line };
    const css = { "--Piece-chip": tint[color], "--Piece-on-chip": onTint[color], "--Piece-band": deep };
    if (style !== "plain") {
        Object.assign(css, { "--Piece-up": up, "--Piece-down": down });
    }
    if (style === "soft") {
        const line = mixColors(tint[color], onTint[color], 0.25);
        // The usual gray of what is not chosen would be lost on the color
        colors = { ...colors, card: tint[color], line, empty: base.card, other: mixColors(base.other, base.muted, 0.5), main: isDark ? base.series[color] : deep };
        Object.assign(css, { "--Piece-chip": deep, "--Piece-on-chip": WHITE, "--Sapphire-tint": mixColors(tint[color], onTint[color], 0.18) });
    } else if (style === "bold" && isTotal) {
        const soft = mixColors(deep, WHITE, 0.3);
        colors = { ...colors, card: deep, line: soft, text: WHITE, muted: WHITE, main: WHITE };
        Object.assign(css, {
            "--Piece-chip": mixColors(deep, WHITE, 0.18),
            "--Piece-on-chip": WHITE,
            "--Piece-up": WHITE,
            "--Piece-down": WHITE,
            "--Sapphire-main": WHITE,
            "--Sapphire-tint": mixColors(deep, WHITE, 0.18),
        });
    }
    for (const name of ["card", "line", "text", "muted"]) {
        css[`--Sapphire-${name}`] = colors[name];
    }
    css["--Piece-main"] = colors.main;
    return { colors, css: Object.entries(css).map(([name, value]) => `${name}: ${value}`).join("; ") };
}

function readColor(color) {
    return [1, 3, 5].map((start) => parseInt(color.slice(start, start + 2), 16));
}

export function mixColors(from, to, ratio) {
    const [a, b] = [readColor(from), readColor(to)];
    return `#${a.map((part, i) => Math.round(part + (b[i] - part) * ratio).toString(16).padStart(2, "0")).join("")}`;
}

/** Black or white, the one that is read better on a color. */
export function getTextColor(background) {
    const [red, green, blue] = readColor(background).map((part) => {
        const share = part / 255;
        return share <= 0.04045 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.179 ? "#000000" : WHITE;
}

export function readDarkMode() {
    return localStorage.getItem(DARK_KEY) === "1";
}

export function saveDarkMode(isDark) {
    localStorage.setItem(DARK_KEY, isDark ? "1" : "0");
}
