# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': "Emerald Reports",
    'version': '20.0.1.10.0',
    'category': 'Productivity',
    'sequence': 180,
    'summary': "Design banded reports by dragging fields, preview them and get the PDF",
    'description': """
Visual designer of banded reports for Odoo Community: drag fields to the report
sections, preview the pages with real data and download the same pages as PDF.

Developed by Norlan Ruiz with the assistance of AI (Claude Code).
""",
    'author': "Norlan Ruiz",
    'website': "https://github.com/ruiznorlan/odoo_apps",
    'license': 'AGPL-3',
    'depends': ['web'],
    'data': [
        'security/emerald_reports_security.xml',
        'security/ir.access.csv',
        'views/emerald_report_views.xml',
        'views/emerald_report_sql_table_views.xml',
        'wizard/emerald_report_import_views.xml',
        'views/emerald_report_menus.xml',
    ],
    'demo': [
        'demo/emerald_report_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'emerald_reports/static/src/**/*',
        ],
        'web.assets_tests': [
            'emerald_reports/static/tests/tours/**/*',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'application': True,
}
