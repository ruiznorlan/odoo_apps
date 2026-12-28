// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillUnmount, signal, t, useEffect, useProps } from "@odoo/owl";
import { getChartOptions, getMinHeight } from "./chart_options";

export class Chart extends Component {
    static template = "sapphire_boards.Chart";

    props = useProps({ type: t.string(), data: t.object(), colors: t.object(), label: t.string(), selected: t.object().optional(), onSelect: t.function().optional() });
    rootRef = signal.ref();

    minHeight() {
        return getMinHeight(this.props.type, this.props.data);
    }

    /** @param {number} index the place of the group among the rows */
    select(index) {
        const row = this.props.data.rows[index];
        if (row) {
            this.props.onSelect?.(row);
        }
    }

    setup() {
        this.chart = null;
        this.observer = new ResizeObserver(() => this.chart?.resize());
        useEffect(() => {
            const el = this.rootRef();
            const { type, data, colors, selected } = this.props;
            if (!el) {
                return;
            }
            if (!this.chart) {
                this.chart = window.echarts.init(el, null, { renderer: "svg" });
                this.observer.observe(el);
                this.chart.on("click", ({ data }) => this.props.type === "pie" && this.select(data.row));
                // On the whole strip of a bar or a point, that are hard to hit
                this.chart.getZr().on("click", ({ offsetX, offsetY }) => {
                    const { type } = this.props;
                    if (type !== "pie") {
                        const finder = type === "bar" ? { yAxisIndex: 0 } : { xAxisIndex: 0 };
                        this.select(this.chart.convertFromPixel(finder, type === "bar" ? offsetY : offsetX));
                    }
                });
            }
            this.chart.setOption(getChartOptions(type, data, colors, getComputedStyle(el).fontFamily, selected), true);
        });
        onWillUnmount(() => {
            this.observer.disconnect();
            this.chart?.dispose();
            this.chart = null;
        });
    }
}
