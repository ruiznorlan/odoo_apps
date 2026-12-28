# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
from datetime import date
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPieceFilters(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='sapphire_user', groups='base.group_user', tz='America/Costa_Rica')
        cls.countries = cls.env.ref('base.cr') + cls.env.ref('base.pa')
        cls.partners = cls.env['res.partner'].create([
            {'name': f'Sapphire {index}', 'country_id': country.id, 'color': index, 'employee': index == 1}
            for index, country in enumerate((cls.countries[0], cls.countries[0], cls.countries[1]), 1)
        ])
        cls.Piece = cls.env['sapphire.piece'].with_user(cls.user)
        cls.spec = {'model': 'res.partner', 'domain': str([('id', 'in', cls.partners.ids)])}

    def setUp(self):
        super().setUp()
        self.today = date(2026, 5, 20)
        self.startPatcher(patch.object(fields.Date, 'context_today', lambda record, timestamp=None: self.today))

    def set_dates(self, *dates):
        self.env.flush_all()
        for partner, day in zip(self.partners, dates, strict=True):
            self.env.cr.execute("UPDATE res_partner SET create_date = %s WHERE id = %s", [day, partner.id])
        self.env.invalidate_all()

    def read(self, period=None, filters=(), **spec):
        query = {'period': period if isinstance(period, dict) else {'id': period or 'all'}, 'filters': list(filters)}
        return self.Piece.preview_data({**self.spec, **spec}, query)

    # -------------------------------------------------------------------------
    # Period
    # -------------------------------------------------------------------------

    def test_days_of_each_period(self):
        for name, start, stop in (
            ('day', '2026-05-20', '2026-05-21'),
            ('month', '2026-05-01', '2026-06-01'),
            ('quarter', '2026-04-01', '2026-07-01'),
            ('year', '2026-01-01', '2027-01-01'),
            ('last_month', '2026-04-01', '2026-05-01'),
            ('last_year', '2025-01-01', '2026-01-01'),
            ('last_30_days', '2026-04-21', '2026-05-21'),
        ):
            with self.subTest(name):
                self.assertEqual([str(day) for day in self.Piece._resolve_period({'id': name})[:2]], [start, stop])
        self.env['res.lang']._lang_get('en_US').week_start = '1'
        self.assertEqual(str(self.Piece._resolve_period({'id': 'week'})[0]), '2026-05-18')
        custom = self.Piece._resolve_period({'id': 'custom', 'start': '2026-05-03', 'stop': '2026-05-05'})
        self.assertEqual([str(day) for day in custom[:2]], ['2026-05-03', '2026-05-06'])

    def test_period_starts_and_ends_at_midnight_of_the_user(self):
        # The first and the last second of May in Costa Rica, and one more
        self.set_dates('2026-05-01 06:00:00', '2026-06-01 05:59:59', '2026-06-01 06:00:00')
        self.assertEqual(self.read('month')['total'], 2)
        self.assertEqual(self.read({'id': 'custom', 'start': '2026-06-01'})['total'], 1)
        self.assertEqual(self.read({'id': 'custom', 'stop': '2026-05-01'})['total'], 1)

    def test_piece_that_does_not_follow_the_period(self):
        self.set_dates('2020-01-01', '2020-01-01', '2026-05-10')
        self.assertEqual(self.read('month')['total'], 1)
        data = self.read('month', date_field='none')
        self.assertEqual((data['total'], data['ignores_period']), (3, False))
        self.assertEqual(self.read('month', date_field='name')['status'], 'invalid')

    def test_wrong_queries_are_explained(self):
        country_filter = {'model': 'res.partner', 'groupby': 'country_id', 'values': [1]}
        for period, board_filter in (
            ({'id': 'century'}, country_filter),
            ({'id': 5}, country_filter),
            ({'id': 'custom', 'start': 'yesterday'}, country_filter),
            ({'id': 'custom', 'start': '2026-05-05', 'stop': '2026-05-01'}, country_filter),
            (None, {'model': 'res.partner'}),
            (None, 'country'),
            (None, {**country_filter, 'model': 'no.model'}),
            (None, {**country_filter, 'groupby': 'no_field'}),
            (None, {**country_filter, 'values': [[1]]}),
            (None, {**country_filter, 'groupby': 'create_date:month', 'values': ['May']}),
            (None, {**country_filter, 'groupby': 'create_date:month', 'values': [5]}),
        ):
            with self.subTest(period=period, board_filter=board_filter):
                self.assertEqual(self.read(period, [board_filter])['status'], 'invalid')

    # -------------------------------------------------------------------------
    # Comparison
    # -------------------------------------------------------------------------

    def test_compare_with_the_same_stretch(self):
        # Today is the 20th: what came later in April is not compared
        self.set_dates('2026-05-10', '2026-04-10', '2026-04-25')
        data = self.read('month', compare='previous')
        self.assertEqual((data['total'], data['previous']), (1, 1))
        self.assertIn('04/20/2026', data['previous_label'])
        self.assertEqual(self.read('last_month', compare='previous')['previous'], 0)
        self.assertNotIn('previous', self.read('all', compare='previous'))
        self.set_dates('2026-05-10', '2025-05-10', '2025-04-10')
        self.assertEqual(self.read('month', compare='year')['previous'], 1)

    def test_compare_a_line(self):
        self.set_dates('2026-02-10', '2025-01-10', '2025-05-10')
        spec = {'groupby': 'create_date:month', 'sort': 'group', 'piece_type': 'line'}
        data = self.read('year', compare='previous', **spec)
        # From the beginning of the year until today
        self.assertEqual([row['value'] for row in data['rows']], [0, 1, 0, 0, 0])
        self.assertEqual(data['previous'], [1, 0, 0, 0, 1])
        self.assertNotIn('previous', self.read('year', **spec))

    def test_same_stretch_at_the_end_of_the_month(self):
        for today, period, compare, stop in (
            ('2026-03-28', 'month', 'previous', '2026-02-28'),
            ('2026-03-30', 'month', 'previous', '2026-02-28'),
            ('2026-03-31', 'month', 'previous', '2026-02-28'),
            ('2026-05-30', 'month', 'previous', '2026-04-30'),
            ('2026-05-30', 'quarter', 'previous', '2026-02-28'),
            ('2028-02-28', 'year', 'year', '2027-02-28'),
            ('2028-02-29', 'month', 'year', '2027-02-28'),
            ('2026-03-10', 'last_month', 'previous', '2026-01-31'),
        ):
            with self.subTest(today=today, period=period, compare=compare):
                self.today = date.fromisoformat(today)
                label = self.read(period, compare=compare)['previous_label']
                self.assertTrue(label.endswith(date.fromisoformat(stop).strftime('%m/%d/%Y')), label)

    def test_what_is_planned_for_later_is_not_compared(self):
        self.set_dates('2026-05-10', '2026-05-28', '2026-04-10')
        data = self.read('month', compare='previous')
        self.assertEqual((data['total'], data['comparable'], data['previous']), (2, 1, 1))

    def test_compare_a_month_chosen_with_a_click(self):
        self.set_dates('2026-03-10', '2025-03-10', '2025-04-10')
        march = {'model': 'res.partner', 'groupby': 'create_date:month', 'values': ['2026-03-01 06:00:00']}
        data = self.read('year', [march], compare='previous')
        self.assertEqual((data['total'], data['previous']), (1, 1))
        self.assertIn('03/31/2025', data['previous_label'])
        # Without a period, the month is the period
        self.set_dates('2026-03-10', '2026-02-10', '2025-04-10')
        self.assertEqual(self.read(filters=[march], compare='previous')['previous'], 1)
        # Out of the period there is nothing
        data = self.read('month', [march], compare='previous')
        self.assertEqual(data['total'], 0)
        self.assertNotIn('previous', data)

    def test_compare_each_month_with_its_own(self):
        spec = {'groupby': 'create_date:month', 'sort': 'group', 'piece_type': 'line', 'compare': 'previous'}
        self.set_dates('2026-02-10', '2025-11-10', '2025-02-10')
        self.assertEqual(self.read('year', limit=5, **spec)['previous'], [0, 1, 0, 0, 0])
        self.assertEqual(self.read('year', limit=4, **spec)['previous'], [1, 0, 0, 0])
        self.set_dates('2026-05-10', '2026-04-10', '2026-03-31 12:00:00')
        data = self.read({'id': 'custom', 'start': '2026-05-01', 'stop': '2026-05-31'}, **spec)
        self.assertEqual(data['previous'], [1])
        self.assertNotIn('previous', self.read('month', **{**spec, 'groupby': 'create_date:day'}))

    def test_line_without_a_month_for_each_month(self):
        # 30 days in one month, and the 30 before in two
        self.today = date(2026, 12, 31)
        self.set_dates('2026-12-10', '2026-12-01 12:00:00', '2026-11-10')
        spec = {'groupby': 'create_date:month', 'sort': 'group', 'piece_type': 'line', 'compare': 'previous'}
        self.assertNotIn('previous', self.read('last_30_days', **spec))
        self.assertEqual(self.read('last_30_days', compare='previous')['previous'], 2)

    def test_the_future_is_not_compared(self):
        self.set_dates('2026-06-10', '2026-05-10', '2026-05-10')
        data = self.read({'id': 'custom', 'start': '2026-06-01', 'stop': '2026-06-30'}, compare='previous')
        self.assertEqual(data['total'], 1)
        self.assertNotIn('previous', data)

    def test_the_order_of_the_clicks_does_not_matter(self):
        self.set_dates('2026-03-10', '2026-02-10', '2025-03-10')
        month = {'model': 'res.partner', 'groupby': 'create_date:month', 'values': ['2026-03-01 06:00:00']}
        year = {'model': 'res.partner', 'groupby': 'create_date:year', 'values': ['2026-01-01 06:00:00']}
        labels = {self.read(filters=filters, compare='previous')['previous_label'] for filters in ([month, year], [year, month])}
        self.assertEqual(len(labels), 1)
        self.assertIn('02/28/2026', labels.pop())

    # -------------------------------------------------------------------------
    # Filters
    # -------------------------------------------------------------------------

    def test_filters_are_combined(self):
        self.set_dates('2026-05-10', '2026-04-10', '2026-05-10')
        by_country = {'model': 'res.partner', 'groupby': 'country_id', 'values': [self.countries[0].id]}
        by_kind = {'model': 'res.partner', 'groupby': 'employee', 'values': [False]}
        self.assertEqual(self.read(filters=[by_country])['total'], 2)
        self.assertEqual(self.read(filters=[by_country, by_kind])['total'], 1)
        self.assertEqual(self.read('month', [by_country])['total'], 1)
        self.assertEqual(self.read('month', [by_country, by_kind])['total'], 0)
        self.partners[0].country_id = False
        self.assertEqual(self.read(filters=[{**by_country, 'values': [False]}])['total'], 1)

    def test_filter_by_a_group_of_dates(self):
        self.set_dates('2026-05-01 05:00:00', '2026-05-01 07:00:00', None)
        rows = self.read(groupby='create_date:month', sort='group')['rows']
        self.assertEqual([row['value'] for row in rows], [1, 1, 1])
        for row in rows:
            with self.subTest(row['label']):
                month = {'model': 'res.partner', 'groupby': 'create_date:month', 'values': [row['key']]}
                self.assertEqual(self.read(filters=[month])['total'], 1)

    def test_years_before_1000(self):
        self.set_dates('0202-05-10', '2026-05-10', '2026-05-10')
        row = self.read(groupby='create_date:month', sort='group')['rows'][0]
        month = {'model': 'res.partner', 'groupby': 'create_date:month', 'values': [row['key']]}
        data = self.read(filters=[month])
        self.assertEqual(data['total'], 1)
        for domain in (data['domain'], row['domain']):
            self.assertEqual(self.env['res.partner'].search(domain) & self.partners, self.partners[0])

    def test_restricted_fields(self):
        by_country = {'model': 'res.partner', 'groupby': 'country_id', 'values': [self.countries[0].id]}
        states = {'model': 'res.country.state', 'domain': '[]', 'filters': [by_country]}
        # Not read before: Odoo remembers in each transaction which fields could be read
        with patch.object(self.env['res.country.state']._fields['country_id'], 'groups', 'base.group_system'):
            data = self.read(**states)
            self.assertEqual((data['status'], data['ignored']), ('ok', [0]))
            by_state_country = {'model': 'res.country.state', 'groupby': 'country_id', 'values': [self.countries[0].id]}
            self.assertEqual(self.read(model='res.country.state', domain='[]', filters=[by_state_country]), {'status': 'no_access'})
            Board = self.env['sapphire.board'].with_user(self.user)
            self.assertFalse(Board._describe_filters([{'model': 'res.country.state', 'field': 'country_id'}]))

    def test_filter_of_other_data(self):
        by_country = {'model': 'res.partner', 'groupby': 'country_id', 'values': [self.countries[0].id]}
        states = self.env['res.country.state'].search_count([('country_id', '=', self.countries[0].id)])
        data = self.read(filters=[by_country], model='res.country.state', domain='[]')
        self.assertEqual((data['total'], data['ignored']), (states, []))
        data = self.read(filters=[by_country], model='res.country', domain='[]')
        self.assertEqual((data['total'], data['ignored']), (1, []))
        # Nothing links the currencies with a country, and it is said
        data = self.read(filters=[by_country], model='res.currency', domain='[]')
        self.assertEqual((data['total'], data['ignored']), (self.env['res.currency'].search_count([]), [0]))

    def test_records_are_those_of_the_figure(self):
        self.set_dates('2026-05-10', '2026-05-11', '9999-12-31')
        by_country = {'model': 'res.partner', 'groupby': 'country_id', 'values': [self.countries[0].id]}
        for period in ('all', 'month'):
            for groupby in (False, 'country_id', 'create_date:month', 'employee'):
                for filters in ([], [by_country]):
                    with self.subTest(period=period, groupby=groupby, filters=filters):
                        data = self.read(period, filters, groupby=groupby)
                        Partner = self.env['res.partner'].with_user(self.user)
                        count = Partner.search_count(data['domain'])
                        self.assertEqual(count, sum(row['value'] for row in data['rows']) if groupby else data['total'])
                        for row in data.get('rows', []):
                            self.assertEqual(Partner.search_count(data['domain'] + row['domain']), row['value'])

    # -------------------------------------------------------------------------
    # Board
    # -------------------------------------------------------------------------

    def test_filters_of_the_board(self):
        board = self.env['sapphire.board'].with_user(self.user).create({
            'name': 'Board', 'piece_ids': [Command.create({'name': 'Piece', 'groupby': 'country_id', **self.spec})],
        })
        candidates = board.get_filter_candidates()
        # What the board shows goes first
        country = candidates[0]
        self.assertEqual(country['field'], 'country_id')
        self.assertEqual(country['relation'], 'res.country')
        self.assertNotIn('create_uid', [item['field'] for item in candidates])
        board.filters = [{'model': 'res.partner', 'field': 'country_id'}]
        self.assertEqual(board.get_board()['filters'], [country])
        self.assertNotIn('country_id', [item['field'] for item in board.get_filter_candidates()])
        for filters in (
            'country', [{'model': 'res.partner'}], [{'model': 'no.model', 'field': 'x'}], [{'model': 'res.partner', 'field': 'name'}],
        ):
            with self.subTest(filters), self.assertRaises(ValidationError):
                board.filters = filters

    def test_filters_that_cannot_be_seen_are_not_lost(self):
        hidden = {'model': 'ir.cron', 'field': 'user_id'}
        country = {'model': 'res.partner', 'field': 'country_id'}
        board = self.env['sapphire.board'].create({'name': 'Board', 'owner_id': self.user.id, 'filters': [hidden]})
        own_board = board.with_user(self.user)
        self.assertEqual([item['field'] for item in own_board.add_filter(**country)], ['country_id'])
        self.assertEqual(board.filters, [hidden, country])
        self.assertEqual(own_board.remove_filter(**country), [])
        self.assertEqual(board.filters, [hidden])
        # Those of an application that was removed do not prevent from changing the others
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE sapphire_board SET filters = %s WHERE id = %s",
            [json.dumps([{'model': 'removed.model', 'field': 'user_id'}, hidden]), board.id],
        )
        self.env.invalidate_all()
        own_board.add_filter(**country)
        self.assertEqual(board.filters, [hidden, country])

    def test_filters_do_not_show_what_cannot_be_read(self):
        data = self.read(filters=[{'model': 'res.users', 'groupby': 'company_id', 'values': [1]}], model='ir.config_parameter', domain='[]')
        self.assertEqual(data, {'status': 'no_access'})
        other = new_test_user(self.env, login='sapphire_other', groups='base.group_user')
        board = self.env['sapphire.board'].with_user(self.user).create({'name': 'Board'})
        with self.assertRaises(AccessError):
            board.with_user(other).get_filter_candidates()
