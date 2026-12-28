# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

AUTHOR = 'sapphire_boards.sapphire_boards_group_author'


@tagged('post_install', '-at_install')
class TestSourcesPython(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.author = new_test_user(cls.env, login='sapphire_author', groups=AUTHOR)
        cls.reader = new_test_user(cls.env, login='sapphire_reader', groups='base.group_user')
        cls.system = new_test_user(cls.env, login='sapphire_system', groups='base.group_system')
        cls.partners = cls.env['res.partner'].create([
            {'name': f'Sapphire {index}', 'color': color} for index, color in enumerate((3, 4, 5), 1)
        ])

    def setUp(self):
        super().setUp()
        # The code runs in another cursor, that has to see the data of the test
        self.enterContext(self.registry_test_mode())

    def source(self, code, **values):
        return self.env['sapphire.source'].with_user(self.author).create({
            'name': 'Python source', 'source_type': 'python', 'code': code,
            'reader_ids': [Command.set((self.reader | self.system).ids)], **values,
        })

    def read(self, source, user=None, **spec):
        Piece = self.env['sapphire.piece'].with_user(user or self.author)
        return Piece.preview_data({'model': source._get_key(), **spec})

    def test_search(self):
        source = self.source(
            f"partners = env['res.partner'].search([('id', 'in', {self.partners.ids})], order='id')\n"
            "result = [{'name': partner.name, 'color': partner.color} for partner in partners]",
        )
        source.action_test()
        self.assertEqual(source.column_ids.mapped('column_type'), ['char', 'integer'])
        for user in (self.author, self.reader):
            with self.subTest(user=user.login):
                _columns, rows = source.with_user(user)._run()
                self.assertEqual(rows, [[partner.name, partner.color] for partner in self.partners])
                self.assertEqual(self.read(source, user=user)['total'], 3)
                self.assertEqual(self.read(source, user=user, measure='color:sum')['total'], 12)

    def test_access_rights_of_who_looks(self):
        source = self.source("result = [{'name': cron.cron_name} for cron in env['ir.cron'].search([])]")
        self.assertEqual(self.read(source, user=self.reader), {'status': 'no_access'})
        data = self.read(source, user=self.system)
        self.assertEqual(data['status'], 'ok', data)
        self.assertEqual(data['total'], self.env['ir.cron'].with_user(self.system).search_count([]))

    def test_record_rules_of_who_looks(self):
        boards = self.env['sapphire.board'].create([
            {'name': 'Of the reader', 'owner_id': self.reader.id},
            {'name': 'Of the author', 'owner_id': self.author.id},
        ])
        source = self.source(
            f"result = [{{'n': len(env['sapphire.board'].search([('id', 'in', {boards.ids})]))}}]",
        )
        for user, expected in ((self.reader, 1), (self.author, 1), (self.env.ref('base.user_admin'), 2)):
            with self.subTest(user=user.login):
                source.sudo().reader_ids += user
                self.assertEqual(source.with_user(user)._run()[1], [[expected]])

    def test_user_without_other_rights(self):
        """ The user of the environment would give access to everything that is reached from it. """
        source = self.source(
            "user = env['res.users'].browse(user_id)\n"
            "result = [{'login': user.login, 'crons': len(env['ir.cron'].browse(1).mapped('cron_name'))}]",
        )
        self.assertEqual(self.read(source, user=self.reader), {'status': 'no_access'})
        source.code = "result = [{'login': env['res.users'].browse(user_id).login, 'company': env.company.name}]"
        self.assertEqual(source.with_user(self.reader)._run()[1], [['sapphire_reader', self.reader.company_id.name]])

    def test_refused_when_saved(self):
        source = self.source("result = []")
        for code in (
            "env.cr.execute('SELECT 1')",
            "result = env['res.partner'].sudo().search([])",
            f"env['res.partner'].with_user({self.system.id})",
            "env(su=True)",
            "e = env",
            "record = env['res.partner']\nrecord.env",
            "env['res.partner']._cr",
            "record = env['res.partner']\nrecord._name",
            "().__class__",
            "result = [{'a': env.user.login}]",
            "result = [{'a': '{0.env.cr}'.format(env['res.partner'])}]",
            "result = [{'a': '{p.env.cr}'.format_map({'p': env['res.partner']})}]",
        ):
            with self.subTest(code=code):
                with self.assertRaises(UserError):
                    self.source(code)
                with self.assertRaises(UserError):
                    source.code = code

    def test_no_other_code_is_run(self):
        """ The code of a server action has the whole environment, without the check of the sources. """
        inner = "env(su=True)['ir.cron'].search([])"
        model = self.env['ir.model']._get('res.partner')
        values = {'name': 'a', 'model_id': model.id, 'state': 'code', 'code': inner}
        for code in (
            f"env['ir.actions.server'].new({values}).run()",
            f"action = env['ir.actions.server'].new({values})",
            "env['ir.actions.server'].browse(1).run()",
            "run = env['ir.actions.server'].browse(1).run",
            "env['ir.cron'].browse(1).method_direct_trigger()",
            "env['ir.cron'].browse(1).ir_actions_server_id.run()",
            "[action.run() for action in env['ir.actions.server'].search([])]",
            "env['res.partner'].check_access('read')",
            "match env['res.partner']:\n    case object(env=found):\n        pass",
        ):
            with self.subTest(code=code), self.assertRaises(UserError):
                self.source(f"{code}\nresult = []")

    def test_ambiguous_methods_of_the_records(self):
        """ Some of them open a connection that writes, as the one of iap.account. """
        calls = []
        self.startPatcher(patch.object(self.registry['res.partner'], 'get', lambda self, *args: calls.append(args), create=True))
        for code in (
            "env['res.partner'].get('a')",
            "call = env['res.partner'].get\ncall('a')",
            "list(map(lambda record: record.get('a'), env['res.partner'].search([], limit=1)))",
            "f\"{env['res.partner'].get('a')}\"",
            "sapphire_get_attribute = lambda value, name: None\nenv['res.partner'].get('a')",
            "ſapphire_get_attribute = lambda value, name: None\nenv['res.partner'].get('a')",
            "sapphire_get_attribute(env['res.partner'], 'env')",
            "match env['res.partner']:\n    case object(get=call):\n        call('a')",
        ):
            with self.subTest(code=code), self.assertRaises(UserError):
                self.source(f"{code}\nresult = []")._run()
        self.assertFalse(calls)

    def test_fields_and_reading_methods(self):
        """ What a source needs is not refused, also if a method of some model has the same name. """
        source = self.source(
            f"partners = env['res.partner'].with_context(active_test=False).search([('id', 'in', {self.partners.ids})])\n"
            "colors = {}\n"
            "for partner in partners.filtered('color').sorted('name'):\n"
            "    colors.setdefault(partner.color, []).append(partner.ref or partner.name.upper())\n"
            "rows = partners.read(['name'])\n"
            "colors.update({colors.get('no', 9): [str(len(rows)), str(partners[0].create_date.year)]})\n"
            "groups = env['res.partner'].formatted_read_group([('id', 'in', partners.ids)], ['color'], ['__count'])\n"
            "result = [{'color': color, 'names': ', '.join(names), 'groups': len(groups)} for color, names in colors.items()]",
        )
        rows = source._run()[1]
        self.assertEqual(rows[0], [3, 'SAPPHIRE 1', 3])
        self.assertEqual(len(rows), 4)

    def test_refused_when_run(self):
        for code in (
            "import os\nresult = []",
            "result = [{'a': open('/etc/passwd').read()}]",
            "result = [{'a': __import__('os').getcwd()}]",
        ):
            with self.subTest(code=code):
                # Some are already refused when they are saved
                with self.assertRaises(UserError):
                    self.source(code)._run()

    def test_cannot_write(self):
        partner = self.partners[0]
        total = self.env['res.partner'].search_count([])
        for code in (
            "env['res.partner'].create({'name': 'Sapphire written'})",
            f"env['res.partner'].browse({partner.id}).write({{'name': 'Sapphire written'}})",
            f"env['res.partner'].browse({partner.id}).name = 'Sapphire written'",
            f"env['res.partner'].browse({partner.id}).unlink()",
            # These are not refused when they are saved, but when they run
            f"env['res.partner'].browse({partner.id}).copy()",
            f"env['res.partner'].browse({partner.id}).update({{'name': 'Sapphire written'}})\nenv['res.partner'].search([('name', '=', 'a')])",
        ):
            with self.subTest(code=code):
                with mute_logger('odoo.sql_db'), self.assertRaises(UserError):
                    self.source(f"{code}\nresult = []")._run()
                self.env.invalidate_all()
                self.assertTrue(partner.exists())
                self.assertEqual(partner.name, 'Sapphire 1')
                self.assertEqual(self.env['res.partner'].search_count([]), total)

    def test_invalid_result(self):
        for code, detail in (
            ("a = 1", 'must be a list'),
            ("result = 5", 'must be a list'),
            ("result = [1, 2]", 'must be a list'),
            ("result = [{1: 2}]", 'must be texts'),
            ("result = [{'a': 1 / 0}]", 'division by zero'),
        ):
            with self.subTest(code=code):
                source = self.source(code)
                data = self.read(source)
                self.assertEqual(data['status'], 'invalid')
                self.assertIn(detail, data['message'])
                data = self.read(source, user=self.reader)
                self.assertEqual(data['status'], 'invalid')
                self.assertIn("Ask its author", data['message'])
                self.assertNotIn(detail, data['message'])

    def test_values_of_the_code(self):
        source = self.source(
            "result = [{'from': date_from, 'until': date_until, 'partners': filters['filter_partner_id'],"
            " 'missing': filters['filter_other'], 'companies': company_ids, 'user': user_id}]",
        )
        _columns, rows = source.with_user(self.reader)._run(
            date(2026, 5, 1), date(2026, 6, 1), {'filter_partner_id': self.partners.ids},
        )
        self.assertEqual(rows, [[
            date(2026, 5, 1), date(2026, 6, 1), ', '.join(map(str, self.partners.ids)), None,
            str(self.reader.company_id.id), self.reader.id,
        ]])
        _columns, rows = source._run()
        self.assertEqual(rows, [[None, None, None, None, str(self.author.company_id.id), self.author.id]])
