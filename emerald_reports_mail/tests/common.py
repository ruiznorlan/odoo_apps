# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.addons.emerald_reports.tests.common import EmeraldReportsCommon
from odoo.addons.mail.tests.common import MailCommon


class EmeraldReportsMailCommon(MailCommon, EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report_user.email = 'user@example.com'
        cls.partners = cls.env['res.partner'].create([
            {'name': name, 'ref': "mail", 'email': f'{name.lower()}@example.com'} for name in ("Ana", "Bea")
        ])
        cls.report = cls.create_report(detail=(12, [cls.element('n', 'field', field='name')]))
        cls.report.definition = cls.report.definition | {
            'data': {
                'domain': "[('ref', '=', 'mail')]", 'order': [{'field': 'name', 'direction': 'asc'}],
                'rules': [{'field': 'name', 'operator': 'ilike', 'parameter': 'person'}],
            },
            'parameters': [
                {'name': 'person', 'type': 'text'},
                {'name': 'since', 'type': 'date', 'default': 'month_start'},
            ],
        }
