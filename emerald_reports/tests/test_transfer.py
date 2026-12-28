# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import json
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged
from odoo.tools import BinaryBytes

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.models import emerald_report_transfer

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')


@tagged('post_install', '-at_install')
class TestTransfer(HttpCase, EmeraldReportsCommon):

    def setUp(self):
        super().setUp()
        self.subreport = self.create_report(detail=(12, [self.element('n', 'field', field='city')]))
        self.report = self.create_report(detail=(80, [
            self.element('image', 'image', source='file', attachment_id=None),
            self.element('sub', 'subreport', y=30, report_id=self.subreport.id, links=[{'target': 'id', 'value': 'id'}]),
        ]))
        self.subreport.name = "Cities"
        self.report.write({'name': "Main", 'description': "What it is"})
        attachment = self.env['ir.attachment'].create({
            'name': "logo", 'raw': BinaryBytes(PNG), 'res_model': 'emerald.report', 'res_id': self.report.id,
        })
        definition = self.report.definition
        definition['sections'][2]['elements'][0]['attachment_id'] = attachment.id
        self.report.definition = {**definition, 'parameters': [
            {'name': 'country', 'type': 'record', 'model': 'res.country', 'default': self.env.ref('base.cr').id},
        ]}
        self.Report = self.env['emerald.report'].with_user(self.designer)

    def export(self):
        return json.loads(json.dumps(self.report.with_user(self.designer)._export_reports()))

    def test_export_and_import(self):
        data = self.export()
        self.assertEqual([report['name'] for report in data['reports']], ["Cities", "Main"])
        subreport, report = reports = self.Report._import_reports(data)
        self.assertFalse(reports & (self.report | self.subreport))
        self.assertEqual((report.name, report.description, report.model), ("Main", "What it is", 'res.partner'))
        image, element = report.definition['sections'][2]['elements']
        self.assertEqual(element['report_id'], subreport.id)
        attachment = self.env['ir.attachment'].browse(image['attachment_id'])
        self.assertEqual((attachment.res_id, attachment.raw.content), (report.id, PNG))
        # The records are other ones in another database
        self.assertIsNone(report.definition['parameters'][0]['default'])
        self.assertTrue(report.get_page()['images'])

    def test_deleted_subreport(self):
        self.subreport.unlink()
        [report] = self.Report._import_reports(self.export())
        element = report.definition['sections'][2]['elements'][1]
        self.assertEqual((element['report_id'], element['links']), (None, []))

    def test_too_many_reports(self):
        with (
            patch.object(emerald_report_transfer, 'MAX_REPORTS', 1),
            self.assertRaisesRegex(UserError, "more than 1 reports"),
        ):
            self.export()

    def test_wizard(self):
        def run(content):
            return self.env['emerald.report.import'].with_user(self.designer).create({'file': BinaryBytes(content)}).action_import()

        action = run(json.dumps(self.export()).encode())
        self.assertEqual(len(self.Report.search(action['domain'])), 2)
        for content in (b'\xff\xfe', b'{', b'[' * 100000):
            with self.subTest(content=content[:5]), self.assertRaisesRegex(UserError, "not a file with reports"):
                run(content)

    def test_damaged_files(self):
        def change(**values):
            data = self.export()
            data['reports'][1].update(values)
            return data

        data = self.export()
        for damaged in (
            [], {}, {**data, 'format': "other"}, {**data, 'reports': []}, {**data, 'reports': [1]}, {**data, 'images': {}},
            {**data, 'reports': data['reports'][1:]}, {**data, 'images': {key: "%" for key in data['images']}},
            change(name=1), change(source_type="other"), change(id=[], model={}), change(definition=None),
        ):
            with self.subTest(damaged=str(damaged)[:60]), self.assertRaises(UserError):
                self.Report._import_reports(damaged)
        with self.assertRaisesRegex(UserError, "newer version"):
            self.Report._import_reports({**data, 'version': 2})
        with self.assertRaisesRegex(UserError, "no.such.model"):
            self.Report._import_reports(change(model='no.such.model'))
        svg = base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>').decode()
        with self.assertRaisesRegex(UserError, "image of the file is not valid"):
            self.Report._import_reports({**data, 'images': {key: svg for key in data['images']}})

    def test_access(self):
        data = self.export()
        for user in (self.report_user, self.internal_user):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError):
                    self.report.with_user(user)._export_reports()
                with self.assertRaises(AccessError):
                    self.Report.with_user(user)._import_reports(data)

    def test_download(self):
        self.authenticate('emerald_designer', 'emerald_designer')
        response = self.url_open(f'/emerald_reports/export?report_ids={self.report.id}')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Main.json', response.headers['Content-Disposition'])
        self.assertEqual(response.json(), self.export())
        self.assertEqual(self.url_open('/emerald_reports/export?report_ids=').status_code, 404)
        self.authenticate('emerald_user', 'emerald_user')
        self.assertEqual(self.url_open(f'/emerald_reports/export?report_ids={self.report.id}').status_code, 403)
