# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from psycopg2.extras import Json

from odoo.api import SUPERUSER_ID, Environment
from odoo.exceptions import ValidationError

from odoo.addons.emerald_reports.engine import normalize_definition

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """ Store the definitions in version 5, the one that the designer reads.

    Written with SQL to skip the check of the fields: the models of the modules
    loaded after this one are not available yet, and a report with a field that
    no longer exists must open in the designer to be fixed.
    """
    env = Environment(cr, SUPERUSER_ID, {})
    cr.execute("SELECT id, definition FROM emerald_report WHERE definition IS NOT NULL")
    for report_id, definition in cr.fetchall():
        try:
            definition = normalize_definition(env, definition)
        except ValidationError as error:
            _logger.warning("The report %s could not be upgraded: %s", report_id, error)
            continue
        cr.execute("UPDATE emerald_report SET definition = %s WHERE id = %s", [Json(definition), report_id])
