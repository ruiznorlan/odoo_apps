// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { formatDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { Board } from "../board/board";
import { readDarkMode } from "../core/theme";
import { getSeconds, readTv } from "./tv_dialog";

// Of a single board that does not have its own
const REFRESH_MINUTES = 5;
const VISIBLE_CONTROLS = 3000;
// The board was removed, or it is no longer shared
const GONE = ["odoo.exceptions.AccessError", "odoo.exceptions.MissingError"];

/** Some boards that take turns, without anything else on the screen. */
export class BoardTv extends Component {
    static template = "sapphire_boards.Tv";
    static components = { Board };

    props = useProps(standardActionServiceProps);
    state = proxy({ index: 0, board: null, isPaused: false, hasControls: false, outdatedSince: false });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        // After loading the page again, such as when the television restarts, only this browser knows them
        const { boards } = this.props.action.context;
        const saved = boards ? this.props.action.context : readTv();
        this.boards = Array.isArray(saved.boards) ? [...saved.boards] : [];
        this.seconds = getSeconds(saved);
        this.isClosing = false;
        this.isMounted = false;
        this.isDark = readDarkMode();

        onWillStart(async () => {
            await this.show(0, 1);
        });
        this.onFullscreenChange = () => !document.fullscreenElement && this.close();
        this.onKeydown = (ev) => this.pressKey(ev);
        this.onVisible = () => this.keepAwake();
        onMounted(() => {
            this.isMounted = true;
            if (!this.state.board) {
                this.close();
                return;
            }
            document.addEventListener("fullscreenchange", this.onFullscreenChange);
            document.addEventListener("visibilitychange", this.onVisible);
            window.addEventListener("keydown", this.onKeydown);
            this.keepAwake();
            this.schedule();
        });
        onWillUnmount(() => {
            this.isMounted = false;
            this.isClosing = true;
            clearTimeout(this.timer);
            clearTimeout(this.controlsTimer);
            document.removeEventListener("fullscreenchange", this.onFullscreenChange);
            document.removeEventListener("visibilitychange", this.onVisible);
            window.removeEventListener("keydown", this.onKeydown);
            this.lock?.release().catch(() => {});
            if (document.fullscreenElement) {
                document.exitFullscreen();
            }
        });
    }

    boardProps() {
        // The usual one of a board, with the one that is on the screen
        const action = { ...this.props.action, context: { active_id: this.state.board.id } };
        return { ...this.props, action, tvBoard: this.state.board };
    }

    /** Without this, the television would turn itself off. Not every browser can. */
    async keepAwake() {
        if (document.visibilityState !== "visible") {
            return;
        }
        try {
            this.lock = await navigator.wakeLock?.request("screen");
        } catch {
            // The computer decides, such as with a low battery
        }
    }

    schedule() {
        clearTimeout(this.timer);
        if (!this.state.isPaused && this.boards.length > 1) {
            this.timer = setTimeout(() => this.move(1), this.seconds * 1000);
        }
    }

    /** Show a board, or the next one that can be read. If there is none, the one on the screen stays and says since when. */
    async show(first, step) {
        const { length } = this.boards;
        for (let tries = 0; tries < length && !this.isClosing; tries++) {
            const index = (((first + step * tries) % length) + length) % length;
            try {
                const board = await this.orm.silent.call("sapphire.board", "get_board", [this.boards[index]]);
                if (length === 1) {
                    // It does not take turns: its figures are updated instead
                    board.refresh_minutes ||= REFRESH_MINUTES;
                }
                this.readAt = luxon.DateTime.now();
                Object.assign(this.state, { index, board, turn: (this.state.turn || 0) + 1, outdatedSince: false });
                return;
            } catch {
                // It was removed, or it is no longer shared: the next one
            }
        }
        if (this.readAt) {
            this.state.outdatedSince = formatDateTime(this.readAt);
        }
    }

    async move(step) {
        if (this.boards.length === 1) {
            return;
        }
        clearTimeout(this.timer);
        await this.show(this.state.index + step, step);
        if (!this.isClosing) {
            this.schedule();
        }
    }

    togglePause() {
        this.state.isPaused = !this.state.isPaused;
        this.schedule();
    }

    pressKey(ev) {
        const action = {
            ArrowRight: () => this.move(1),
            ArrowLeft: () => this.move(-1),
            " ": () => this.togglePause(),
            Escape: () => this.close(),
        }[ev.key];
        // The space also presses the button that has the focus
        if (action && !(ev.key === " " && ev.target.closest?.("button"))) {
            ev.preventDefault();
            action();
        }
    }

    showControls() {
        this.state.hasControls = true;
        clearTimeout(this.controlsTimer);
        this.controlsTimer = setTimeout(() => {
            this.state.hasControls = false;
        }, VISIBLE_CONTROLS);
    }

    async close() {
        if (this.isClosing) {
            return;
        }
        this.isClosing = true;
        clearTimeout(this.timer);
        try {
            await this.action.doAction(await this.getNextAction(), { clearBreadcrumbs: true });
        } catch (error) {
            // Without network there is nowhere to go: the board stays, and it can be tried again
            if (this.isMounted) {
                this.isClosing = false;
                this.schedule();
            }
            throw error;
        }
    }

    async getNextAction() {
        const home = { type: "ir.actions.client", tag: "sapphire_boards.home" };
        if (!this.state.board) {
            return home;
        }
        try {
            return await this.orm.silent.call("sapphire.board", "action_open", [this.state.board.id]);
        } catch (error) {
            if (GONE.includes(error.exceptionName)) {
                return home;
            }
            throw error;
        }
    }
}

registry.category("actions").add("sapphire_boards.tv", BoardTv);
