# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, new_test_user

from odoo.addons.emerald_reports.engine import default_definition
from odoo.addons.emerald_reports.engine.definition import section_keys


class EmeraldReportsCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.designer = new_test_user(
            cls.env, 'emerald_designer', groups='emerald_reports.emerald_reports_group_designer',
        )
        cls.report_user = new_test_user(
            cls.env, 'emerald_user', groups='emerald_reports.emerald_reports_group_user',
        )
        cls.internal_user = new_test_user(cls.env, 'emerald_internal', groups='base.group_user')

    @classmethod
    def element(cls, element_id, element_type='text', x=0, y=0, width=100, height=12, style=None, **values):
        return {
            'id': element_id, 'type': element_type,
            'x': x, 'y': y, 'width': width, 'height': height,
            'style': style or {}, **values,
        }

    @classmethod
    def definition(cls, **sections):
        """ Return a definition with the given ``type=(height, elements)`` and the other sections empty. """
        definition = default_definition()
        for section in definition['sections']:
            section['height'], section['elements'] = sections.get(section['type'], (0, []))
        return definition

    @classmethod
    def grouped_definition(cls, groups, sections, **data):
        """ Return a definition with groups.

        :param list groups: values of each group, at least ``field``. Their ids are g1, g2...
        :param dict sections: ``{'detail' or ('group_header', 'g1'): (height, elements, options)}``
        """
        groups = [{'id': f'g{number}', **group} for number, group in enumerate(groups, start=1)]
        definition = default_definition()
        definition['groups'] = groups
        definition['data'].update(data)
        definition['sections'] = []
        for section_type, group_id in section_keys(groups):
            height, elements, *options = sections.get((section_type, group_id) if group_id else section_type, (0, []))
            definition['sections'].append({
                'type': section_type, 'height': height, 'elements': elements,
                **({'group': group_id} if group_id else {}), **(options[0] if options else {}),
            })
        return definition

    @classmethod
    def create_report(cls, model='res.partner', **sections):
        return cls.env['emerald.report'].create({
            'name': "Test Report",
            'model_id': cls.env['ir.model']._get_id(model),
            'definition': cls.definition(**sections),
        })

    @staticmethod
    def texts(page):
        return [item['text'] for item in page['items'] if item['type'] == 'text']
