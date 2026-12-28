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

export function getColors(isDark) {
    return COLORS[isDark ? "dark" : "light"];
}

export function readDarkMode() {
    return localStorage.getItem(DARK_KEY) === "1";
}

export function saveDarkMode(isDark) {
    localStorage.setItem(DARK_KEY, isDark ? "1" : "0");
}
