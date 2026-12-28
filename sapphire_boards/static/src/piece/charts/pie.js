// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { _t } from "@web/core/l10n/translation";
import { pieceTypes } from "../piece_types";
import { getSliceOptions, SHARES } from "./donut";

pieceTypes.add(
    "pie",
    { ...SHARES, label: _t("Pie"), icon: "pie_chart", getOptions: (data, context) => getSliceOptions(data, context, 0) },
    { sequence: 70 }
);
