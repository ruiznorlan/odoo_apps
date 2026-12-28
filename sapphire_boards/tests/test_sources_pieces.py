# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

AUTHOR = 'sapphire_boards.sapphire_boards_group_author'
# Day, job position, color and employee: the same for the contacts and for the source
ROWS = (
    ((2026, 1, 10), 'Miner', 10, True),
    ((2026, 3, 5), 'Miner', 5, False),
    ((2026, 5, 2), 'Jeweler', -3, False),
    ((2026, 5, 15), None, 7, True),
    ((2026, 5, 18), 'Cutter', None, False),
    ((2025, 5, 10), 'Miner', 4, False),
    ((2026, 4, 12), 'Cutter', 20, False),
    (None, 'Jeweler', 2, False),
)


class SourcePiecesCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.author = new_test_user(cls.env, login='sapphire_author', groups=AUTHOR, tz='America/Costa_Rica')
        cls.reader, cls.stranger, cls.editor = [
            new_test_user(cls.env, login=f'sapphire_{login}', groups='base.group_user', tz='America/Costa_Rica')
            for login in ('reader', 'stranger', 'editor')
        ]

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.object(fields.Date, 'context_today', lambda record, timestamp=None: date(2026, 5, 20)))
        # The code runs in another cursor, that has to see the data of the test
        self.enterContext(self.registry_test_mode())

    def source(self, rows, **values):
        """ Return a tested source that returns some rows, written as Python. """
        source = self.env['sapphire.source'].with_user(self.author).create({
            'name': 'Fixed source', 'source_type': 'python', 'code': f'result = {rows}',
            'reader_ids': [Command.link(self.reader.id)], **values,
        })
        source.action_test()
        return source

    def read(self, model, period=None, filters=(), user=None, **spec):
        query = {'period': {'id': period or 'all'}, 'filters': list(filters), 'trend': True}
        Piece = self.env['sapphire.piece'].with_user(user or self.author)
        return Piece.preview_data({'model': model, **spec}, query)

    def board(self, **values):
        return self.env['sapphire.board'].with_user(self.author).create({'name': 'Board of sources', **values})

    def piece(self, board, user=None, **values):
        return self.env['sapphire.piece'].with_user(user or self.author).create({
            'name': 'Piece', 'board_id': board.id, **values,
        })


@tagged('post_install', '-at_install')
class TestSourcesPieces(SourcePiecesCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partners = cls.env['res.partner'].create([
            {'name': f'Sapphire {index}', 'function': function or False, 'color': color or 0, 'employee': employee}
            for index, (_day, function, color, employee) in enumerate(ROWS)
        ])
        cls.env.flush_all()
        for partner, (day, _function, color, _employee) in zip(cls.partners, ROWS, strict=True):
            cls.env.cr.execute(
                "UPDATE res_partner SET create_date = %s, color = %s WHERE id = %s",
                [day and date(*day).isoformat() + ' 12:00:00', color, partner.id],
            )
        cls.env.invalidate_all()
        cls.rows = '[' + ', '.join(
            f"{{'create_date': {day and f'datetime.date{day}'}, 'function': {function!r}, "
            f"'color': {color}, 'employee': {employee}}}"
            for day, function, color, employee in ROWS
        ) + ']'

    def both(self, period=None, **spec):
        """ Return the data of the same piece with the contacts and with the source. """
        if not hasattr(self, 'fixed'):
            self.fixed = self.source(self.rows)
        domain = str([('id', 'in', self.partners.ids)])
        expected = self.read('res.partner', period, domain=domain, date_field=spec.pop('date_field', 'create_date'), **spec)
        data = self.read(self.fixed._get_key(), period, **spec)
        self.assertEqual(expected['status'], 'ok', expected)
        self.assertEqual(data['status'], 'ok', data)
        return expected, data

    def assert_same(self, period=None, **spec):
        expected, data = self.both(period, **spec)
        names = ('total', 'type', 'truncated', 'previous', 'previous_label', 'comparable', 'goal', 'is_date', 'is_date2', 'trend')
        for name in names:
            self.assertEqual(data.get(name), expected.get(name), name)

        def simplify(result):
            return [
                (row['label'], row.get('label2'), row['value'], row.get('value2'))
                for row in result.get('rows', [])
            ]

        if spec.get('piece_type') == 'heatmap':
            self.assertCountEqual(simplify(data), simplify(expected))
        else:
            self.assertEqual(simplify(data), simplify(expected))
        return data

    # -------------------------------------------------------------------------
    # Access
    # -------------------------------------------------------------------------

    def test_who_uses_a_source(self):
        source = self.source(self.rows)
        key = source._get_key()
        for user, expected in ((self.reader, True), (self.author, True), (self.stranger, False)):
            with self.subTest(user=user.login):
                Piece = self.env['sapphire.piece'].with_user(user)
                self.assertEqual(key in [item['model'] for item in Piece.get_sources()], expected)
                self.assertEqual(bool(Piece.describe_model(key)), expected)
        board = self.board(reader_ids=[Command.set((self.reader | self.stranger).ids)])
        piece = self.piece(board, model=key)
        self.assertEqual(piece.with_user(self.reader).get_data()['total'], len(ROWS))
        self.assertEqual(piece.with_user(self.stranger).get_data(), {'status': 'no_access'})

    def test_employees_do_not_see_nor_change_sources(self):
        source = self.source(self.rows)
        records = source.with_user(self.reader)
        for field in ('query', 'code'):
            with self.subTest(field=field):
                with self.assertRaises(AccessError):
                    records.read([field])
                with self.assertRaises(AccessError):
                    records[field]
        with self.assertRaises(AccessError):
            records.create({'name': 'Mine', 'source_type': 'python', 'code': 'result = []'})
        with self.assertRaises(AccessError):
            records.write({'name': 'Mine'})
        with self.assertRaises(AccessError):
            records.write({'code': 'result = []'})

    def test_unavailable_sources(self):
        company = self.env['res.company'].create({'name': 'Sapphire other company'})
        other = self.source(self.rows)
        other.sudo().company_id = company
        archived = self.source(self.rows)
        archived.active = False
        for source in (other, archived):
            for user in (self.reader, self.author):
                with self.subTest(source=source.id, user=user.login):
                    self.assertEqual(self.read(source._get_key(), user=user), {'status': 'no_access'})
        for key in ('source:999999', 'source:abc'):
            with self.subTest(key=key):
                self.assertEqual(self.read(key)['status'], 'invalid')

    # -------------------------------------------------------------------------
    # Calculations
    # -------------------------------------------------------------------------

    def test_totals(self):
        for measure in ('__count', 'color:sum', 'color:avg', 'color:min', 'color:max'):
            for period in (None, 'month', 'year'):
                with self.subTest(measure=measure, period=period):
                    self.assert_same(period, measure=measure)

    def test_sorted_and_limited_groups(self):
        for sort in ('value', 'value_asc', 'group'):
            for limit in (0, 2):
                with self.subTest(sort=sort, limit=limit):
                    data = self.assert_same(piece_type='bar', groupby='function', measure='color:sum', sort=sort, limit=limit)
                    self.assertEqual(data['truncated'], 'first' if limit else False)
        self.assertIn('None', [row['label'] for row in self.assert_same(piece_type='bar', groupby='function')['rows']])

    def test_booleans(self):
        data = self.assert_same(piece_type='bar', groupby='employee')
        self.assertEqual([row['label'] for row in data['rows']], ['No', 'Yes'])

    def test_months(self):
        for period, limit in ((None, 0), ('year', 0), ('quarter', 0), (None, 3)):
            with self.subTest(period=period, limit=limit):
                self.assert_same(
                    period, piece_type='bar', groupby='create_date:month', sort='group', limit=limit, measure='color:sum',
                )
        data = self.assert_same('year', piece_type='bar', groupby='create_date:month', sort='group')
        self.assertEqual([row['value'] for row in data['rows']], [1, 0, 1, 1, 3])

    def test_weeks_start_as_in_the_language(self):
        # The last week of the year belongs to the next one in some languages
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET create_date = '2025-12-29 12:00:00' WHERE id = %s", [self.partners[0].id])
        self.env.invalidate_all()
        self.rows = self.rows.replace('datetime.date(2026, 1, 10)', 'datetime.date(2025, 12, 29)')
        for week_start in ('1', '7'):
            with self.subTest(week_start):
                self.env['res.lang']._lang_get('en_US').week_start = week_start
                for period in ('quarter', 'all'):
                    self.assert_same(period, groupby='create_date:week', sort='group', piece_type='line')

    def test_shares(self):
        for measure in ('__count', 'color:sum'):
            with self.subTest(measure=measure):
                self.assert_same(piece_type='donut', groupby='function', measure=measure, limit=2)

    def test_scatter_and_heatmap(self):
        self.assert_same(piece_type='scatter', groupby='function', measure='__count', measure2='color:sum')
        self.assert_same(piece_type='heatmap', groupby='function', groupby2='employee', measure='color:sum')

    def test_comparisons(self):
        for compare in ('previous', 'year'):
            for period in ('month', 'quarter', 'year'):
                with self.subTest('indicator', compare=compare, period=period):
                    data = self.assert_same(period, compare=compare, measure='color:sum')
                    self.assertIn('previous', data)
                with self.subTest('line', compare=compare, period=period):
                    self.assert_same(
                        period, piece_type='line', groupby='create_date:month', sort='group', compare=compare,
                    )

    def test_trends(self):
        for period in ('all', 'month', 'quarter', 'year', 'last_year', 'day'):
            for measure in ('__count', 'color:sum', 'color:avg'):
                with self.subTest(period=period, measure=measure):
                    self.assert_same(period, measure=measure)
        self.assertEqual(self.both('year')[1]['trend']['values'], [1, 0, 1, 1, 3])
        self.assertNotIn('trend', self.read(self.fixed._get_key(), 'year', date_field='none'))

    def test_trend_by_another_date(self):
        # The code chooses the rows by their first date, and the period has rows out of it by the second one
        source = self.source(
            "[{'due': day, 'amount': 1} for day in (datetime.date(2026, 5, 3), datetime.date(2026, 7, 3)) if date_from is None or day]",
        )
        data = self.read(source._get_key(), 'month', measure='amount:sum')
        self.assertEqual((data['status'], data['total'], data['trend']), ('ok', 2, False), data)

    def test_goal_by_month(self):
        for period in (None, 'month', 'quarter', 'year'):
            with self.subTest(period=period):
                self.assert_same(period, piece_type='goal', goal=10, goal_per='month')

    # -------------------------------------------------------------------------
    # Period
    # -------------------------------------------------------------------------

    def test_date_that_the_period_filters(self):
        source = self.source(
            "[{'first': datetime.date(2026, 5, 3), 'second': datetime.date(2025, 1, 1)},"
            " {'first': datetime.date(2025, 1, 1), 'second': datetime.date(2026, 5, 3)},"
            " {'first': datetime.date(2025, 1, 1), 'second': datetime.date(2026, 5, 4)}]",
        )
        key = source._get_key()
        self.assertEqual(self.read(key, 'month')['total'], 1)
        self.assertEqual(self.read(key, 'month', date_field='second')['total'], 2)
        data = self.read(key, 'month', date_field='none')
        self.assertEqual((data['total'], data['ignores_period']), (3, False))

    def test_source_without_dates(self):
        data = self.read(self.source("[{'name': 'a'}]")._get_key(), 'month')
        self.assertEqual((data['total'], data['ignores_period']), (1, True))

    def test_days_of_the_user(self):
        key = self.source(
            "[{'moment': datetime.datetime(2026, 5, 1, 6, 0)}, {'moment': datetime.datetime(2026, 6, 1, 5, 59)},"
            " {'moment': datetime.datetime(2026, 6, 1, 6, 0)}]",
        )._get_key()
        self.assertEqual(self.read(key, 'month')['total'], 2)
        data = self.read(key, piece_type='bar', groupby='moment:month', sort='group')
        self.assertEqual([row['key'] for row in data['rows']], ['2026-05-01', '2026-06-01'])
        self.assertEqual([row['value'] for row in data['rows']], [2, 1])

    # -------------------------------------------------------------------------
    # Filters
    # -------------------------------------------------------------------------

    def test_filters_of_the_board(self):
        source = self.source(self.rows)
        key = source._get_key()
        for board_filter, total in (
            ({'model': key, 'groupby': 'function', 'values': ['Miner']}, 3),
            ({'model': key, 'groupby': 'function', 'values': [False]}, 1),
            ({'model': key, 'groupby': 'create_date:month', 'values': ['2026-05-01']}, 3),
            ({'model': 'res.partner', 'groupby': 'create_date:month', 'values': ['2026-05-01 06:00:00']}, 3),
        ):
            with self.subTest(board_filter=board_filter):
                data = self.read(key, filters=[board_filter])
                self.assertEqual((data['total'], data['ignored']), (total, []), data)
        data = self.read(key, filters=[{'model': 'res.partner', 'groupby': 'employee', 'values': [True]}])
        self.assertEqual((data['total'], data['ignored']), (len(ROWS), [0]))

    def test_filter_by_a_link(self):
        costa_rica, panama = self.env.ref('base.cr'), self.env.ref('base.pa')
        key = self.source(
            f"[{{'country_id': {costa_rica.id}}}, {{'country_id': {costa_rica.id}}},"
            f" {{'country_id': {panama.id}}}, {{'country_id': None}}]",
        )._get_key()
        for values, total in (([costa_rica.id], 2), ([panama.id], 1), ([False], 1), ([costa_rica.id, False], 3)):
            with self.subTest(values=values):
                data = self.read(key, filters=[{'model': 'res.partner', 'groupby': 'country_id', 'values': values}])
                self.assertEqual((data['total'], data['ignored']), (total, []))

    def test_click_in_a_source_filters_contacts(self):
        key = self.source(self.rows)._get_key()
        domain = str([('id', 'in', self.partners.ids)])
        month = {'model': key, 'groupby': 'create_date:month', 'values': ['2026-05-01']}
        data = self.read('res.partner', filters=[month], domain=domain)
        self.assertEqual((data['total'], data['ignored']), (3, []), data)
        text = {'model': key, 'groupby': 'function', 'values': ['Miner']}
        data = self.read('res.partner', filters=[text], domain=domain)
        self.assertEqual((data['total'], data['ignored']), (len(ROWS), [0]), data)

    # -------------------------------------------------------------------------
    # Pieces of a source
    # -------------------------------------------------------------------------

    def test_source_in_use_is_not_deleted(self):
        source = self.source(self.rows)
        piece = self.piece(self.board(), model=source._get_key())
        with self.assertRaisesRegex(UserError, "Board of sources"):
            source.unlink()
        self.assertTrue(source.exists())
        piece.unlink()
        source.unlink()
        self.assertFalse(source.exists())

    def test_pieces_that_a_source_cannot_have(self):
        key = self.source(self.rows)._get_key()
        board = self.board()
        for values in (
            {'domain': "[('color', '>', 1)]"},
            {'piece_type': 'map', 'groupby': 'function'},
        ):
            with self.subTest(values=values):
                with self.assertRaises(ValidationError):
                    self.piece(board, model=key, **values)
                self.assertEqual(self.read(key, **values)['status'], 'invalid')


@tagged('post_install', '-at_install')
class TestSharedTotals(SourcePiecesCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.author.group_ids += cls.env.ref('base.group_system')

    def setUp(self):
        super().setUp()
        self.shared = self.board(
            reader_ids=[Command.link(self.reader.id)], editor_ids=[Command.link(self.editor.id)],
        )
        self.total = self.env['ir.cron'].with_user(self.author).search_count([])
        self.assertTrue(self.total)

    def shared_piece(self, **values):
        return self.piece(self.shared, model='ir.cron', shares_total=True, **values)

    def as_user(self, piece, user):
        self.env.invalidate_all()
        return piece.with_user(user)

    def test_reader_sees_the_total_of_the_author(self):
        piece = self.shared_piece()
        self.assertEqual(piece.sudo().total_user_id, self.author)
        data = self.as_user(piece, self.reader).get_data()
        self.assertEqual((data['status'], data['total']), ('ok', self.total), data)
        self.assertNotIn('domain', data)
        # The days of the records are not the total that the author shares
        self.env.cr.execute("UPDATE ir_cron SET create_date = '2026-03-05 12:00:00'")
        self.env.invalidate_all()
        self.assertTrue(self.read('ir.cron')['trend'], "Its author reads it from the records")
        for user in (self.reader, self.author):
            data = self.as_user(piece, user).get_data({'period': {'id': 'all'}, 'filters': [], 'trend': True})
            self.assertEqual(data['total'], self.total)
            self.assertNotIn('trend', data)
        preview = self.env['sapphire.piece'].with_user(self.reader).preview_data({'model': 'ir.cron'})
        self.assertEqual(preview, {'status': 'no_access'})

    def test_employees_cannot_share_a_total(self):
        with self.assertRaises(AccessError):
            self.piece(self.shared, user=self.editor, model='res.partner', shares_total=True)
        piece = self.piece(self.shared, user=self.editor, model='res.partner', total_user_id=self.author.id)
        self.assertFalse(piece.sudo().total_user_id)
        with self.assertRaises(AccessError):
            self.as_user(piece, self.editor).write({'shares_total': True})
        self.as_user(piece, self.editor).write({'total_user_id': self.author.id})
        self.assertFalse(piece.sudo().total_user_id)
        self.assertFalse(piece.sudo().shares_total)

    def test_changes_of_an_editor(self):
        for values in ({'domain': "[('id', '=', 1)]"}, {'measure': 'interval_number:sum'}, {'date_field': 'nextcall'}):
            with self.subTest(values=values):
                piece = self.shared_piece()
                self.as_user(piece, self.editor).write(values)
                self.assertFalse(piece.sudo().shares_total)
                self.assertFalse(piece.sudo().total_user_id)
        piece = self.shared_piece()
        self.as_user(piece, self.editor).write({'name': 'Other name', 'options': {'color': 1}, 'measure': '__count'})
        self.assertTrue(piece.sudo().shares_total)
        self.assertEqual(piece.sudo().total_user_id, self.author)

    def test_filters_and_custom_period_are_not_applied(self):
        piece = self.as_user(self.shared_piece(), self.reader)
        filters = [{'model': 'ir.cron', 'groupby': 'active', 'values': [False]}]
        data = piece.get_data({'period': {'id': 'all'}, 'filters': filters})
        self.assertEqual((data['total'], data['ignored']), (self.total, [0]), data)
        custom = {'id': 'custom', 'start': '1990-01-01', 'stop': '1990-01-02'}
        data = piece.get_data({'period': custom, 'filters': []})
        self.assertEqual((data['total'], data['ignores_period']), (self.total, True), data)

    def test_only_a_total(self):
        with self.assertRaises(ValidationError):
            self.shared_piece(piece_type='bar', groupby='active')
        with self.assertRaises(ValidationError):
            self.shared_piece(groupby='active')

    def test_copy_of_the_board(self):
        self.shared_piece()
        copy = self.shared.copy()
        self.assertFalse(copy.piece_ids.shares_total)
        self.assertFalse(copy.piece_ids.sudo().total_user_id)

    def test_author_without_the_group_or_archived(self):
        piece = self.shared_piece()
        self.author.group_ids -= self.env.ref(AUTHOR)
        self.assertFalse(self.author.has_group(AUTHOR))
        self.assertEqual(self.as_user(piece, self.reader).get_data(), {'status': 'no_access'})
        self.author.group_ids += self.env.ref(AUTHOR)
        self.assertEqual(self.as_user(piece, self.reader).get_data()['status'], 'ok')
        self.author.active = False
        self.assertEqual(self.as_user(piece, self.reader).get_data(), {'status': 'no_access'})
