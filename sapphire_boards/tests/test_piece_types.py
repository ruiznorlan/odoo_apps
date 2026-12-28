# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.modules.module import load_script
from odoo.tests import TransactionCase, new_test_user, tagged

ROW_TYPES = ('bar', 'line', 'area', 'donut', 'pie', 'funnel', 'scatter', 'heatmap', 'sankey', 'map', 'table')


@tagged('post_install', '-at_install')
class TestPieceTypes(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='sapphire_user', groups='base.group_user', tz='America/Costa_Rica')
        cls.costa_rica, cls.panama = cls.env.ref('base.cr'), cls.env.ref('base.pa')
        cls.san_jose = cls.env.ref('base.state_SJ')
        cls.partners = cls.env['res.partner'].create([
            {
                'name': f'Sapphire {index}', 'country_id': country.id, 'state_id': state.id, 'function': function,
                'color': index, 'employee': index == 1,
            }
            for index, (country, state, function) in enumerate((
                (cls.costa_rica, cls.san_jose, 'Miner'),
                (cls.costa_rica, cls.san_jose, 'Miner'),
                (cls.panama, cls.env['res.country.state'], 'Jeweler'),
            ), 1)
        ])
        cls.Piece = cls.env['sapphire.piece'].with_user(cls.user)
        cls.spec = {'model': 'res.partner', 'domain': str([('id', 'in', cls.partners.ids)])}

    def setUp(self):
        super().setUp()
        self.today = date(2026, 5, 20)
        self.startPatcher(patch.object(fields.Date, 'context_today', lambda record, timestamp=None: self.today))

    def read(self, period=None, **spec):
        query = period and {'period': {'id': period}, 'filters': []}
        return self.Piece.preview_data({**self.spec, **spec}, query)

    def new_contacts(self, values):
        partners = self.env['res.partner'].create(values)
        return str([('id', 'in', partners.ids)])

    def assert_rows_open_their_records(self, rows):
        for row in rows:
            records = self.env['res.partner'].search([('id', 'in', self.partners.ids), *row['domain']])
            self.assertEqual(len(records), row['value'])

    # -------------------------------------------------------------------------
    # Goal
    # -------------------------------------------------------------------------

    def test_fixed_goal(self):
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET create_date = '2026-05-10 12:00:00' WHERE id IN %s", [tuple(self.partners.ids)])
        self.env.invalidate_all()
        for period, total in ((None, 3), ('month', 3), ('quarter', 3), ('year', 3), ('last_month', 0)):
            with self.subTest(period):
                data = self.read(period, piece_type='goal', goal=10)
                self.assertEqual(data['status'], 'ok')
                self.assertEqual((data['total'], data['goal']), (total, 10))

    def test_goal_grows_with_the_period(self):
        for goal_per, goal, period, expected in (
            ('month', 100, 'year', 1200),
            ('month', 100, 'quarter', 300),
            ('month', 100, 'last_month', 100),
            ('month', 100, None, None),
            ('quarter', 300, 'year', 1200),
            ('quarter', 300, 'month', 100),
            ('day', 2, 'last_30_days', 60),
        ):
            with self.subTest(goal_per=goal_per, period=period):
                data = self.read(period, piece_type='goal', goal=goal, goal_per=goal_per)
                self.assertEqual(data['status'], 'ok')
                self.assertEqual(data['goal'], expected)

    def test_invalid_goal(self):
        for spec in ({'groupby': 'country_id'}, {'goal_per': 'century'}):
            with self.subTest(spec):
                self.assertEqual(self.read(piece_type='goal', goal=10, **spec)['status'], 'invalid')

    # -------------------------------------------------------------------------
    # Two ways to split, or two measures
    # -------------------------------------------------------------------------

    def test_heatmap(self):
        data = self.read(piece_type='heatmap', groupby='country_id', groupby2='function')
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(
            {(row['key'], row['key2'], row['label2'], row['value']) for row in data['rows']},
            {(self.costa_rica.id, 'Miner', 'Miner', 2), (self.panama.id, 'Jeweler', 'Jeweler', 1)},
        )
        self.assertEqual(data['group_label2'], self.env['res.partner']._fields['function']._description_string(self.env))
        self.assertFalse(data['is_date'])
        self.assertFalse(data['is_date2'])
        self.assert_rows_open_their_records(data['rows'])

    def test_heatmap_with_dates(self):
        for groupby, groupby2 in (('create_date:month', 'function'), ('function', 'create_date:month')):
            with self.subTest(groupby):
                data = self.read(piece_type='heatmap', groupby=groupby, groupby2=groupby2)
                self.assertEqual(data['status'], 'ok')
                self.assertEqual((data['is_date'], data['is_date2']), (':' in groupby, ':' in groupby2))
                self.assertEqual(sum(row['value'] for row in data['rows']), 3)
                self.assert_rows_open_their_records(data['rows'])

    def test_pairs_need_two_ways_to_split(self):
        for piece_type in ('heatmap', 'sankey'):
            for groupby2 in (False, 'country_id'):
                with self.subTest(piece_type, groupby2=groupby2):
                    data = self.read(piece_type=piece_type, groupby='country_id', groupby2=groupby2)
                    self.assertEqual(data['status'], 'invalid')

    def test_scatter(self):
        data = self.read(piece_type='scatter', groupby='function', measure='color:sum', measure2='__count')
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(
            {(row['label'], row['value'], row['value2']) for row in data['rows']},
            {('Miner', 3, 2), ('Jeweler', 3, 1)},
        )
        self.assertEqual((data['type'], data['type2']), ('integer', 'integer'))
        color_label = self.env['res.partner']._fields['color']._description_string(self.env)
        self.assertEqual((data['measure_label'], data['measure_label2']), (color_label, 'Quantity'))

    def test_scatter_measures(self):
        self.assertEqual(self.read(piece_type='scatter', groupby='function')['status'], 'invalid')
        data = self.read(piece_type='scatter', groupby='function', measure='color:sum', measure2='color:sum')
        self.assertEqual(data['status'], 'ok')
        self.assertEqual([(row['value'], row['value2']) for row in data['rows']], [(3, 3), (3, 3)])

    # -------------------------------------------------------------------------
    # Map
    # -------------------------------------------------------------------------

    def test_map_of_countries(self):
        nowhere = self.env['res.partner'].create({'name': 'Sapphire nowhere'})
        domain = str([('id', 'in', (self.partners + nowhere).ids)])
        data = self.read(piece_type='map', groupby='country_id', domain=domain)
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['map'], 'world')
        codes = {row['key']: row.get('code') for row in data['rows']}
        self.assertEqual(codes, {self.costa_rica.id: 'CR', self.panama.id: 'PA', False: None})
        self.assertNotIn('code', next(row for row in data['rows'] if not row['key']))

    def test_map_of_provinces(self):
        united_states = self.env.ref('base.us')
        foreign = self.env['res.country.state'].search([('country_id', '=', united_states.id)], limit=1)
        self.partners[2].write({'country_id': united_states.id, 'state_id': foreign.id})
        data = self.read(piece_type='map', groupby='state_id')
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['map'], 'cr')
        self.assertEqual(
            {row['key']: row['code'] for row in data['rows']},
            {self.san_jose.id: self.san_jose.code, foreign.id: False},
        )

    def test_map_needs_places(self):
        self.assertEqual(self.read(piece_type='map', groupby='function')['status'], 'invalid')

    # -------------------------------------------------------------------------
    # Every type with rows
    # -------------------------------------------------------------------------

    def type_spec(self, piece_type, **values):
        spec = {'piece_type': piece_type, 'groupby': 'country_id' if piece_type == 'map' else 'function'}
        if piece_type in ('heatmap', 'sankey'):
            spec['groupby2'] = 'country_id'
        if piece_type == 'scatter':
            spec['measure2'] = '__count'
        return {**spec, **values}

    def test_types_without_records(self):
        for piece_type in ROW_TYPES:
            with self.subTest(piece_type):
                data = self.read(**self.type_spec(piece_type, domain="[('id', '=', 0)]"))
                self.assertEqual(data['status'], 'ok')
                self.assertEqual(data['rows'], [])

    def test_types_with_one_record(self):
        domain = str([('id', '=', self.partners[0].id)])
        for piece_type in ROW_TYPES:
            with self.subTest(piece_type):
                data = self.read(**self.type_spec(piece_type, domain=domain))
                self.assertEqual(data['status'], 'ok')
                self.assertEqual([row['value'] for row in data['rows']], [1])

    def test_types_with_negative_values(self):
        self.partners[2].color = -5
        for piece_type in ROW_TYPES:
            with self.subTest(piece_type):
                data = self.read(**self.type_spec(piece_type, measure='color:sum'))
                self.assertEqual(data['status'], 'ok')
                self.assertIn(-5, [row['value'] for row in data['rows']])

    def test_types_with_many_groups(self):
        domain = self.new_contacts([
            {'name': f'Sapphire many {index}', 'function': f'Function {index:03}', 'color': 1} for index in range(110)
        ])
        for piece_type in ('donut', 'pie', 'funnel'):
            for measure in ('__count', 'color:sum'):
                with self.subTest(piece_type, measure=measure):
                    data = self.read(**self.type_spec(piece_type, domain=domain, measure=measure))
                    self.assertEqual(data['status'], 'ok')
                    self.assertTrue(data['truncated'])
                    self.assertEqual(len(data['rows']), 100)
                    self.assertEqual(data['total'], 110)
        data = self.read(**self.type_spec('bar', domain=domain))
        self.assertEqual(data['status'], 'ok')
        self.assertTrue(data['truncated'])
        self.assertEqual(len(data['rows']), 100)

    def test_funnel_total(self):
        for piece_type in ('pie', 'funnel'):
            with self.subTest(piece_type):
                data = self.read(piece_type=piece_type, groupby='function', measure='color:sum', limit=1)
                self.assertEqual(data['total'], 6)
                self.assertEqual(len(data['rows']), 1)

    # -------------------------------------------------------------------------
    # Pieces
    # -------------------------------------------------------------------------

    def test_options(self):
        board = self.env['sapphire.board'].with_user(self.user).create({'name': 'Options'})
        piece = self.Piece.create({'name': 'Goal', 'board_id': board.id, 'model': 'res.partner', 'piece_type': 'goal'})
        options = {'color': 2, 'labels': True, 'unit': 'kg', 'shape': 'gauge'}
        piece.options = options
        self.env.flush_all()
        piece.invalidate_recordset()
        self.assertEqual(piece.options, options)
        for wrong in ({'color': 9}, {'color': True}, {'unit': 'x' * 21}, {'shape': 'star'}, {'other': 1}, ['color']):
            with self.subTest(wrong), self.assertRaises(ValidationError):
                piece.options = wrong

    def test_description_of_the_places(self):
        groups = self.Piece.describe_model('res.partner')['groups']
        self.assertEqual(next(group for group in groups if group['id'] == 'country_id')['relation'], 'res.country')

    def test_migration_keeps_how_the_pies_look(self):
        board = self.env['sapphire.board'].create({
            'name': 'Old',
            'piece_ids': [
                Command.create({'name': piece_type, 'model': 'res.partner', 'piece_type': piece_type, 'groupby': 'country_id'})
                for piece_type in ('pie', 'bar')
            ],
        })
        self.env.flush_all()
        script = load_script('sapphire_boards/migrations/20.0.1.2.0/post-migrate.py', 'sapphire_boards_post_migrate')
        script.migrate(self.env.cr, '20.0.1.1.0')
        self.env.invalidate_all()
        self.assertEqual(
            {piece.name: piece.piece_type for piece in board.piece_ids},
            {'pie': 'donut', 'bar': 'bar'},
        )

    # -------------------------------------------------------------------------
    # Limits
    # -------------------------------------------------------------------------

    def test_goal_of_data_without_period(self):
        data = self.read('month', piece_type='goal', goal=100, goal_per='month', date_field='none')
        self.assertIsNone(data['goal'])
        self.assertFalse(data['follows_period'])
        self.assertEqual(self.read('month', piece_type='goal', goal=100, date_field='none')['goal'], 100)

    def test_wrong_goals(self):
        for values in ({'goal': float('nan')}, {'goal': float('inf')}, {'goal': 1e308}, {'goal': 1, 'goal_per': 'week'}):
            with self.subTest(values):
                self.assertEqual(self.read('year', piece_type='goal', **values)['status'], 'invalid')
        board = self.env['sapphire.board'].create({'name': 'Goals'})
        with self.assertRaises(ValidationError):
            self.env['sapphire.piece'].create({
                'name': 'Goal', 'board_id': board.id, 'model': 'res.partner', 'piece_type': 'goal', 'goal': float('nan'),
            })

    def test_rows_need_a_group(self):
        for piece_type in ROW_TYPES:
            with self.subTest(piece_type):
                self.assertEqual(self.read(piece_type=piece_type, measure2='__count')['status'], 'invalid')

    def test_places_of_the_contact_sorted_by_name(self):
        countries = [self.env.ref(f'base.{code}') for code in ('ch', 'cr', 'de')]
        users = self.env['res.users'].create([
            {'name': country.name, 'login': f'sapphire_{country.code}', 'country_id': country.id} for country in countries
        ])
        spec = {'model': 'res.users', 'domain': str([('id', 'in', users.ids)]), 'groupby': 'partner_id.country_id', 'sort': 'group'}
        data = self.read(piece_type='table', **spec)
        self.assertEqual([row['label'] for row in data['rows']], ['Costa Rica', 'Germany', 'Switzerland'])
        data = self.read(piece_type='table', limit=2, **spec)
        self.assertEqual([row['label'] for row in data['rows']], ['Costa Rica', 'Germany'])
        self.assertTrue(data['truncated'])

    def test_too_many_pairs(self):
        # 30 groups of 20: each of those that are shown has all its pairs
        domain = self.new_contacts([
            {'name': 'Pair', 'function': f'Function {row:02}', 'website': f'http://{column}.example.com', 'color': row + 1}
            for row in range(30) for column in range(20)
        ])
        data = self.read(piece_type='heatmap', domain=domain, groupby='function', groupby2='website', measure='color:sum')
        self.assertTrue(data['truncated'])
        self.assertEqual(len(data['rows']), 15 * 15)
        self.assertEqual({row['label'] for row in data['rows']}, {f'Function {row:02}' for row in range(15, 30)})

    def test_wrong_date_in_a_pair(self):
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET create_date = '0202-05-05' WHERE id = %s", [self.partners[0].id])
        self.env.invalidate_all()
        for groupby, groupby2 in (('create_date:month', 'function'), ('function', 'create_date:month')):
            with self.subTest(groupby):
                self.assert_rows_open_their_records(self.read(piece_type='heatmap', groupby=groupby, groupby2=groupby2)['rows'])

    def test_click_on_two_dates(self):
        query = {'period': {'id': 'all'}, 'filters': [
            {'model': 'res.partner', 'groupby': 'create_date:month', 'values': ['2026-10-01 06:00:00']},
            {'model': 'res.partner', 'groupby': 'write_date:month', 'values': ['2026-12-01 06:00:00']},
        ]}
        data = self.Piece.preview_data({'model': 'res.users'}, query)
        self.assertEqual(data['ignored'], [1])
        # In the same data each one filters its own date
        self.assertEqual(self.Piece.preview_data(self.spec, query)['ignored'], [])
