# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': "Emerald Reports - Email",
    'version': '20.0.1.1.0',
    'category': 'Productivity',
    'summary': "Send the reports of Emerald Reports on a schedule, or generate them in the background",
    'description': """
Send reports by email every day, week or month, with the data that a user can
read, and generate the large ones in the background.

Developed by Norlan Ruiz with the assistance of AI (Claude Code).
""",
    'author': "Norlan Ruiz",
    'website': "https://github.com/ruiznorlan/odoo_apps",
    'license': 'AGPL-3',
    'depends': ['emerald_reports', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'views/emerald_report_schedule_views.xml',
        'views/emerald_report_job_views.xml',
        'views/emerald_report_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'emerald_reports_mail/static/src/**/*',
        ],
        'web.assets_tests': [
            'emerald_reports_mail/static/tests/tours/**/*',
        ],
    },
    'auto_install': True,
}
