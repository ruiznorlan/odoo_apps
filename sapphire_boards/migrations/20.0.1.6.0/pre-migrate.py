# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def migrate(cr, version):
    """ The new boards have colors, icons and trends. Those that already exist keep how they look. """
    cr.execute("""
        ALTER TABLE sapphire_board
            ADD COLUMN IF NOT EXISTS style varchar,
            ADD COLUMN IF NOT EXISTS has_icons boolean,
            ADD COLUMN IF NOT EXISTS has_trends boolean
    """)
    cr.execute("UPDATE sapphire_board SET style = 'plain', has_icons = false, has_trends = false")
