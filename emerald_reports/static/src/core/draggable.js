// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { makeDraggableHook } from "@web/core/utils/draggable_hook_builder_owl";
import { pick } from "@web/core/utils/objects";

/** Like `useDraggable`, for handles that stay in place while something else is resized. */
export const useResizeHandle = makeDraggableHook({
    name: "useResizeHandle",
    onComputeParams: ({ ctx }) => {
        ctx.followCursor = false;
    },
    onDragStart: ({ ctx }) => pick(ctx.current, "element"),
    onDrag: ({ ctx }) => pick(ctx.current, "element"),
});
