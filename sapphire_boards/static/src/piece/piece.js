// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillUnmount, proxy, signal, t, useEffect, useOnChange, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { saveImage } from "../core/files";
import { PieceContent } from "./piece_content";
import { pieceTypes } from "./piece_types";

const ARROWS = {
    ArrowLeft: { x: -1, y: 0 },
    ArrowRight: { x: 1, y: 0 },
    ArrowUp: { x: 0, y: -1 },
    ArrowDown: { x: 0, y: 1 },
};

export class Piece extends Component {
    static template = "sapphire_boards.Piece";
    static components = { Dropdown, DropdownItem, PieceContent };

    props = useProps({
        piece: t.object(),
        colors: t.object(),
        icon: t.string().optional(),
        isEditing: t.boolean(),
        // Also if nobody has seen it yet, to print the whole board
        mustLoad: t.boolean().optional(false),
        canExport: t.boolean().optional(false),
        // The period and the filters of the board, as text to know when they change
        query: t.string(),
        filterLabels: t.array(),
        // It grows to ask for the data again
        version: t.number(),
        selected: t.object().optional(),
        loadData: t.function(),
        onSelect: t.function(),
        onOpenRecords: t.function(),
        onExportExcel: t.function(),
        onModify: t.function(),
        onRemove: t.function(),
        // Only if the pieces can be moved
        onArrange: t.function().optional(),
        // The piece says it by itself: this is for the details
        onError: t.function(),
    });
    rootRef = signal.ref();
    state = proxy({ data: undefined, isVisible: false, isLoading: false, isOutdated: false, isTable: false });

    setup() {
        this.keepLast = new KeepLast();
        this.notification = useService("notification");
        // The pieces that nobody sees yet do not ask for their data
        this.observer = new IntersectionObserver(
            (entries) => {
                if (entries.some((entry) => entry.isIntersecting)) {
                    this.observer.disconnect();
                    this.state.isVisible = true;
                }
            },
            { rootMargin: "200px" }
        );
        useEffect(() => {
            const el = this.rootRef();
            if (el) {
                this.observer.observe(el);
            }
        });
        useOnChange(
            () => [this.state.isVisible || this.props.mustLoad, this.props.piece, this.props.query, this.props.version],
            (isVisible) => isVisible && this.load()
        );
        onWillUnmount(() => this.observer.disconnect());
    }

    async load() {
        const { piece, query } = this.props;
        const isUpdate = piece === this.loadedPiece && query === this.loadedQuery;
        if (piece !== this.loadedPiece) {
            // What is shown answers to the previous choices
            this.state.data = undefined;
        }
        this.state.isLoading = !isUpdate;
        try {
            this.state.data = await this.keepLast.add(this.props.loadData(piece));
            this.loadedPiece = piece;
            this.loadedQuery = query;
            this.state.isOutdated = false;
        } catch (error) {
            this.loadedPiece = piece;
            this.loadedQuery = query;
            if (isUpdate) {
                // Without network, a screen on the wall keeps the last figures and says so
                this.state.isOutdated = this.state.data.status !== "error";
                return;
            }
            this.state.data = { status: "error" };
            this.props.onError(error);
        } finally {
            this.state.isLoading = false;
        }
    }

    hasRecords() {
        // Neither the tasks nor the sources have records behind
        return this.state.data?.status === "ok" && Boolean(this.state.data.domain);
    }

    /** Neither the tasks nor what could not be read. */
    canSave() {
        const { data } = this.state;
        return data?.status === "ok" && pieceTypes.get(this.props.piece.piece_type).source !== "own" && (!data.rows || data.rows.length > 0);
    }

    isChart() {
        return !pieceTypes.get(this.props.piece.piece_type).component;
    }

    arrange(ev) {
        const step = ARROWS[ev.key];
        if (step) {
            ev.preventDefault();
            this.props.onArrange(this.props.piece, step, ev.shiftKey);
        }
    }

    async saveImage() {
        const el = this.rootRef().querySelector(".o_sapphire_chart_canvas");
        if (!(await saveImage(el, this.props.piece.name, this.props.colors))) {
            this.notification.add(_t("There is no chart to save."), { type: "warning" });
        }
    }

    select(row) {
        this.props.onSelect(this.props.piece, this.state.data, row);
    }

    /** The filters of the board that mean nothing in these data. */
    ignoredLabels() {
        const { data } = this.state;
        const labels = (data?.ignored || []).map((index) => this.props.filterLabels[index]).filter(Boolean);
        return data?.ignores_period ? [_t("Period"), ...labels] : labels;
    }
}
