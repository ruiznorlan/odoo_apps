# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from odoo.api import SUPERUSER_ID, Environment
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """ Store the definitions in version 2, the one that the designer reads. """
    env = Environment(cr, SUPERUSER_ID, {})
    for report in env['emerald.report'].with_context(active_test=False).search([]):
        try:
            with cr.savepoint():
                report.definition = report.definition
                report.flush_recordset()
        except ValidationError as error:
            _logger.warning("The report %s could not be upgraded: %s", report.id, error)
