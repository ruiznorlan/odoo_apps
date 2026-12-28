# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from . import controllers, models, wizard


def uninstall_hook(env):
    # The actions of the reports have no external id: they would stay
    reports = env['emerald.report'].with_context(active_test=False).search([])
    reports.print_action_id.unlink()
    reports.document_action_id.unlink()
    # The PostgreSQL user belongs to the server, and stays without access to this database
    env['emerald.report.sql.table'].search([]).unlink()
