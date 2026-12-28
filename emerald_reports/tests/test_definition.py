# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import copy
import math

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import EmeraldReportsCommon
from odoo.addons.emerald_reports.engine import (
    default_definition,
    normalize_definition,
)


@tagged('post_install', '-at_install')
class TestDefinition(EmeraldReportsCommon):

    def assertInvalid(self, definition):
        with self.assertRaises(ValidationError):
            normalize_definition(self.env, definition)

    def test_default_is_valid_and_stable(self):
        definition = normalize_definition(self.env, default_definition())
        self.assertEqual(normalize_definition(self.env, definition), definition)

    def test_unknown_keys_are_dropped(self):
        definition = self.definition(detail=(20, [self.element('a', text="Hi", onclick="alert(1)")]))
        definition['extra'] = 1
        result = normalize_definition(self.env, definition)
        self.assertNotIn('extra', result)
        self.assertNotIn('onclick', result['sections'][2]['elements'][0])

    def test_invalid_structure(self):
        for definition in (None, [], {}, {'version': 2}, {'version': 1}):
            with self.subTest(definition=definition):
                self.assertInvalid(definition)
        missing_section = default_definition()
        missing_section['sections'].pop()
        self.assertInvalid(missing_section)
        reordered = default_definition()
        reordered['sections'].reverse()
        self.assertInvalid(reordered)

    def test_invalid_elements(self):
        valid = self.element('a', text="Hi")
        for changes in (
            {'type': 'script'},
            {'type': ['text']},
            {'id': 'a b'},
            {'x': -1},
            {'x': math.nan},
            {'x': math.inf},
            {'x': True},
            {'x': '1'},
            {'width': 0},
            {'height': 5000},
            {'text': None},
            {'text': 'x' * 5001},
            {'style': {'color': 'red'}},
            {'style': {'color': '#000000;x'}},
            {'style': {'font_size': 1000}},
            {'style': {'bold': 1}},
            {'style': {'align': 'justify'}},
            {'type': 'special', 'special': 'password'},
            {'type': 'field', 'field': 'name; drop'},
            {'type': 'field', 'field': '.'.join(['parent_id'] * 7)},
        ):
            with self.subTest(changes=changes):
                self.assertInvalid(self.definition(detail=(20, [{**valid, **changes}])))

    def test_duplicated_ids(self):
        self.assertInvalid(self.definition(
            page_header=(20, [self.element('a', text="1")]),
            detail=(20, [self.element('a', text="2")]),
        ))

    def test_too_many_elements(self):
        self.assertInvalid(self.definition(
            detail=(20, [self.element(f'e{i}', text="x") for i in range(501)]),
        ))

    def test_section_contains_its_elements(self):
        result = normalize_definition(self.env, self.definition(
            detail=(5, [self.element('a', text="x", y=10, height=12.5)]),
        ))
        self.assertEqual(result['sections'][2]['height'], 22.5)

    def test_margins_must_leave_room(self):
        definition = default_definition()
        definition['page'].update(margin_left=300, margin_right=300)
        self.assertInvalid(definition)

    def test_input_is_not_modified(self):
        definition = default_definition()
        original = copy.deepcopy(definition)
        normalize_definition(self.env, definition)
        self.assertEqual(definition, original)

    def test_fields_must_exist_and_be_printable(self):
        for path in ('nope', 'name.nope', 'child_ids', 'child_ids.name', 'image_128', 'country_id.nope'):
            with self.subTest(path=path), self.assertRaises(ValidationError):
                self.create_report(detail=(20, [self.element('a', 'field', field=path)]))
        self.create_report(detail=(20, [self.element('a', 'field', field='parent_id.country_id.code')]))

    def test_new_report_gets_a_complete_definition(self):
        report = self.env['emerald.report'].create({
            'name': "New", 'model_id': self.env['ir.model']._get_id('res.partner'),
        })
        self.assertEqual(report.definition, normalize_definition(self.env, default_definition()))

    def test_default_from_context_is_validated(self):
        reports = self.env['emerald.report'].with_context(default_definition={'version': 1})
        with self.assertRaises(ValidationError):
            reports.create({'name': "New", 'model_id': self.env['ir.model']._get_id('res.partner')})

    def test_element_below_the_maximum_height(self):
        self.assertInvalid(self.definition(detail=(20, [self.element('a', text="x", y=1500, height=1500)])))

    def test_copy(self):
        report = self.create_report(detail=(20, [self.element('a', text="x")]))
        copied = report.copy()
        self.assertEqual(copied.name, "Test Report (copy)")
        self.assertEqual(copied.definition, report.definition)
