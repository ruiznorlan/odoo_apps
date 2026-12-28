// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, computed, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Chart } from "./chart";
import { Rows } from "./contents/rows";
import { pieceTypes } from "./piece_types";

const NO_OPTIONS = {};

/** The data of a piece, or why there are none. Shared by the board and the preview. */
export class PieceContent extends Component {
    static template = "sapphire_boards.PieceContent";

    props = useProps({
        type: t.string(),
        title: t.string(),
        data: t.object().optional(),
        colors: t.object(),
        options: t.object().optional(),
        // The data of a chart as a table
        isTable: t.boolean().optional(false),
        pieceId: t.number().optional(),
        selected: t.object().optional(),
        onSelect: t.function().optional(),
        reload: t.function().optional(),
    });

    // The same objects while nothing changes, not to draw the charts again
    options = computed(() => this.props.options || NO_OPTIONS);
    data = computed(() => {
        const { unit } = this.options();
        return unit ? { ...this.props.data, unit } : this.props.data;
    });

    definition() {
        return pieceTypes.get(this.props.type);
    }

    component() {
        return this.definition().component || (this.props.isTable ? Rows : Chart);
    }

    /** Each component declares those that it uses. */
    componentProps() {
        const { type, title, colors, pieceId, selected, onSelect, reload } = this.props;
        return { type, label: title, data: this.data(), colors, options: this.options(), pieceId, selected, onSelect, reload };
    }

    /** The type changes before its data arrive, and the data are only for the type that asked for them. */
    isWaiting() {
        const { data, type } = this.props;
        return !data || (data.status === "ok" && data.piece_type !== type);
    }

    isEmpty() {
        const { source, isEmpty } = this.definition();
        const { data } = this.props;
        return source === "rows" && (isEmpty ? isEmpty(data) : !data.rows.length);
    }

    problem() {
        return this.definition().getProblem?.(this.props.data);
    }

    usualNote() {
        const { rows, truncated } = this.props.data;
        return truncated === "last" ? _t("Only the last %s are shown.", rows.length) : _t("Only the first %s are shown.", rows.length);
    }

    hasUsualNote() {
        return this.props.data?.truncated && (this.props.isTable || !this.definition().getNote) && !this.isWaiting();
    }
}
