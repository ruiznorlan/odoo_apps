# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import EmeraldReportsCommon


@tagged('post_install', '-at_install')
class TestController(HttpCase, EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.create_report(detail=(15, [cls.element('name', 'field', field='name')]))
        cls.report.name = "Año / ₡"
        cls.url = f'/emerald_reports/{cls.report.id}/pdf'

    def test_download(self):
        self.authenticate('emerald_user', 'emerald_user')
        response = self.url_open(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'], 'application/pdf')
        self.assertIn('attachment', response.headers['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'%PDF'))

    def test_other_formats(self):
        self.authenticate('emerald_user', 'emerald_user')
        for file_format, mimetype, start in (
            ('xlsx', 'spreadsheetml', b'PK'), ('xlsx_data', 'spreadsheetml', b'PK'), ('csv', 'text/csv', b'\xef\xbb\xbf'),
            ('docx', 'wordprocessingml', b'PK'), ('html', 'text/html', b'<!DOCTYPE'),
        ):
            with self.subTest(file_format=file_format):
                response = self.url_open(f'/emerald_reports/{self.report.id}/{file_format}')
                self.assertEqual(response.status_code, 200)
                self.assertIn(mimetype, response.headers['Content-Type'])
                self.assertIn('attachment', response.headers['Content-Disposition'])
                self.assertTrue(response.content.startswith(start))
        self.assertEqual(self.url_open(f'/emerald_reports/{self.report.id}/exe').status_code, 404)

    def test_login_is_required(self):
        response = self.url_open(self.url, allow_redirects=False)
        self.assertNotEqual(response.status_code, 200)

    @mute_logger('odoo.addons.emerald_reports.controllers.main', 'odoo.http')
    def test_errors(self):
        self.authenticate('emerald_internal', 'emerald_internal')
        response = self.url_open(self.url)
        self.assertEqual(response.status_code, 500)
        self.assertIn('odoo.exceptions.AccessError', response.text)

        self.authenticate('emerald_user', 'emerald_user')
        self.assertEqual(self.url_open('/emerald_reports/999999999/pdf').status_code, 404)

    @mute_logger('odoo.addons.emerald_reports.controllers.main', 'odoo.http')
    def test_company_of_another_user(self):
        company = self.env['res.company'].create({'name': "Not allowed"})
        self.authenticate('emerald_user', 'emerald_user')
        response = self.url_open(f'{self.url}?company_ids={company.id}')
        self.assertEqual(response.status_code, 500)
        self.assertIn('odoo.exceptions.AccessError', response.text)
