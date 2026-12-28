// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillUnmount, signal, t, useEffect, useProps } from "@odoo/owl";
import { getChartOptions, getMinHeight } from "./chart_options";

export class Chart extends Component {
    static template = "sapphire_boards.Chart";

    props = useProps({ type: t.string(), data: t.object(), colors: t.object(), label: t.string() });
    rootRef = signal.ref();

    minHeight() {
        return getMinHeight(this.props.type, this.props.data);
    }

    setup() {
        this.chart = null;
        this.observer = new ResizeObserver(() => this.chart?.resize());
        useEffect(() => {
            const el = this.rootRef();
            const { type, data, colors } = this.props;
            if (!el) {
                return;
            }
            if (!this.chart) {
                this.chart = window.echarts.init(el, null, { renderer: "svg" });
                this.observer.observe(el);
            }
            this.chart.setOption(getChartOptions(type, data, colors, getComputedStyle(el).fontFamily), true);
        });
        onWillUnmount(() => {
            this.observer.disconnect();
            this.chart?.dispose();
            this.chart = null;
        });
    }
}
