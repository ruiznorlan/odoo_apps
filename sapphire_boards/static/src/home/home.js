// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, signal, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { NotesDialog, ReviewSourcesDialog } from "./import_dialog";

export class BoardsHome extends Component {
    static template = "sapphire_boards.Home";
    static components = { ControlPanel };

    props = useProps(standardActionServiceProps);
    fileRef = signal.ref();
    state = proxy({ boards: [], templates: [], isCreating: false });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.userId = user.userId;
        onWillStart(async () => {
            [this.state.boards, this.state.templates] = await Promise.all([
                this.orm.searchRead("sapphire.board", [], ["name", "owner_id"]),
                this.orm.call("sapphire.board", "get_templates", []),
            ]);
        });
    }

    async open(boardId) {
        this.action.doAction(await this.orm.call("sapphire.board", "action_open", [boardId]));
    }

    /** Only one at a time: a double click would create two boards. */
    async createWith(getBoardId) {
        this.state.isCreating = true;
        try {
            const boardId = await getBoardId();
            if (boardId) {
                await this.open(boardId);
            }
        } finally {
            this.state.isCreating = false;
        }
    }

    create() {
        return this.createWith(async () => {
            const [boardId] = await this.orm.create("sapphire.board", [{ name: _t("New board") }]);
            return boardId;
        });
    }

    createFromTemplate(template) {
        return this.createWith(() => this.orm.call("sapphire.board", "create_from_template", [template.id]));
    }

    async readFile(ev) {
        const [file] = ev.target.files;
        // To be able to choose the same file again
        const content = await file?.text();
        ev.target.value = "";
        if (content !== undefined) {
            await this.import(content);
        }
    }

    import(content, acceptsSources = false) {
        return this.createWith(async () => {
            const { id, notes, sources } = await this.orm.call("sapphire.board", "import_board", [content, acceptsSources]);
            if (sources) {
                this.dialog.add(ReviewSourcesDialog, { sources, onAccept: () => this.import(content, true) });
                return false;
            }
            if (notes.length) {
                this.dialog.add(NotesDialog, { title: _t("Something was left out"), notes });
            }
            return id;
        });
    }
}

registry.category("actions").add("sapphire_boards.home", BoardsHome);
