// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import {
    Component,
    computed,
    onMounted,
    onPatched,
    onWillStart,
    onWillUnmount,
    proxy,
    signal,
    t,
    useOnChange,
    useProps,
} from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { Domain } from "@web/core/domain";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { Mutex } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { saveBoard, saveExcel } from "../core/files";
import { getFilterKey, getQuery, PERIODS, readChoices, saveChoices } from "../core/query";
import { RequestQueue } from "../core/request_queue";
import { COLOR_COUNT, getLook, readDarkMode, saveDarkMode } from "../core/theme";
import { NotesDialog } from "../home/import_dialog";
import { PiecePanel } from "../panel/piece_panel";
import { Piece } from "../piece/piece";
import { DATA_FIELDS, isSameGroup, pick, pieceTypes } from "../piece/piece_types";
import { TvDialog } from "../tv/tv_dialog";
import { FilterBar } from "./filter_bar";

// Small cells, for the pieces to stay almost where they are dropped. The limit of the columns is also in sapphire.piece
const COLUMNS = 24;
const ROW_HEIGHT = 20;
// On a television, that is seen from far away, smaller rows would not be read: then the board is cut
const MIN_TV_ROW_HEIGHT = 10;
const PRINT_WIDTH = 1160;
const PRINT_TIMEOUT = 60000;
const MIN_WIDTH = 4;
const MIN_HEIGHT = 5;
// The pieces that fail together, such as without network, are told once
const ERROR_INTERVAL = 5000;
// With the keyboard a piece is moved cell by cell: it is saved at the end
const ARRANGE_DELAY = 600;
const SPEC_FIELDS = ["name", "options", "shares_total", ...DATA_FIELDS];

/** The first gap where a new piece fits, from top to bottom and from left to right. */
export function findPlace(pieces, { w, h }) {
    const isFree = (x, y) =>
        pieces.every((piece) => x >= piece.x + piece.w || piece.x >= x + w || y >= piece.y + piece.h || piece.y >= y + h);
    for (let y = 0; ; y++) {
        for (let x = 0; x + w <= COLUMNS; x++) {
            if (isFree(x, y)) {
                return { x, y, w, h };
            }
        }
    }
}

export class Board extends Component {
    static template = "sapphire_boards.Board";
    static components = { ControlPanel, Dropdown, DropdownItem, FilterBar, Piece, PiecePanel };

    props = useProps({
        ...standardActionServiceProps,
        // On a television, the board that was already read: only its pieces are shown
        tvBoard: t.object().optional(),
    });
    rootRef = signal.ref();
    minWidth = MIN_WIDTH;
    minHeight = MIN_HEIGHT;
    gridRef = signal.ref();
    state = proxy({ board: null, isEditing: false, isDark: readDarkMode(), draft: null, choices: null, candidates: [], version: 0, isPrinting: false, announcement: "" });
    // On paper, always on white
    isDark = computed(() => this.state.isDark && !this.state.isPrinting);

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.ui = useService("ui");
        this.action = useService("action");
        this.boardId = this.props.action.context.active_id;
        this.queue = new RequestQueue();
        this.saveMutex = new Mutex();
        this.grid = null;

        onWillStart(() => Promise.all([loadBundle("sapphire_boards.board_lib"), this.loadBoard()]));
        onMounted(() => this.updateGrid());
        onPatched(() => this.updateGrid());
        if (this.props.tvBoard) {
            const onResize = () => this.fitToScreen();
            onMounted(() => window.addEventListener("resize", onResize));
            onWillUnmount(() => window.removeEventListener("resize", onResize));
        }
        useOnChange(
            () => [this.canArrange()],
            (canArrange) => this.grid?.setStatic(!canArrange)
        );
        useOnChange(
            () => [this.state.board?.refresh_minutes],
            (minutes) => this.startRefreshing(minutes)
        );
        this.onVisibilityChange = () => this.refreshIfLate();
        onMounted(() => document.addEventListener("visibilitychange", this.onVisibilityChange));
        onWillUnmount(() => {
            document.removeEventListener("visibilitychange", this.onVisibilityChange);
            clearInterval(this.refreshTimer);
            if (this.arrangeTimer) {
                clearTimeout(this.arrangeTimer);
                this.saveLayout();
            }
            this.destroyGrid();
        });
        this.arrange = (...args) => this.arrangePiece(...args);
        this.reportError = (error) => this.reportPieceError(error);
        this.loadData = (piece) => this.loadPieceData(piece);
        this.select = (piece, data, row) => this.selectRow(piece, data, row);
        this.openRecords = (piece, data) => this.openPieceRecords(piece, data);
        this.exportExcel = (piece) => this.exportPiece(piece);
        this.modify = (piece) => this.openPanel(piece);
        this.remove = (piece) => this.removePiece(piece);
        this.savePiece = (values) => this.storePiece(values);
        this.closePanel = () => this.openPanel(null);
    }

    async loadBoard() {
        this.state.board = this.props.tvBoard || (await this.orm.call("sapphire.board", "get_board", [this.boardId]));
        this.state.choices = readChoices(this.boardId, this.state.board.period);
        this.env.config.setDisplayName(this.state.board.name);
    }

    loadPieceData(piece) {
        if (pieceTypes.get(piece.piece_type).source === "own") {
            return this.orm.silent.call("sapphire.piece", "get_data", [piece.id]);
        }
        if (piece.shares_total) {
            // As its author sees it, that only the saved piece can tell
            return this.orm.silent.call("sapphire.piece", "get_data", [piece.id, this.getPieceQuery(piece).query]);
        }
        // By what it shows and not by its id: the pieces that show the same share the answer
        const request = [pick(piece, DATA_FIELDS), this.getPieceQuery(piece).query];
        return this.queue.add(JSON.stringify(request), piece.id, () => this.orm.silent.call("sapphire.piece", "preview_data", request));
    }

    // -------------------------------------------------------------------------
    // Period and filters
    // -------------------------------------------------------------------------

    getPieceQuery(piece) {
        const request = getQuery(this.state.choices, this.state.board.filters, piece.id);
        if (piece.piece_type === "kpi" && this.state.board.has_trends) {
            request.query.trend = true;
            request.key += "trend";
        }
        return request;
    }

    getSelected(piece) {
        return this.state.choices.clicks.find(({ pieceId }) => pieceId === piece.id);
    }

    changeChoices(choices) {
        Object.assign(this.state.choices, choices);
        saveChoices(this.boardId, this.state.choices, this.state.board.period);
    }

    changeValues(filter, values) {
        this.changeChoices({ values: { ...this.state.choices.values, [getFilterKey(filter)]: values } });
    }

    /** A click on a group filters the other pieces. Another click on the same group removes the filter. */
    selectRow(piece, data, row) {
        const isSame = isSameGroup(this.getSelected(piece), row);
        const clicks = this.state.choices.clicks.filter(({ pieceId }) => pieceId !== piece.id);
        if (!isSame) {
            const { model, groupby } = piece;
            const click = { pieceId: piece.id, model, groupby, key: row.key, label: row.label, groupLabel: data.group_label };
            if ("key2" in row) {
                // A cell of a heat map, that is two groups
                Object.assign(click, { groupby2: piece.groupby2, key2: row.key2, label2: row.label2, groupLabel2: data.group_label2 });
            }
            clicks.push(click);
        }
        this.changeChoices({ clicks });
    }

    removeClick(pieceId) {
        this.changeChoices({ clicks: pieceId ? this.state.choices.clicks.filter((click) => click.pieceId !== pieceId) : [] });
    }

    async loadCandidates() {
        this.state.candidates = await this.orm.call("sapphire.board", "get_filter_candidates", [this.boardId]);
    }

    /** @param {"add_filter" | "remove_filter"} method */
    async changeFilters(method, model, field) {
        this.state.board.filters = await this.orm.call("sapphire.board", method, [this.boardId, model, field]);
        await this.loadCandidates();
    }

    openPieceRecords(piece, data) {
        const selected = this.getSelected(piece);
        const row = selected && data.rows?.find((other) => isSameGroup(selected, other));
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: piece.name,
            res_model: piece.model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: Domain.and([data.domain, row ? row.domain : []]).toList({}),
        });
    }

    /** What the figures are of, where the filters cannot be seen: on paper and on a television. */
    summary() {
        const { period, clicks } = this.state.choices;
        const dates = period.id === "custom" ? [period.start || "...", period.stop || "..."].join(" – ") : PERIODS[period.id].toString();
        const { labels } = getQuery({ period, values: this.state.choices.values, clicks: [] }, this.state.board.filters);
        const parts = [dates, ...clicks.map(({ groupLabel, label }) => `${groupLabel}: ${label}`)];
        if (labels.length) {
            parts.push(_t("Filtered by %s", labels.join(", ")));
        }
        return parts.join(" · ");
    }

    async changeBoardPeriod(period) {
        await this.orm.write("sapphire.board", [this.boardId], { period });
        this.state.board.period = period;
        this.changeChoices({ period: { id: period } });
    }

    // -------------------------------------------------------------------------
    // Automatic update
    // -------------------------------------------------------------------------

    startRefreshing(minutes) {
        clearInterval(this.refreshTimer);
        this.lastRefresh = Date.now();
        if (minutes) {
            this.refreshTimer = setInterval(() => this.refreshIfLate(), 5000);
        }
    }

    /** Nobody looks at a hidden tab: it is updated when it is shown again. */
    refreshIfLate() {
        const minutes = this.state.board?.refresh_minutes;
        if (!minutes || document.visibilityState !== "visible" || Date.now() - this.lastRefresh < minutes * 60000) {
            return;
        }
        this.lastRefresh = Date.now();
        this.state.version++;
    }

    async changeRefresh(minutes) {
        await this.orm.write("sapphire.board", [this.boardId], { refresh_minutes: minutes });
        this.state.board.refresh_minutes = minutes;
    }

    // -------------------------------------------------------------------------
    // Grid: Owl owns the elements and GridStack only places them
    // -------------------------------------------------------------------------

    /** Not on a phone: the pieces are in one column and dragging them would prevent scrolling */
    canArrange() {
        return this.state.isEditing && !this.ui.isSmall;
    }

    updateGrid() {
        const el = this.gridRef();
        if (!el) {
            this.destroyGrid();
            return;
        }
        if (this.grid && this.grid.el !== el) {
            this.destroyGrid();
        }
        if (!this.grid) {
            this.grid = window.GridStack.init(
                {
                    column: COLUMNS,
                    cellHeight: ROW_HEIGHT,
                    margin: 7,
                    mode: "float",
                    staticGrid: !this.canArrange(),
                    resizable: { handles: "all" },
                    columnOpts: { columnMax: COLUMNS, breakpoints: [{ w: 700, c: 1 }] },
                },
                el
            );
            this.grid.on("dragstop resizestop", () => this.saveLayout());
            this.fitToScreen();
            return;
        }
        for (const item of el.querySelectorAll(":scope > .grid-stack-item")) {
            if (!item.gridstackNode) {
                this.grid.makeWidget(item);
            }
        }
    }

    /** On a television nobody scrolls: the rows grow or shrink to fill the screen. */
    fitToScreen() {
        const scroll = this.gridRef()?.parentElement;
        if (!this.props.tvBoard || !this.grid || !scroll || this.grid.getColumn() !== COLUMNS) {
            return;
        }
        const { paddingTop, paddingBottom } = getComputedStyle(scroll);
        const height = scroll.clientHeight - parseFloat(paddingTop) - parseFloat(paddingBottom);
        const rows = Math.max(...this.state.board.pieces.map(({ y, h }) => y + h));
        this.grid.cellHeight(Math.max(MIN_TV_ROW_HEIGHT, Math.floor((height / rows) * 100) / 100));
    }

    /** With the arrow keys, what the mouse does by dragging. */
    arrangePiece(piece, step, isSize) {
        const item = this.gridRef().querySelector(`:scope > [data-id="${piece.id}"]`);
        const { x, y, w, h } = item.gridstackNode;
        const limit = (value, min, max) => Math.min(Math.max(value, min), max);
        this.grid.update(
            item,
            isSize
                ? { w: limit(w + step.x, MIN_WIDTH, COLUMNS - x), h: Math.max(h + step.y, MIN_HEIGHT) }
                : { x: limit(x + step.x, 0, COLUMNS - w), y: Math.max(y + step.y, 0) }
        );
        const place = item.gridstackNode;
        this.state.announcement = _t("Column %(x)s, row %(y)s, width %(w)s, height %(h)s", {
            x: place.x + 1,
            y: place.y + 1,
            w: place.w,
            h: place.h,
        });
        clearTimeout(this.arrangeTimer);
        this.arrangeTimer = setTimeout(() => {
            this.arrangeTimer = null;
            this.saveLayout();
        }, ARRANGE_DELAY);
    }

    destroyGrid() {
        this.grid?.destroy(false);
        this.grid = null;
    }

    /** Move the pieces up to fill the gaps, each one in its columns */
    tidyUp() {
        this.grid.mode("top");
        this.grid.mode("float");
        return this.saveLayout();
    }

    saveLayout() {
        // On a narrow screen everything is in one column, that is not the layout of the board
        if (this.grid.getColumn() !== COLUMNS) {
            return;
        }
        const layout = {};
        for (const { el, x, y, w, h } of this.grid.engine.nodes) {
            const place = { x, y, w, h };
            layout[el.dataset.id] = place;
            const piece = this.state.board.pieces.find(({ id }) => id === Number(el.dataset.id));
            Object.assign(piece, place);
        }
        return this.saveMutex.exec(() => this.orm.call("sapphire.board", "save_layout", [this.boardId, layout]));
    }

    // -------------------------------------------------------------------------
    // Pieces
    // -------------------------------------------------------------------------

    getPieceLook({ piece_type, options }) {
        return getLook(this.isDark(), this.state.board.style, options?.color, pieceTypes.get(piece_type).source === "total");
    }

    /** That of its data in a total, and that of the kind of chart in the other pieces. */
    getPieceIcon({ piece_type, model, domain }) {
        const { has_icons, sources } = this.state.board;
        if (!has_icons) {
            return undefined;
        }
        const ofModel = sources.filter((source) => source.model === model);
        const source = piece_type === "kpi" && (ofModel.find((other) => other.domain === domain) || ofModel[0]);
        return (source && source.icon) || pieceTypes.get(piece_type).icon;
    }

    /** In a board with colors, a new piece has the one that is used the least. */
    addPiece() {
        const { pieces, style } = this.state.board;
        const counts = Array(COLOR_COUNT).fill(0);
        for (const { options } of pieces) {
            counts[options?.color || 0]++;
        }
        const color = style === "plain" ? 0 : counts.indexOf(Math.min(...counts));
        this.openPanel(color ? { options: { color } } : {});
    }

    openPanel(piece) {
        const wasOpen = Boolean(this.state.draft);
        this.state.draft = piece && { ...piece };
        if (wasOpen && !piece) {
            // The button that had the focus is gone
            this.rootRef().querySelector(".o_sapphire_add")?.focus();
        }
    }

    reportPieceError(error) {
        if (Date.now() - (this.lastError || 0) > ERROR_INTERVAL) {
            Promise.reject(error);
        }
        this.lastError = Date.now();
    }

    async storePiece(values) {
        const spec = pick(values, SPEC_FIELDS);
        if (values.id) {
            await this.orm.write("sapphire.piece", [values.id], spec);
            const { pieces } = this.state.board;
            const index = pieces.findIndex(({ id }) => id === values.id);
            if (["model", "piece_type", "groupby", "groupby2"].some((name) => pieces[index][name] !== spec[name])) {
                this.removeClick(values.id);
            }
            pieces[index] = { ...pieces[index], ...spec };
        } else {
            const place = findPlace(this.state.board.pieces, pieceTypes.get(spec.piece_type).size);
            const [id] = await this.orm.create("sapphire.piece", [{ ...spec, ...place, board_id: this.boardId }]);
            this.state.board.pieces.push({ id, ...spec, ...place });
        }
        this.openPanel(null);
        if (this.state.isEditing) {
            this.loadCandidates();
        }
    }

    removePiece(piece) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove the piece?"),
            body: _t("“%s” will be removed from the board for everyone. Its records are not touched.", piece.name),
            confirmLabel: _t("Remove"),
            confirm: async () => {
                await this.orm.unlink("sapphire.piece", [piece.id]);
                const item = this.gridRef().querySelector(`:scope > [data-id="${piece.id}"]`);
                // Owl removes the element
                this.grid.removeWidget(item, false);
                this.state.board.pieces = this.state.board.pieces.filter(({ id }) => id !== piece.id);
                this.removeClick(piece.id);
                if (this.state.draft?.id === piece.id) {
                    this.openPanel(null);
                }
            },
            cancel: () => {},
        });
    }

    // -------------------------------------------------------------------------
    // Board
    // -------------------------------------------------------------------------

    toggleEditing() {
        this.state.isEditing = !this.state.isEditing;
        if (this.state.isEditing) {
            this.loadCandidates();
        }
    }

    async exportPiece(piece) {
        saveExcel(await this.orm.call("sapphire.piece", "get_excel", [piece.id, this.getPieceQuery(piece).query]), piece.name);
    }

    async exportBoard() {
        const { data, left_out } = await this.orm.call("sapphire.board", "export_board", [this.boardId]);
        saveBoard(data, data.name);
        if (left_out.length) {
            this.dialog.add(NotesDialog, {
                title: _t("These pieces are not in the file"),
                notes: left_out.map((name) => _t("“%s”: only an advanced author can export its SQL or its Python.", name)),
            });
        }
    }

    deleteBoard() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete the board?"),
            body: _t("“%s” and its pieces will be deleted for everyone. The records of Odoo are not touched.", this.state.board.name),
            confirmLabel: _t("Delete"),
            confirm: async () => {
                // There is no place to save any more
                clearTimeout(this.arrangeTimer);
                this.arrangeTimer = null;
                await this.saveMutex.exec(() => this.orm.unlink("sapphire.board", [this.boardId]));
                await this.action.doAction("sapphire_boards.sapphire_board_action_home", { clearBreadcrumbs: true });
            },
            cancel: () => {},
        });
    }

    showOnTv() {
        this.dialog.add(TvDialog, { boardId: this.boardId });
    }

    /** The browser makes the PDF, with real text, on one page of the size of the board: no piece is cut in two. */
    async print() {
        const style = document.createElement("style");
        this.state.isEditing = false;
        this.state.draft = null;
        this.state.isPrinting = true;
        document.documentElement.classList.add("o_sapphire_print_page");
        document.head.append(style);
        try {
            await this.waitForPieces();
            if (!this.rootRef()) {
                // Someone left the board in the meantime
                return;
            }
            const { height } = this.rootRef().getBoundingClientRect();
            style.textContent = `
                @page { size: ${PRINT_WIDTH}px ${Math.ceil(height) + 1}px; margin: 0; }
                .o_sapphire_print_page { --Sapphire-grid-height: ${this.gridRef()?.offsetHeight || 0}px; }
            `;
            // It waits until the dialog is closed
            window.print();
        } finally {
            style.remove();
            document.documentElement.classList.remove("o_sapphire_print_page");
            this.state.isPrinting = false;
        }
    }

    /** Also those that nobody has seen yet, and once their charts have the size of the page. */
    async waitForPieces() {
        const start = Date.now();
        const wait = (time) => new Promise((resolve) => setTimeout(resolve, time));
        do {
            await wait(400);
        } while (this.rootRef()?.querySelector("[aria-busy=true]") && Date.now() - start < PRINT_TIMEOUT);
        // The animation of the charts
        await wait(1200);
    }

    /** The style, the icons and the trends. */
    async changeLook(values) {
        await this.orm.write("sapphire.board", [this.boardId], values);
        Object.assign(this.state.board, values);
    }

    toggleDark() {
        this.state.isDark = !this.state.isDark;
        saveDarkMode(this.state.isDark);
    }

    async rename(ev) {
        const name = ev.target.value.trim();
        if (!name) {
            ev.target.value = this.state.board.name;
            return;
        }
        await this.orm.write("sapphire.board", [this.boardId], { name });
        this.state.board.name = name;
        this.env.config.setDisplayName(name);
    }

    share() {
        this.dialog.add(FormViewDialog, {
            resModel: "sapphire.board",
            resId: this.boardId,
            title: _t("Share the board"),
            context: { form_view_ref: "sapphire_boards.sapphire_board_view_form_share" },
        });
    }
}

registry.category("actions").add("sapphire_boards.board", Board);
