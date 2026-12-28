# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from . import controllers, models


def uninstall_hook(env):
    # The actions of the Print menu have no external id: they would stay, without their group
    env['emerald.report'].with_context(active_test=False).search([]).print_action_id.unlink()
