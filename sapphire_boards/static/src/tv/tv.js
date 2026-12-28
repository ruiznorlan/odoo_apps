// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { Board } from "../board/board";
import { readDarkMode } from "../core/theme";

// Of a single board that does not have its own
const REFRESH_MINUTES = 5;
const VISIBLE_CONTROLS = 3000;

/** Some boards that take turns, without anything else on the screen. */
export class BoardTv extends Component {
    static template = "sapphire_boards.Tv";
    static components = { Board };

    props = useProps(standardActionServiceProps);
    state = proxy({ index: 0, board: null, isPaused: false, hasControls: false });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const { boards, seconds } = this.props.action.context;
        this.boards = boards;
        this.seconds = seconds;
        this.isClosing = false;
        this.isDark = readDarkMode();

        onWillStart(async () => {
            this.state.board = await this.orm.call("sapphire.board", "get_board", [this.boards[0]]);
            if (this.boards.length === 1) {
                // It does not take turns: its figures are updated instead
                this.state.board.refresh_minutes ||= REFRESH_MINUTES;
            }
        });
        this.onFullscreenChange = () => !document.fullscreenElement && this.close();
        this.onKeydown = (ev) => this.pressKey(ev);
        this.onVisible = () => this.keepAwake();
        onMounted(() => {
            document.addEventListener("fullscreenchange", this.onFullscreenChange);
            document.addEventListener("visibilitychange", this.onVisible);
            window.addEventListener("keydown", this.onKeydown);
            this.keepAwake();
            this.schedule();
        });
        onWillUnmount(() => {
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

    /** Show another board. If it cannot be read, such as without network, the one on the screen stays. */
    async move(step) {
        clearTimeout(this.timer);
        const { length } = this.boards;
        for (let tries = 1; tries <= length && !this.isClosing; tries++) {
            const index = (((this.state.index + step * tries) % length) + length) % length;
            try {
                const board = await this.orm.silent.call("sapphire.board", "get_board", [this.boards[index]]);
                Object.assign(this.state, { index, board, turn: (this.state.turn || 0) + 1 });
                break;
            } catch {
                // It was removed, or it is no longer shared: the next one
            }
        }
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
        const action = await this.orm.call("sapphire.board", "action_open", [this.state.board.id]);
        await this.action.doAction(action, { clearBreadcrumbs: true });
    }
}

registry.category("actions").add("sapphire_boards.tv", BoardTv);
