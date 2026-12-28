// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { pieceTypes } from "../piece_types";

/** What a team has to do. Who can see the board marks the tasks, and who can change it adds and removes them. */
export class Tasks extends Component {
    static template = "sapphire_boards.Tasks";

    props = useProps({ data: t.object(), pieceId: t.number().optional(), reload: t.function().optional() });
    isBusy = signal(false);

    setup() {
        this.orm = useService("orm");
    }

    async run(change) {
        this.isBusy.set(true);
        try {
            await change();
        } finally {
            this.isBusy.set(false);
            // Also if it failed: what is shown is what is saved
            await this.props.reload();
        }
    }

    setDone(task, isDone) {
        return this.run(() => this.orm.call("sapphire.task", "set_done", [[task.id], isDone]));
    }

    async add(ev) {
        ev.preventDefault();
        const input = ev.target.elements.name;
        const name = input.value.trim();
        if (name && !this.isBusy()) {
            await this.run(async () => {
                await this.orm.create("sapphire.task", [{ piece_id: this.props.pieceId, name }]);
                input.value = "";
            });
        }
    }

    remove(task) {
        return this.run(() => this.orm.unlink("sapphire.task", [task.id]));
    }
}

pieceTypes.add("task", { label: _t("Task list"), icon: "checklist", component: Tasks, size: { w: 8, h: 15 }, source: "own", options: [], hasLimit: false }, { sequence: 130 });
