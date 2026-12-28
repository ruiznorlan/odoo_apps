// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillUnmount, signal, t, useEffect, useOnChange, useProps } from "@odoo/owl";
import { getBaseOptions } from "./charts/common";
import { pieceTypes } from "./piece_types";

export class Chart extends Component {
    static template = "sapphire_boards.Chart";

    props = useProps({
        type: t.string(),
        data: t.object(),
        colors: t.object(),
        label: t.string(),
        options: t.object(),
        selected: t.object().optional(),
        onSelect: t.function().optional(),
    });
    rootRef = signal.ref();
    // What some types load before drawing: the times that it ended, and if it failed
    loads = signal(0);
    hasFailed = signal(false);

    definition() {
        return pieceTypes.get(this.props.type);
    }

    minHeight() {
        return this.definition().getMinHeight?.(this.props.data) || 0;
    }

    note() {
        this.loads();
        return this.definition().getNote?.(this.props.data);
    }

    select(row) {
        if (row) {
            this.props.onSelect?.(row);
        }
    }

    /** @returns {boolean} if the chart can be drawn */
    isReady() {
        this.loads();
        if (this.hasFailed()) {
            return false;
        }
        const loading = this.definition().load?.(this.props.data);
        if (!loading) {
            return true;
        }
        loading.then(
            () => this.loads.set(this.loads() + 1),
            () => this.hasFailed.set(true)
        );
        return false;
    }

    createChart(el) {
        this.chart = window.echarts.init(el, null, { renderer: "svg" });
        this.observer.observe(el);
        this.chart.on("click", ({ data }) => this.select(data?.row));
        // On the whole strip of a bar or a point, that are hard to hit
        this.chart.getZr().on("click", ({ offsetX, offsetY }) => {
            const { clickAxis } = this.definition();
            if (clickAxis) {
                const index = this.chart.convertFromPixel({ [`${clickAxis}AxisIndex`]: 0 }, clickAxis === "y" ? offsetY : offsetX);
                this.select(this.props.data.rows[index]);
            }
        });
    }

    setup() {
        this.chart = null;
        // With new data, it is tried again
        useOnChange(
            () => [this.props.data],
            () => this.hasFailed.set(false)
        );
        this.observer = new ResizeObserver(() => this.chart?.resize());
        useEffect(() => {
            const el = this.rootRef();
            if (!el || !this.isReady()) {
                return;
            }
            if (!this.chart) {
                this.createChart(el);
            }
            const { data, colors, options, selected } = this.props;
            const definition = this.definition();
            const base = getBaseOptions(data, colors, getComputedStyle(el).fontFamily);
            const own = definition.getOptions(data, {
                colors,
                color: colors.series[options.color || 0],
                hasLabels: options.labels ?? Boolean(definition.hasLabels),
                selected,
            });
            this.chart.setOption({ ...base, ...own, tooltip: { ...base.tooltip, ...own.tooltip } }, true);
        });
        onWillUnmount(() => {
            this.observer.disconnect();
            this.chart?.dispose();
            this.chart = null;
        });
    }
}
