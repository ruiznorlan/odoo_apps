# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': "Sapphire Boards",
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'sequence': 181,
    'summary': "Answer business questions with boards that anyone can build",
    'description': """
Interactive boards for Odoo Community: choose the data, what to measure and how
to split it, and get the chart. Everyone sees only the data they can read.

Developed by Norlan Ruiz with the assistance of AI (Claude Code).
""",
    'author': "Norlan Ruiz",
    'website': "https://github.com/ruiznorlan/odoo_apps",
    'license': 'AGPL-3',
    'depends': ['web'],
    'data': [
        'security/sapphire_boards_security.xml',
        'security/ir.access.csv',
        'views/sapphire_board_views.xml',
        'views/sapphire_board_menus.xml',
    ],
    'application': True,
}
