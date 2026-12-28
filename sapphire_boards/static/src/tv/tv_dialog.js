// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { readDarkMode, saveDarkMode } from "../core/theme";

const SECONDS = [10, 15, 30, 60, 120, 300];
const DEFAULT_SECONDS = 30;

function getStorageKey() {
    return `sapphire_boards.tv.${session.db}.${user.userId}`;
}

/** The boards that were shown the last time in this browser. */
export function readTv() {
    try {
        return JSON.parse(localStorage.getItem(getStorageKey())) || {};
    } catch {
        return {};
    }
}

export function getSeconds({ seconds }) {
    return SECONDS.includes(seconds) ? seconds : DEFAULT_SECONDS;
}

/** Which boards take turns on a television, and how long each one stays. This browser remembers it. */
export class TvDialog extends Component {
    static template = "sapphire_boards.TvDialog";
    static components = { Dialog };

    props = useProps({ boardId: t.number(), close: t.function() });
    seconds = SECONDS;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const saved = readTv();
        this.state = proxy({
            boards: [],
            chosen: [this.props.boardId],
            seconds: getSeconds(saved),
            isDark: readDarkMode(),
        });
        onWillStart(async () => {
            this.state.boards = await this.orm.searchRead("sapphire.board", [], ["name"]);
            const ids = this.state.boards.map(({ id }) => id);
            const others = Array.isArray(saved.boards) ? saved.boards.filter((id) => ids.includes(id)) : [];
            if (others.includes(this.props.boardId)) {
                this.state.chosen = others;
            }
        });
    }

    toggle(boardId, isChosen) {
        // In the order of the list, that is the one on the screen
        this.state.chosen = this.state.boards
            .map(({ id }) => id)
            .filter((id) => (id === boardId ? isChosen : this.state.chosen.includes(id)));
    }

    async start() {
        const { chosen, seconds, isDark } = this.state;
        localStorage.setItem(getStorageKey(), JSON.stringify({ boards: chosen, seconds }));
        saveDarkMode(isDark);
        // Now, as the browser only allows it right after a click. Without it, the board still covers the window
        const request = document.documentElement.requestFullscreen?.();
        this.props.close();
        await Promise.allSettled([request]);
        await this.action.doAction({
            type: "ir.actions.client",
            tag: "sapphire_boards.tv",
            name: this.state.boards.find(({ id }) => id === chosen[0]).name,
            context: { boards: [...chosen], seconds },
        });
    }
}
