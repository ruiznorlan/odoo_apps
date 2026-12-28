# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import EmeraldReportsCommon


@tagged('post_install', '-at_install')
class TestTranslations(EmeraldReportsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ('fr_FR', 'es_CR'):
            cls.env['res.lang']._activate_lang(code)
        cls.partner = cls.env['res.partner'].create({'name': "Ana"})
        cls.report = cls.create_report(
            page_header=(12, [cls.element('title', text="Customer")]),
            detail=(12, [cls.element('name', text="Name: {name}")]),
            report_footer=(100, [
                cls.element('chart', 'chart', width=200, height=80, title="Customer", category={'field': 'name'}, value={'field': 'id', 'operation': 'count'}),
            ]),
        )
        cls.report.definition = {
            **cls.report.definition,
            'parameters': [{'name': 'city', 'type': 'text', 'label': "City", 'options': [{'value': 'a', 'label': "Any"}]}],
            'alerts': [{'name': "Found", 'condition': "true", 'message': "See {name}"}],
        }

    def translate(self, **translations):
        self.report.definition = {**self.report.definition, 'translations': translations}

    def get_page(self, lang):
        return self.report.with_context(lang=lang).get_page(record_ids=self.partner.ids)

    def test_texts(self):
        self.translate(fr_FR={
            "Customer": "Client", "Name: {name}": "{name} (nom)", "City": "Ville", "Any": "Toutes", "Found": "Trouvé", "See {name}": "Voir {name}",
        })
        texts = self.texts(self.get_page('fr_FR'))
        self.assertIn("Client", texts)
        self.assertIn("Ana (nom)", texts)
        self.assertIn("Customer", self.texts(self.get_page('en_US')))
        # The title of the chart too, that has the same text
        html = self.report.with_context(lang='fr_FR')._prepare_run(record_ids=self.partner.ids)
        self.assertEqual([alert['message'] for alert in html.get_alerts()], ["Voir Ana"])
        self.assertEqual(html.definition['sections'][3]['elements'][0]['title'], "Client")
        parameter = self.report.with_context(lang='fr_FR').get_parameters()[0]
        self.assertEqual((parameter['label'], parameter['options'][0]['label']), ("Ville", "Toutes"))
        # What is stored does not change
        self.assertEqual(self.report.definition['sections'][1]['elements'][0]['text'], "Customer")

    def test_other_country(self):
        self.translate(es_ES={"Customer": "Cliente"})
        self.assertIn("Cliente", self.texts(self.get_page('es_CR')))
        self.assertIn("Customer", self.texts(self.get_page('fr_FR')))
        self.translate(es_ES={"Customer": "Cliente"}, es_CR={"Customer": "Comprador"})
        self.assertIn("Comprador", self.texts(self.get_page('es_CR')))

    def test_original_language(self):
        """ The texts are already in the language of whoever wrote them, although there are others for another country. """
        self.report.definition = {**self.report.definition, 'lang': 'es_CR'}
        self.translate(es_ES={"Customer": "Cliente"})
        self.assertIn("Customer", self.texts(self.get_page('es_CR')))

    def test_unknown_original_language(self):
        """ The reports of previous versions do not tell their language: it is not the one of whoever opens them. """
        definition = {**self.report.definition, 'translations': {'es_CR': {"Customer": "Cliente"}}}
        del definition['lang']
        self.report.with_context(lang='es_CR').definition = definition
        self.assertFalse(self.report.definition['lang'])
        self.env['res.lang']._activate_lang('es_ES')
        self.assertIn("Cliente", self.texts(self.get_page('es_ES')))
        self.assertEqual(self.report.copy({'definition': {**definition, 'translations': {}}}).definition['lang'], 'en_US')

    def test_codes_of_the_languages(self):
        self.translate(**{'sr@latin': {"Customer": "Kupac"}, 'sr@Cyrl': {"Customer": "Купац"}})
        self.assertEqual(set(self.report.definition['translations']), {'sr@latin', 'sr@Cyrl'})
        self.assertEqual(self.report.definition['lang'], 'en_US')

    def test_subreport(self):
        child = self.create_report(detail=(12, [self.element('t', text="Inside")]))
        child.definition = {**child.definition, 'translations': {'fr_FR': {"Inside": "Dedans"}}}
        self.report.definition = self.definition(detail=(20, [
            self.element('sub', 'subreport', width=200, report_id=child.id, links=[{'target': 'id', 'value': 'id'}]),
        ]))
        self.assertIn("Dedans", self.texts(self.get_page('fr_FR')))

    def test_clean(self):
        self.translate(fr_FR={"Customer": "Client", "Gone": "Parti", "City": "  "}, es_CR={"Gone": "Ido"})
        self.assertEqual(self.report.definition['translations'], {'fr_FR': {"Customer": "Client"}})

    def test_not_valid(self):
        for translations in (
            [], {'../x': {}}, {'fr_FR': []}, {'fr_FR': {"Customer": 1}}, {'fr_FR': {"Customer": "x" * 201}},
            # Neither a field nor a special one that the original does not have
            {'fr_FR': {"Name: {name}": "{email}"}}, {'fr_FR': {"Customer": "{:page_number}"}},
        ):
            with self.subTest(translations=str(translations)[:60]), self.assertRaises(ValidationError):
                self.report.definition = {**self.report.definition, 'translations': translations}

    def test_transfer(self):
        self.translate(fr_FR={"Customer": "Client"})
        data = json.loads(json.dumps(self.report._export_reports()))
        self.assertEqual(self.env['emerald.report']._import_reports(data).definition['translations'], {'fr_FR': {"Customer": "Client"}})
