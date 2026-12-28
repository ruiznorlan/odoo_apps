# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': "Emerald Reports - Invoicing",
    'version': '1.2.0',
    'category': 'Productivity',
    'summary': "Use the reports of Emerald Reports as templates of the invoices",
    'description': """
Choose a report of Emerald Reports as the invoice template of a journal or a
customer. Odoo prints it, attaches it to the invoice and sends it by email.

Developed by Norlan Ruiz with the assistance of AI (Claude Code).
""",
    'author': "Norlan Ruiz",
    'website': "https://github.com/ruiznorlan/odoo_apps",
    'license': 'AGPL-3',
    'depends': ['emerald_reports', 'account'],
    'data': [
        'data/res_users_data.xml',
        'views/emerald_report_views.xml',
    ],
    'uninstall_hook': 'uninstall_hook',
    'auto_install': True,
}
