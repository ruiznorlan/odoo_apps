# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def migrate(cr, version):
    """ The pies were drawn as donuts. Now that there are both, the pieces keep how they look. """
    cr.execute("UPDATE sapphire_piece SET piece_type = 'donut' WHERE piece_type = 'pie'")
