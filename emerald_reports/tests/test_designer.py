# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from .common import EmeraldReportsCommon


@tagged('post_install', '-at_install')
class TestDesigner(HttpCase, EmeraldReportsCommon):

    def test_designer_tour(self):
        self.env['res.partner'].create({'name': "AAA Emerald Customer"})
        self.start_tour('/odoo/emerald-reports', 'emerald_reports_designer', login='emerald_designer')
        report = self.env['emerald.report'].search([('name', '=', "Tour Report")])
        sections = {section['type']: section for section in report.definition['sections']}
        self.assertEqual(
            [element.get('field') for element in sections['detail']['elements']], ['name', 'country_id.code'],
        )
        # Each field got its title above
        self.assertEqual(len(sections['page_header']['elements']), 2)
        self.assertEqual(
            [element['x'] for element in sections['detail']['elements']],
            [element['x'] for element in sections['page_header']['elements']],
        )
        self.assertEqual([element['text'] for element in sections['report_footer']['elements']], ["The end"])
        self.assertTrue(sections['report_footer']['elements'][0]['style']['bold'])

    def test_preview_error_tour(self):
        report = self.create_report(detail=(1500, []))
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_preview_error', login='emerald_designer',
        )
        self.assertEqual(report.definition['sections'][2]['height'], 1500)

    def test_groups_tour(self):
        country = self.env.ref('base.cr')
        self.env['res.partner'].create([
            {'name': "AAA Emerald Customer", 'country_id': country.id},
            {'name': "BBB Emerald Customer", 'country_id': country.id},
        ])
        report = self.create_report(detail=(20, [
            {'id': 'name', 'type': 'field', 'field': 'name', 'x': 30, 'y': 2, 'width': 150, 'height': 14},
        ]))
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_groups', login='emerald_designer',
        )
        definition = report.definition
        self.assertEqual(
            [(group['field'], group['interval'], group['repeat_header']) for group in definition['groups']],
            [('create_date', 'year', False), ('country_id', None, True)],
        )
        self.assertEqual(definition['data']['order'], [{'field': 'name', 'direction': 'desc'}])
        sections = {(section['type'], section.get('group')): section for section in definition['sections']}
        self.assertTrue(sections['detail', None]['hidden'])
        for key in (('group_footer', 'group_1'), ('group_footer', 'group_2'), ('report_footer', None)):
            [summary] = sections[key]['elements']
            self.assertEqual(
                (summary['type'], summary['field'], summary['operation'], summary['x']),
                ('summary', 'name', 'count', 30),
            )

    def test_editing_tour(self):
        def element(element_id, x, width, **values):
            return self.element(element_id, 'text' if 'text' in values else 'field', x=x, width=width, y=2, **values)

        report = self.create_report(
            page_header=(20, [element('title_a', 0, 100, text="Title A"), element('title_b', 150, 100, text="Title B")]),
            detail=(20, [
                element('a', 0, 100, field='name'), element('b', 150, 100, field='email'), element('c', 400, 60, field='ref'),
            ]),
            report_footer=(40, []),
        )
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_editing', login='emerald_designer',
        )
        elements = {
            element['id']: {**element, 'section': section['type']}
            for section in report.definition['sections'] for element in section['elements']
        }
        self.assertEqual(set(elements), {'title_a', 'title_b', 'a', 'b', 'c'})
        self.assertEqual({key: elements[key]['x'] for key in ('title_a', 'a', 'title_b', 'b')}, {
            'title_a': 2.83, 'a': 2.83, 'title_b': 201.42, 'b': 201.42,
        })
        self.assertEqual({key: element['style']['bold'] for key, element in elements.items()}, {
            'title_a': False, 'title_b': True, 'a': True, 'b': True, 'c': True,
        })
        self.assertEqual(elements['title_b']['text'], "Title B")
        self.assertEqual(elements['c']['section'], 'report_footer')

    def test_objects_tour(self):
        self.env['res.partner'].create({'name': "AAA Emerald Customer", 'color': 7})
        report = self.create_report(
            report_header=(30, [self.element('title', text="Title")]),
            detail=(20, [
                self.element('text', text="Dear", width=300), self.element('color', 'field', field='color', x=350),
            ]),
            page_footer=(80, []),
        )
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_objects', login='emerald_designer',
        )
        sections = {section['type']: section['elements'] for section in report.definition['sections']}
        text, color = sections['detail']
        self.assertEqual(text['text'], "Dear:{name}{:page_number}")
        self.assertEqual(text['style']['border_width'], 1)
        self.assertEqual(color['format'], {'decimals': 2, 'zero_blank': True})
        self.assertEqual([element['type'] for element in sections['report_header']], ['text', 'box'])
        self.assertEqual([element['source'] for element in sections['page_footer']], ['company_logo'])

    def test_columns_tour(self):
        def element(element_id, x, y=0, **values):
            return self.element(element_id, 'text' if 'text' in values else 'field', x=x, y=y, **values)

        report = self.create_report(
            report_header=(20, [element('heading', 0, text="Heading")]),
            page_header=(20, [
                element(f'title_{key}', x, text=key) for key, x in (('a', 0), ('b', 50), ('c', 150), ('d', 420))
            ]),
            detail=(60, [
                element('a', 0, field='name'), element('stacked', 0, 40, field='ref'),
                element('b', 50, 15, field='email'), element('c', 150, field='phone'), element('d', 420, field='city'),
            ]),
        )
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_columns', login='emerald_designer',
        )
        positions = {
            element['id']: element['x'] for section in report.definition['sections'] for element in section['elements']
        }
        columns = {'a': 0, 'b': 140, 'c': 280, 'd': 420}
        self.assertEqual(positions, {
            'heading': 0, 'stacked': 2.83, **columns, **{f'title_{key}': x for key, x in columns.items()},
        })

    def test_formulas_tour(self):
        self.env['res.partner'].create([
            {'name': f"Emerald {color}", 'ref': "formula", 'color': color} for color in (1, 2, 7)
        ])
        report = self.create_report(detail=(20, []), page_header=(20, []))
        report.definition = {**report.definition, 'data': {'domain': "[('ref', '=', 'formula')]", 'order': []}}
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_formulas', login='emerald_designer',
        )
        self.assertEqual(report.definition['formulas'], [{'name': 'double', 'text': '{color} * 2'}])
        [detail] = [section for section in report.definition['sections'] if section['type'] == 'detail']
        [element] = detail['elements']
        self.assertEqual(element['field'], '@double')
        self.assertEqual(element['conditions'], {
            'color': 'If {@double} > 10 Then "#C00000"', 'bold': 'If {@double} > 10 Then true', 'hidden': '{color} = 1',
        })
        self.assertEqual(self.texts(report.get_page()), ["Ano_doble", "4", "14"])

    def test_parameters_tour(self):
        countries = self.env.ref('base.pa'), self.env.ref('base.cr'), self.env.ref('base.cr')
        self.env['res.partner'].create([
            {'name': f"Emerald {color}", 'ref': "parameter", 'color': color, 'city': f"City {color}", 'country_id': country.id}
            for color, country in zip((1, 2, 7), countries, strict=True)
        ])
        report = self.create_report()
        report.definition = self.grouped_definition([{'field': 'city'}], {
            'report_header': (20, []), 'page_header': (20, []), ('group_header', 'g1'): (15, [self.element('g', 'special', special='group_name')]),
            'detail': (20, [self.element('n', 'field', field='name'), self.element('c', 'field', field='color', x=150)]),
        }, domain="[('ref', '=', 'parameter')]")
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer',
            'emerald_reports_parameters', login='emerald_designer',
        )
        definition = report.definition
        country, title = definition['parameters']
        self.assertEqual((country['name'], country['type'], country['model'], country['multiple']), ('country', 'record', 'res.country', True))
        self.assertEqual((title['name'], title['label'], title['required']), ('title', "Título del reporte", True))
        self.assertEqual(definition['data']['rules'], [{'field': 'country_id', 'operator': '=', 'parameter': 'country'}])
        self.assertEqual(definition['sections'][0]['elements'][0]['field'], '?title')
        [group] = definition['groups']
        self.assertEqual((group['sort'], group['limit'], group['others']), ({'field': 'color', 'operation': 'sum'}, 1, True))
        [total] = definition['running_totals']
        self.assertEqual((total['field'], total['condition']), ('color', '{color} > 1'))
        page = report.get_page(parameters={'title': "Top", 'country': [self.env.ref('base.cr').id]})
        self.assertEqual(
            [text for text in self.texts(page) if text.startswith(("City", "Others", "Top"))], ["Top", "City 7", "Others"],
        )

    def test_pivots_tour(self):
        self.env['res.partner'].create([
            {'name': f"Emerald {color}", 'ref': "pivot", 'color': color, 'city': f"City {color}", 'function': "Cook"} for color in (1, 2, 7)
        ])
        report = self.create_report(
            detail=(20, [self.element('c', 'field', field='color')]), report_footer=(20, []), page_footer=(60, []),
        )
        report.definition = {**report.definition, 'data': {'domain': "[('ref', '=', 'pivot')]", 'order': []}}
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer', 'emerald_reports_pivots', login='emerald_designer',
        )
        sections = {section['type']: section['elements'] for section in report.definition['sections']}
        chart, crosstab = sections['report_footer']
        self.assertEqual(len(sections['detail']), 1)
        self.assertEqual((chart['kind'], chart['title'], chart['stacked'], chart['series']['field']), ('horizontal_bar', "By city", True, 'function'))
        self.assertEqual(chart['category'], {
            'field': 'city', 'interval': None, 'direction': 'desc', 'sort': {'field': 'color', 'operation': 'sum'}, 'limit': 2, 'others': True,
        })
        self.assertGreater(crosstab['y'], chart['height'])
        self.assertEqual([(row['field'], row['label']) for row in crosstab['rows']], [('city', "City")])
        self.assertEqual((crosstab['column']['field'], crosstab['column']['interval']), ('create_date', 'year'))
        self.assertEqual([(value['field'], value['operation']) for value in crosstab['values']], [('color', 'sum'), ('color', 'count')])
        [barcode] = sections['page_footer']
        self.assertEqual((barcode['symbology'], barcode['text']), ('code128', 'PAGE-{:page_number}'))

    def test_viewer_tour(self):
        self.env['res.partner'].create([
            {'name': f"Viewer {number:02}", 'ref': "viewer", 'color': 1, 'city': f"City {number // 30}"} for number in range(90)
        ])
        report = self.create_report()
        report.definition = self.grouped_definition([{'field': 'city'}], {
            ('group_header', 'g1'): (15, [self.element('g', 'special', special='group_name')]),
            'detail': (30, [self.element('n', 'field', field='name')]),
            ('group_footer', 'g1'): (15, [self.element('s', 'summary', field='color', operation='sum', x=150)]),
        }, domain="[('ref', '=', 'viewer')]", order=[{'field': 'name', 'direction': 'asc'}])
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_viewer', 'emerald_reports_viewer', login='emerald_designer',
        )

    def create_partners(self, ref):
        self.env['res.partner'].create([
            {'name': f"Emerald {color}", 'ref': ref, 'color': color, 'city': f"City {color}"} for color in (1, 7)
        ])

    def open_designer(self, report, tour):
        report.definition = {**report.definition, 'data': {'domain': "[('ref', '=', 'compose')]", 'order': []}}
        self.create_partners('compose')
        self.start_tour(
            f'/odoo/{report.id}/action-emerald_reports.emerald_report_action_designer', tour, login='emerald_designer',
        )

    def test_assistant_tour(self):
        report = self.create_report()
        self.open_designer(report, 'emerald_reports_assistant')
        definition = report.definition
        self.assertEqual([group['field'] for group in definition['groups']], ['city'])
        sections = {section['type']: section for section in definition['sections']}
        self.assertEqual([element['field'] for element in sections['detail']['elements']], ['name', 'color'])
        for section_type in ('group_footer', 'report_footer'):
            self.assertEqual({element['type'] for element in sections[section_type]['elements']}, {'summary', 'text'})
        self.assertEqual(sections['page_header']['background'], '#1E3A5F')
        texts = self.texts(report.get_page())
        self.assertCountEqual([text for text in texts if text.startswith("Total") or text == "8"], ["Total City 1", "Total City 7", "Total", "8"])

    def test_keyboard_tour(self):
        """ Everything can be done without a mouse. """
        report = self.create_report(report_header=(60, []))
        self.open_designer(report, 'emerald_reports_keyboard')
        box, line = report.definition['sections'][0]['elements']
        page = report.definition['page']
        millimeter = 72 / 25.4
        self.assertAlmostEqual(line['width'], 612 - page['margin_left'] - page['margin_right'] - millimeter, places=1)
        self.assertEqual(line['height'], 0.75)
        self.assertAlmostEqual(box['height'], 56.69 + millimeter, places=1)

    def test_translations_tour(self):
        self.env['res.lang']._activate_lang('fr_FR')
        # The second one has nothing to translate
        report = self.create_report(detail=(20, [self.element('a', text="Name: {name}"), self.element('b', text="{city} 1")]))
        self.open_designer(report, 'emerald_reports_translations')
        self.assertEqual(report.definition['translations'], {'fr_FR': {"Name: {name}": "Nom : {name}"}})

    def test_labels_tour(self):
        report = self.create_report()
        self.open_designer(report, 'emerald_reports_labels')
        page = report.definition['page']
        self.assertEqual((page['format'], page['columns']), ('a4', 3))
        # The whole sheet: 21 labels in a page
        self.env['res.partner'].create([{'name': f"Label {number}", 'ref': "compose"} for number in range(20)])
        self.assertEqual(report.get_page()['page_count'], 2)
        self.env['res.partner'].search([('name', '=', "Label 0")]).unlink()
        self.assertEqual(report.get_page()['page_count'], 1)

    def test_subreport_tour(self):
        subreport = self.create_report(detail=(12, [self.element('n', text="In {name}")]))
        subreport.name = "Contacts of a city"
        report = self.create_report(detail=(20, [self.element('n', 'field', field='name')]))
        self.open_designer(report, 'emerald_reports_subreport')
        element = report.definition['sections'][2]['elements'][1]
        self.assertEqual(
            (element['report_id'], element['links'], element['on_demand'], element['text']),
            (subreport.id, [{'target': 'city', 'value': 'city'}], True, "Contacts of {city}"),
        )
        self.assertEqual(report.definition['alerts'], [{'name': "High color", 'condition': '{color} > 5', 'message': "Look at {name}"}])
