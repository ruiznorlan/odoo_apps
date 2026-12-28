// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

/** The SQL and the Python that an imported board brings, for an advanced author to read them before they run. */
export class ReviewSourcesDialog extends Component {
    static template = "sapphire_boards.ReviewSourcesDialog";
    static components = { Dialog };

    props = useProps({ sources: t.array(), onAccept: t.function(), close: t.function() });

    async accept() {
        this.props.close();
        await this.props.onAccept();
    }
}

/** What was left out of a board, and why. */
export class NotesDialog extends Component {
    static template = "sapphire_boards.NotesDialog";
    static components = { Dialog };

    props = useProps({ title: t.string(), notes: t.array(), close: t.function() });
}
