# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestPieceData(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='sapphire_user', groups='base.group_user')
        cls.partners = cls.env['res.partner'].create([
            {'name': 'Sapphire A', 'function': 'Miner', 'color': 1},
            {'name': 'Sapphire B', 'function': 'Miner', 'color': 2},
            {'name': 'Sapphire C', 'function': 'Jeweler', 'color': 5},
        ])
        cls.domain = str([('id', 'in', cls.partners.ids)])
        cls.Piece = cls.env['sapphire.piece'].with_user(cls.user)

    def preview(self, **spec):
        return self.Piece.preview_data({'model': 'res.partner', 'domain': self.domain, **spec})

    def test_total(self):
        self.assertEqual(self.preview()['total'], 3)
        self.assertEqual(self.preview(measure='color:sum')['total'], 8)

    def test_groups_sorted_and_limited(self):
        data = self.preview(groupby='function', measure='color:sum')
        self.assertEqual([(row['label'], row['value']) for row in data['rows']], [('Jeweler', 5), ('Miner', 3)])
        self.assertFalse(data['truncated'])
        data = self.preview(groupby='function', measure='color:sum', limit=1, sort='value_asc')
        self.assertEqual([row['label'] for row in data['rows']], ['Miner'])
        self.assertTrue(data['truncated'])

    def test_group_domain_opens_its_records(self):
        rows = self.preview(groupby='create_date:month')['rows']
        self.assertTrue(rows)
        for row in rows:
            records = self.env['res.partner'].search([('id', 'in', self.partners.ids), *row['domain']])
            self.assertEqual(len(records), row['value'])

    def test_empty_months_are_shown(self):
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET create_date = '2026-01-15' WHERE id IN %s", [tuple(self.partners[:2].ids)])
        self.env.cr.execute("UPDATE res_partner SET create_date = '2026-04-05' WHERE id = %s", [self.partners[2].id])
        data = self.preview(groupby='create_date:month', sort='group')
        self.assertEqual([row['value'] for row in data['rows']], [2, 0, 0, 1])
        # The last periods are the ones that matter
        data = self.preview(groupby='create_date:month', sort='group', limit=2)
        self.assertEqual([row['value'] for row in data['rows']], [0, 1])
        self.assertTrue(data['truncated'])

    def set_dates(self, *dates):
        self.env.flush_all()
        for partner, date in zip(self.partners, dates, strict=True):
            self.env.cr.execute("UPDATE res_partner SET create_date = %s WHERE id = %s", [date, partner.id])
        self.env.invalidate_all()

    def test_a_wrong_date_does_not_hide_the_others(self):
        for wrong in ('0202-01-15', '2206-01-15'):
            with self.subTest(wrong):
                self.set_dates('2026-01-15', '2026-03-15', wrong)
                data = self.preview(groupby='create_date:month', sort='group')
                self.assertEqual([row['value'] for row in data['rows']], [1, 1, 1])

    def test_a_wrong_date_that_is_not_shown_does_not_matter(self):
        self.set_dates('0202-01-15', '2026-01-15', '2026-03-15')
        data = self.preview(groupby='create_date:month', sort='group', limit=2)
        self.assertEqual([row['value'] for row in data['rows']], [0, 1])
        self.assertEqual(data['truncated'], 'last')

    def test_the_year_9999_means_never(self):
        self.set_dates('2026-01-15', '2026-02-15', '9999-12-31')
        for period in ('day', 'month', 'quarter', 'year'):
            for sort in ('group', 'value'):
                with self.subTest(period=period, sort=sort):
                    data = self.preview(groupby=f'create_date:{period}', sort=sort)
                    self.assertEqual(sum(row['value'] for row in data['rows']), 2)

    def test_empty_periods_in_any_time_zone(self):
        self.set_dates('2026-01-15', '2026-03-15', '2026-04-15')
        for tz in ('Europe/London', 'Asia/Tokyo', 'America/Costa_Rica', 'UTC'):
            with self.subTest(tz):
                Piece = self.Piece.with_context(tz=tz)
                spec = {'model': 'res.partner', 'domain': self.domain, 'groupby': 'create_date:month', 'sort': 'group'}
                self.assertEqual([row['value'] for row in Piece.preview_data(spec)['rows']], [1, 0, 1, 1])

    def test_dates_of_a_linked_record(self):
        self.set_dates('2026-01-15', '2026-04-15', '2026-04-15')
        children = self.env['res.partner'].create([
            {'name': 'Child', 'parent_id': partner.id} for partner in self.partners[:2]
        ])
        data = self.preview(domain=str([('id', 'in', children.ids)]), groupby='parent_id.create_date:month', sort='group')
        self.assertEqual([row['value'] for row in data.get('rows', [])], [1, 1])

    def test_records_without_date_go_last(self):
        self.set_dates('2026-01-15', '2026-03-15', None)
        data = self.preview(groupby='create_date:month', sort='group', limit=2)
        self.assertEqual([(row['label'] == 'None', row['value']) for row in data['rows']], [(False, 0), (False, 1), (True, 1)])
        self.assertEqual(data['truncated'], 'last')

    def test_pie_knows_the_whole(self):
        data = self.preview(groupby='function', measure='color:sum', limit=1, piece_type='pie')
        self.assertEqual((data['rows'][0]['value'], data['total']), (5, 8))
        self.assertEqual(self.preview(groupby='function', measure='color:sum', piece_type='pie')['total'], 8)

    def test_wrong_values_do_not_break_the_board(self):
        for spec in (
            {'limit': -5}, {'limit': '3'}, {'groupby': ['name']}, {'sort': []}, {'measure': 3},
            {'domain': "[('id', '=', 'abc')]"},
        ):
            with self.subTest(spec), mute_logger('odoo.sql_db'):
                self.assertEqual(self.preview(**{'groupby': 'function', **spec})['status'], 'invalid')
        self.assertEqual(self.preview()['total'], 3)

    def test_days_of_the_time_zone_of_the_user(self):
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET create_date = '2026-03-02 03:00:00' WHERE id IN %s", [tuple(self.partners.ids)])
        Piece = self.Piece.with_context(tz='America/Costa_Rica')
        data = Piece.preview_data({'model': 'res.partner', 'domain': self.domain, 'groupby': 'create_date:day'})
        # At 21:00 of the day before in Costa Rica
        self.assertIn(('create_date', '>=', '2026-03-01 06:00:00'), [tuple(leaf) for leaf in data['rows'][0]['domain'] if len(leaf) == 3])

    def test_describe_model(self):
        description = self.Piece.describe_model('res.partner')
        self.assertFalse(self.Piece.describe_model('ir.config_parameter'))
        self.assertFalse(self.Piece.describe_model('no.model'))
        self.assertIn('__count', [measure['id'] for measure in description['measures']])
        groups = [group['id'] for group in description['groups']]
        self.assertIn('country_id', groups)
        self.assertIn('create_date:month', groups)
        for group in groups:
            with self.subTest(group):
                self.assertEqual(self.preview(groupby=group)['status'], 'ok')

    def test_model_without_access(self):
        self.assertEqual(self.preview(model='ir.config_parameter', domain='[]'), {'status': 'no_access'})

    def test_filter_is_never_run(self):
        data = self.preview(domain="[('id', '=', __import__('os').getpid())]")
        self.assertEqual(data['status'], 'invalid')

    def test_invalid_pieces_are_not_saved(self):
        board = self.env['sapphire.board'].with_user(self.user).create({'name': 'Board'})
        for spec in (
            {'model': 'no.model'},
            {'model': 'res.partner', 'measure': 'name:sum'},
            {'model': 'res.partner', 'measure': 'color:array_agg'},
            {'model': 'res.partner', 'groupby': 'create_date'},
            {'model': 'res.partner', 'groupby': 'missing'},
            {'model': 'res.partner', 'limit': -1},
            {'model': 'res.partner', 'domain': '[("missing", "=", 1)]'},
        ):
            with self.subTest(spec), self.assertRaises(ValidationError):
                self.Piece.create({'name': 'Piece', 'board_id': board.id, **spec})
