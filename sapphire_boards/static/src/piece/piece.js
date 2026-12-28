// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillUnmount, proxy, signal, t, useEffect, useOnChange, useProps } from "@odoo/owl";
import { KeepLast } from "@web/core/utils/concurrency";
import { PieceContent } from "./piece_content";

export class Piece extends Component {
    static template = "sapphire_boards.Piece";
    static components = { PieceContent };

    props = useProps({
        piece: t.object(),
        colors: t.object(),
        isEditing: t.boolean(),
        loadData: t.function(),
        onModify: t.function(),
        onRemove: t.function(),
    });
    rootRef = signal.ref();
    state = proxy({ data: undefined, isVisible: false });

    setup() {
        this.keepLast = new KeepLast();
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
            () => [this.state.isVisible, this.props.piece],
            (isVisible) => isVisible && this.load()
        );
        onWillUnmount(() => this.observer.disconnect());
    }

    async load() {
        // What is shown answers to the previous choices
        this.state.data = undefined;
        try {
            this.state.data = await this.keepLast.add(this.props.loadData(this.props.piece));
        } catch (error) {
            this.state.data = { status: "error" };
            throw error;
        }
    }
}
