# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from . import models


def uninstall_hook(env):
    # The PostgreSQL user belongs to the server, and stays without access to this database
    env['sapphire.sql.table'].search([]).unlink()
