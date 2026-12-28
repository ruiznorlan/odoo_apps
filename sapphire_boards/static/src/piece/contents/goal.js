// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../../core/formats";
import { pieceTypes } from "../piece_types";

/** A total beside what is expected of it, as a bar or as a gauge. */
export class Goal extends Component {
    static template = "sapphire_boards.Goal";

    props = useProps({ data: t.object(), colors: t.object(), options: t.object() });

    formatValue(value, options) {
        return formatValue(value, this.props.data, options);
    }

    /** The part of a goal for some days can have decimals, also if what is measured has not. */
    formatGoal(options) {
        const { data } = this.props;
        const type = data.type === "integer" && !Number.isInteger(data.goal) ? "float" : data.type;
        return formatValue(data.goal, { ...data, type }, options);
    }

    /** Below 100 until it is reached, however close it is. */
    percentage() {
        const { total, goal } = this.props.data;
        const percentage = (total / goal) * 100;
        return percentage < 100 ? Math.floor(percentage) : Math.round(percentage);
    }

    /** How much of the bar is filled. */
    filled() {
        return Math.min(100, Math.max(0, this.percentage()));
    }

    color() {
        return this.props.colors.series[this.props.options.color || 0];
    }
}

pieceTypes.add(
    "goal",
    {
        label: _t("Goal"),
        component: Goal,
        size: { w: 6, h: 8 },
        source: "total",
        needs: "goal",
        options: ["shape", "color", "unit"],
        getProblem({ goal, follows_period }) {
            if (goal === null && !follows_period) {
                return _t("The goal depends on the period, and this data does not follow it.");
            }
            if (goal === null) {
                return _t("Choose a period to see the goal.");
            }
            return !(goal > 0) && _t("Write a goal greater than zero.");
        },
    },
    { sequence: 20 }
);
