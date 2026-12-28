// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class BoardsHome extends Component {
    static template = "sapphire_boards.Home";
    static components = { ControlPanel };

    props = useProps(standardActionServiceProps);
    state = proxy({ boards: [], isCreating: false });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.userId = user.userId;
        onWillStart(async () => {
            this.state.boards = await this.orm.searchRead("sapphire.board", [], ["name", "owner_id"]);
        });
    }

    async open(boardId) {
        this.action.doAction(await this.orm.call("sapphire.board", "action_open", [boardId]));
    }

    async create() {
        this.state.isCreating = true;
        try {
            const [boardId] = await this.orm.create("sapphire.board", [{ name: _t("New board") }]);
            await this.open(boardId);
        } finally {
            this.state.isCreating = false;
        }
    }
}

registry.category("actions").add("sapphire_boards.home", BoardsHome);
