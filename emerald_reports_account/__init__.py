# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from . import models


def uninstall_hook(env):
    env['emerald.report'].with_context(active_test=False).search([]).invoice_action_id.unlink()
