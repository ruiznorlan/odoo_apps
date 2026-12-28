// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { pieceTypes } from "../piece_types";
import { getLineOptions } from "./line";

pieceTypes.add(
    "area",
    {
        label: _t("Area"),
        icon: "area_chart",
        size: { w: 12, h: 15 },
        source: "rows",
        options: ["color", "labels", "unit"],
        isOffered: (group) => group.type === "date",
        canCompare: (group) => group?.type === "date",
        clickAxis: "x",
        getOptions: (data, context) => getLineOptions(data, context, 0.35),
    },
    { sequence: 50 }
);
