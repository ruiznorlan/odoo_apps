// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { MultiRecordSelector } from "@web/core/record_selectors/multi_record_selector";
import { getFilterKey, PERIODS } from "../core/query";

// As in sapphire.board
const STYLES = { plain: _t("White"), soft: _t("Soft"), header: _t("Header"), bold: _t("Bold") };
const REFRESH_MINUTES = [0, 1, 5, 15, 30, 60];

/** The period and the filters of a board and, for who edits it, which filters it has. */
export class FilterBar extends Component {
    static template = "sapphire_boards.FilterBar";
    static components = { MultiRecordSelector };

    props = useProps({
        choices: t.object(),
        filters: t.array(),
        isEditing: t.boolean(),
        canClick: t.boolean(),
        candidates: t.array(),
        refreshMinutes: t.number(),
        boardPeriod: t.string(),
        onPeriod: t.function(),
        onValues: t.function(),
        onRemoveClick: t.function(),
        onChangeFilters: t.function(),
        onChangeRefresh: t.function(),
        onChangeBoardPeriod: t.function(),
        boardStyle: t.string(),
        hasIcons: t.boolean(),
        hasTrends: t.boolean(),
        onChangeLook: t.function(),
    });
    periods = PERIODS;
    styles = STYLES;
    // Other dates are only for who chooses them
    boardPeriods = Object.keys(PERIODS).filter((id) => id !== "custom");

    refreshOptions() {
        const { refreshMinutes } = this.props;
        const minutes = REFRESH_MINUTES.includes(refreshMinutes) ? REFRESH_MINUTES : [...REFRESH_MINUTES, refreshMinutes];
        return minutes.map((value) => ({
            value,
            label: value ? _t("Every %s min", value) : _t("When it is opened"),
        }));
    }

    getValues(filter) {
        return this.props.choices.values[getFilterKey(filter)] || [];
    }

    selectPeriod(id) {
        const { start, stop } = this.props.choices.period;
        this.props.onPeriod(id === "custom" ? { id, start, stop } : { id });
    }

    selectDay(side, value) {
        // While a year is typed, the browser gives 0002, 0020 and 0202 before 2026
        if (value && Number(value.split("-")[0]) < 1000) {
            return;
        }
        this.props.onPeriod({ ...this.props.choices.period, [side]: value || undefined });
    }

    selectOption(filter, index) {
        this.props.onValues(filter, index === "" ? [] : [filter.options[Number(index)][0]]);
    }

    selectRefresh(ev) {
        this.props.onChangeRefresh(Number(ev.target.value));
    }

    addFilter(ev) {
        const { model, field } = this.props.candidates[Number(ev.target.value)];
        ev.target.value = "";
        this.props.onChangeFilters("add_filter", model, field);
    }

    removeFilter({ model, field }) {
        this.props.onChangeFilters("remove_filter", model, field);
    }
}
