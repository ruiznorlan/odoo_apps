# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import io
from datetime import date
from unittest.mock import patch

from openpyxl import load_workbook

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import format_date


@tagged('post_install', '-at_install')
class TestPieceExport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups = 'base.group_user,base.group_allow_export'
        cls.user = new_test_user(cls.env, login='sapphire_user', groups=groups)
        cls.company = cls.env['res.company'].create({'name': 'Sapphire company B'})
        cls.wide_user = new_test_user(
            cls.env, login='sapphire_wide', groups=groups,
            company_ids=[Command.set((cls.env.company + cls.company).ids)],
        )
        cls.plain_user = new_test_user(cls.env, login='sapphire_plain', groups='base.group_user')
        countries = cls.env.ref('base.cr'), cls.env.ref('base.pa')
        cls.partners = cls.env['res.partner'].create([
            {'name': '=1+1', 'country_id': countries[0].id, 'color': 1},
            {'name': '=HYPERLINK("http://x")', 'country_id': countries[0].id, 'color': 2},
            {'name': 'Sapphire B', 'country_id': countries[1].id, 'color': 3, 'company_id': cls.company.id},
        ])
        cls.board = cls.env['sapphire.board'].with_user(cls.user).create({
            'name': 'Export board',
            'reader_ids': [Command.set((cls.wide_user + cls.plain_user).ids)],
        })

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.object(fields.Date, 'context_today', lambda record, timestamp=None: date(2026, 5, 20)))

    def piece(self, **values):
        return self.env['sapphire.piece'].with_user(self.user).create({
            'name': 'Exported', 'board_id': self.board.id, 'model': 'res.partner',
            'domain': str([('id', 'in', self.partners.ids)]), **values,
        })

    def export(self, piece, period=None, user=None):
        """ Return the cells of the data and the lines of the notes. """
        content = piece.with_user(user or self.user).get_excel({'period': {'id': period or 'all'}})
        data, about = load_workbook(io.BytesIO(base64.b64decode(content))).worksheets
        return list(data.iter_rows()), dict(about.iter_rows(values_only=True))

    def values(self, cells):
        return [[cell.value for cell in row] for row in cells]

    def test_right_to_export(self):
        with self.assertRaises(AccessError):
            self.piece().with_user(self.plain_user).get_excel()

    def test_table_by_country(self):
        piece = self.piece(piece_type='table', groupby='country_id')
        data = piece.get_data()
        cells, about = self.export(piece)
        self.assertEqual(self.values(cells), [
            [data['group_label'], 'Quantity'], *([row['label'], row['value']] for row in data['rows']),
        ])
        self.assertEqual((about['Board'], about['Piece']), ('Export board', 'Exported'))

    def test_texts_are_not_formulas(self):
        cells, _about = self.export(self.piece(piece_type='table', groupby='name', sort='group'))
        labels = {row[0].value: row[0].data_type for row in cells[1:]}
        self.assertEqual(labels, {'=1+1': 's', '=HYPERLINK("http://x")': 's'})

    def test_access_of_who_exports(self):
        piece = self.piece()
        for user, total in ((self.user, 2), (self.wide_user, 3)):
            with self.subTest(user.login):
                cells, _about = self.export(piece, user=user)
                self.assertEqual(self.values(cells), [['Quantity'], [total]])

    def test_pieces_without_data(self):
        with self.assertRaises(UserError):
            self.piece(piece_type='task', model=False).with_user(self.user).get_excel()
        with self.assertRaises(AccessError):
            self.piece(model='ir.config_parameter', domain='[]').with_user(self.user).get_excel()

    def test_period_in_the_notes(self):
        _cells, about = self.export(self.piece(), period='month')
        first, last = (format_date(self.env, day) for day in (date(2026, 5, 1), date(2026, 5, 31)))
        self.assertEqual(about['Period'], f'{first} – {last}')
        _cells, about = self.export(self.piece(date_field='none'), period='month')
        self.assertEqual(about['Period'], 'All dates')

    def test_goal_and_comparison(self):
        piece = self.piece(piece_type='goal', goal=10, compare='previous')
        data = piece.get_data({'period': {'id': 'month'}})
        cells, _about = self.export(piece, period='month')
        self.assertEqual(self.values(cells), [
            ['Quantity', 'Goal', f"Quantity: {data['previous_label']}"], [data['total'], 10, data['previous']],
        ])

    def set_dates(self, *dates):
        self.env.flush_all()
        for partner, day in zip(self.partners, dates, strict=True):
            self.env.cr.execute("UPDATE res_partner SET create_date = %s WHERE id = %s", [day, partner.id])
        self.env.invalidate_all()

    def test_comparison_until_today(self):
        # One of them is planned for after today
        self.set_dates('2026-05-10', '2026-05-28', '2026-04-10')
        cells, _about = self.export(self.piece(compare='previous'), period='month')
        titles, values = self.values(cells)
        self.assertEqual(titles[:2], ['Quantity', 'Quantity: until today'])
        self.assertEqual(values, [2, 1, 0])

    def test_previous_line(self):
        self.set_dates('2026-05-10', '2025-05-10', '2026-05-10')
        piece = self.piece(piece_type='line', groupby='create_date:month', sort='group', compare='year')
        data = piece.get_data({'period': {'id': 'year'}})
        self.assertEqual(sum(value or 0 for value in data['previous']), 1)
        cells, _about = self.export(piece, period='year')
        titles, *rows = self.values(cells)
        self.assertEqual(titles, [data['group_label'], 'Quantity', f"Quantity: {data['previous_label']}"])
        self.assertEqual(rows, [[row['label'], row['value'], value] for row, value in zip(data['rows'], data['previous'], strict=True)])

    def test_two_sides_and_two_measures(self):
        heatmap = self.piece(piece_type='heatmap', groupby='country_id', groupby2='is_company')
        data = heatmap.get_data()
        cells, _about = self.export(heatmap)
        self.assertEqual(self.values(cells), [
            [data['group_label'], data['group_label2'], 'Quantity'],
            *([row['label'], row['label2'], row['value']] for row in data['rows']),
        ])
        scatter = self.piece(piece_type='scatter', groupby='country_id', measure2='color:sum')
        data = scatter.get_data()
        cells, _about = self.export(scatter)
        self.assertEqual(self.values(cells), [
            [data['group_label'], 'Quantity', data['measure_label2']],
            *([row['label'], row['value'], row['value2']] for row in data['rows']),
        ])

    def test_limit_is_told(self):
        cells, about = self.export(self.piece(piece_type='bar', groupby='name', limit=1))
        self.assertEqual(len(cells), 2)
        self.assertIn('only 1', about['Careful'])
