// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { downloadFile } from "@web/core/network/download";

const EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const PIXEL_RATIO = 2;
const TITLE_HEIGHT = 44;

/** A name that every system accepts, that is still the one of the board or the piece. */
export function getFileName(name, extension) {
    return `${name.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, " ").trim() || "Sapphire Boards"}.${extension}`;
}

export function saveExcel(content, name) {
    const bytes = Uint8Array.from(atob(content), (char) => char.charCodeAt(0));
    downloadFile(new Blob([bytes], { type: EXCEL_TYPE }), getFileName(name, "xlsx"), EXCEL_TYPE);
}

export function saveBoard(data, name) {
    downloadFile(JSON.stringify(data, null, 2), getFileName(name, "json"), "application/json");
}

/**
 * Save a chart as an image, with its title. It is drawn again, as the one on the screen is not made of pixels.
 *
 * @param {HTMLElement} el the element of the chart
 * @returns {Promise<boolean>} false if there is no chart, such as in a donut with negative values
 */
export async function saveImage(el, name, colors) {
    const chart = el && window.echarts.getInstanceByDom(el);
    if (!chart) {
        return false;
    }
    const width = chart.getWidth();
    const height = chart.getHeight();
    const copy = window.echarts.init(document.createElement("div"), null, {
        renderer: "canvas",
        width,
        height,
        devicePixelRatio: PIXEL_RATIO,
    });
    const canvas = document.createElement("canvas");
    try {
        copy.setOption({ ...chart.getOption(), animation: false });
        canvas.width = width * PIXEL_RATIO;
        canvas.height = (height + TITLE_HEIGHT) * PIXEL_RATIO;
        const context = canvas.getContext("2d");
        context.fillStyle = colors.card;
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.fillStyle = colors.text;
        context.font = `600 ${16 * PIXEL_RATIO}px ${getComputedStyle(el).fontFamily}`;
        context.fillText(name, 12 * PIXEL_RATIO, 28 * PIXEL_RATIO, canvas.width - 24 * PIXEL_RATIO);
        context.drawImage(copy.renderToCanvas({ pixelRatio: PIXEL_RATIO }), 0, TITLE_HEIGHT * PIXEL_RATIO);
    } finally {
        copy.dispose();
    }
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    downloadFile(blob, getFileName(name, "png"), "image/png");
    return true;
}
