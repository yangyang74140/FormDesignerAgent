"""33 audited creation contracts and independent lifecycle boundaries."""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import blank_context, compile_fields
from test_form_proposal import compile_items

C = load_compiler_module('creation')
P = load_compiler_module('proposal')
M = load_compiler_module('model_context')
F = load_compiler_module('field_clarification')
W = load_compiler_module('component_workflow')


def context_for(component):
    context = blank_context()
    context['capabilities']['components'][component] = {
        'create': {'writableProps': list(C.creation_schemas(component))},
        'writableProps': list(C.creation_schemas(component)),
    }
    return context


def field_for(component, **extra):
    return {'client_ref': 'new_field', 'component_name': component, 'label': '新组件',
            **({'name': 'new_field'} if C.requires_name(component) else {}), **extra}


def raw(component, props, context):
    context = deepcopy(context)
    context["currentSchema"]["fields"] = [{"id": "existing", "componentName": "Input", "props": {"label": "已有", "name": "existing"}}]
    context["canvas"]["isBlank"] = False
    return compile_items([
        {'capability': 'proposal.begin', 'slots': {'result_kind': 'form_actions', 'mode': 'append', 'request_intent': 'other'}},
        {'capability': 'form.add_component', 'slots': {'payload': {
            'clientRef': 'new_field', 'componentName': component, 'props': props, 'target': {'kind': 'root'}}}},
    ], context)


class ComponentCreationTests(unittest.TestCase):
    def test_number_picker_range_leaves_compile_as_one_creation_property(self):
        item = {
            "operation": "create",
            "component_name": "NumberPicker",
            "properties": ["minEnable", "min", "maxEnable", "max"],
            "confirmed": [
                {"property": "minEnable", "value": True},
                {"property": "min", "value": 5},
                {"property": "maxEnable", "value": True},
                {"property": "max", "value": 30},
            ],
        }
        W._group_item_properties(item)
        self.assertEqual(item["properties"], ["numericRange"])
        self.assertEqual(item["confirmed"], [{
            "property": "numericRange",
            "value": {"min": {"value": 5}, "max": {"value": 30}},
        }])

    def test_number_picker_creation_fragment_normalizes_range_leaves(self):
        item = {"operation": "create", "component_name": "NumberPicker"}
        slots = {"properties": {
            "minEnable": True, "min": 5, "maxEnable": True, "max": 30,
        }}
        schema = {"properties": {"properties": {"properties": {"numericRange": {}}}}}
        W._normalize_creation_slots(slots, item, schema)
        self.assertEqual(slots, {"properties": {
            "numericRange": {"min": {"value": 5}, "max": {"value": 30}},
        }})

    def test_all_33_minimum_creation_paths_and_snapshot_preservation(self):
        self.assertEqual(len(C.STATIC_PROPERTIES), 33)
        for component in C.STATIC_PROPERTIES:
            with self.subTest(component=component):
                context = context_for(component)
                original = deepcopy(context)
                field = field_for(component)
                if component in C.OPTION_COMPONENTS:
                    field['options'] = [{'label': '在职', 'value': 'employee'}]
                proposal = compile_fields([field], context)
                self.assertEqual(proposal['status'], 'ready', proposal)
                props = proposal['actions'][0]['payload']['props']
                self.assertEqual(raw(component, props, context)['status'], 'ready')
                if component in C.AUXILIARY_COMPONENTS:
                    self.assertNotIn('name', props)
                    self.assertNotIn('required', props)
                    self.assertNotIn('options', props)
                self.assertEqual(context, original)

    def test_each_static_prop_and_schema_is_model_visible(self):
        for component, properties in C.STATIC_PROPERTIES.items():
            context = context_for(component)
            capability = next(item for item in P.proposal_capabilities(context) if item['capability'] == 'form.field.define')
            branches = [branch for branch in capability['slots_schema']['oneOf']
                        if branch['properties']['component_name']['const'] == component]
            if component not in load_compiler_module('components').FIELD_COMPONENTS:
                self.assertNotIn(component, F.available_components(context))
            branch = branches[0]
            self.assertEqual(set(branch['properties']['props']['properties']), set(C.creation_schemas(component)))
            if component in load_compiler_module('components').FIELD_COMPONENTS:
                self.assertIn(component, F.available_components(context))
            for key, schema in properties.items():
                if key in {'placeholder'}:
                    continue
                value = schema.get('enum', [None])[0]
                if value is None:
                    value = {'string': '静态内容', 'boolean': False, 'number': schema.get('minimum', 1)}[schema['type']]
                with self.subTest(component=component, key=key):
                    field = field_for(component, props={key: value})
                    if component in C.OPTION_COMPONENTS:
                        field['options'] = [{'label': '在职', 'value': 'employee'}]
                    result = compile_fields([field], context)
                    self.assertEqual(result['status'], 'ready', result)
                    self.assertEqual(result['actions'][0]['payload']['props'][key], value)

    def test_create_intersection_and_explicit_empty_never_fall_back(self):
        context = context_for('Rating')
        context['capabilities']['components']['Rating']['create']['writableProps'] = ['label', 'name']
        result = compile_fields([field_for('Rating', props={'count': 7})], context)
        self.assertEqual(result['status'], 'unsupported')
        context['capabilities']['components']['Rating']['create']['writableProps'] = []
        self.assertNotIn('Rating', F.available_components(context))

    def test_conflicts_unknown_keys_and_deferred_configs_are_not_dropped(self):
        for component in C.STATIC_PROPERTIES:
            context = context_for(component)
            for props in ({'label': '冲突'}, {'functionFormula': 'SUM(a)'}, {'relatedField': {'fieldId': 'a'}},
                          {'id': 'fake'}, {'access': {'required': True}}, {'__proto__': {}}, {'defaultValueConfig': 'formula'}):
                with self.subTest(component=component, props=props):
                    result = compile_fields([field_for(component, props=props)], context)
                    self.assertNotEqual(result['status'], 'ready', result)
                    self.assertNotIn('actions', result)

    def test_flat_options_in_props_preserve_completion_and_reject_identity(self):
        context = context_for('SelectSingle')
        for options in ([], [{'label': '在职'}]):
            result = compile_fields([field_for('SelectSingle', props={'options': options})], context)
            self.assertEqual(result['status'], 'needs_clarification', result)
            self.assertEqual(result['formCompletion']['path'][-1], 'props')
        for extra in ({'primaryKey': 'forged'}, {'fieldId': 'a'}, {'activeKey': True}):
            result = compile_fields([field_for('SelectSingle', props={'options': [{'label': '在职', 'value': 'employee', **extra}]})], context)
            self.assertEqual(result['status'], 'unsupported', result)

    def test_new_creation_does_not_authorize_update_or_convert(self):
        for component in set(C.STATIC_PROPERTIES) - set(load_compiler_module('components').LIFECYCLE_COMPONENTS):
            context = context_for(component)
            context['currentSchema']['fields'] = [{'id': 'a', 'componentName': component, 'isSaved': False, 'props': {'label': '已有'}}]
            context['canvas']['isBlank'] = False
            for action, payload in [('form.update_component', {'nodeId': 'a', 'changes': {'label': '新'}}),
                                    ('form.convert_component', {'nodeId': 'a', 'componentName': component})]:
                result = compile_items([{'capability': 'proposal.begin', 'slots': {'result_kind': 'form_actions'}},
                                        {'capability': action, 'slots': {'payload': payload}}], context)
                self.assertEqual(result['status'], 'unsupported', result)

    def test_raw_and_field_name_safety_and_partial_draft_props(self):
        context = context_for('Rating')
        field = field_for('Rating', props={'count': 8})
        F.validate_fields([field])
        field['props']['unknown'] = 1
        self.assertEqual(compile_fields([field], context)['status'], 'unsupported')
        fields = [field_for('Rating'), {**field_for('Rating'), 'client_ref': 'another'}]
        with self.assertRaises(ValueError):
            compile_fields(fields, context)
        field = field_for('Rating', props={'name': 'hidden_name'})
        field.pop('name')
        with self.assertRaises(ValueError):
            compile_fields([field], context)

    def test_calculate_and_switch_do_not_gain_required_configuration(self):
        for component in ('Calculate', 'Switch'):
            context = context_for(component)
            context['capabilities']['components'][component]['create']['writableProps'].append('required')
            for value in (False, True):
                accepted = component == 'Switch' and value is False
                for field in (field_for(component, required=value), field_for(component, props={'required': value})):
                    result = compile_fields([field], context)
                    self.assertEqual(result['status'], 'ready' if accepted else 'unsupported', result)
                result = raw(component, {'label': '新组件', 'name': 'new_field', 'required': value}, context)
                self.assertEqual(result['status'], 'ready' if accepted else 'unsupported', result)
        result = compile_fields([field_for('Calculate')], context_for('Calculate'))
        self.assertNotIn('required', result['actions'][0]['payload']['props'])

    def test_project_id_identity_exception_and_powerpoint_hidden_interval(self):
        self.assertFalse(C.requires_name('ProjectId'))
        result = compile_fields([field_for('PowerPoint', props={'customInterval': 8})], context_for('PowerPoint'))
        props = result['actions'][0]['payload']['props']
        self.assertEqual(props['customInterval'], 8)
        self.assertNotIn('autoplayMode', props)
        self.assertIn('不会开启轮播', C.creation_schemas('PowerPoint')['customInterval']['description'])
        result = compile_fields([field_for('PowerPoint', props={'customInterval': 8, 'autoplayMode': 'custom'})], context_for('PowerPoint'))
        self.assertEqual(result['status'], 'unsupported')

    def test_original_four_do_not_gain_props(self):
        for component in C.RESTRICTED_COMPONENTS:
            context = context_for(component)
            result = compile_fields([field_for(component, props={'placeholder': '不扩权'})], context)
            self.assertEqual(result['status'], 'unsupported', result)

    def test_bad_values_complex_defaults_and_modes_fail_closed(self):
        for component, props in [('CustomSlider', {'speed': .5}), ('Rating', {'count': 11}),
                                 ('RichText', {'contentHeight': 99}), ('RepeatCycle', {'defaultValue': {'type': 'none'}}),
                                 ('MessageRemind', {'defaultValue': {}}), ('CustomSlider', {'images': [{'url': 'https://fake'}]})]:
            result = compile_fields([field_for(component, props=props)], context_for(component))
            self.assertEqual(result['status'], 'unsupported', result)
        context = context_for('Rating')
        context['canvas']['layoutMode'] = 'grid'
        self.assertEqual(compile_fields([field_for('Rating')], context)['status'], 'unsupported')


if __name__ == '__main__':
    unittest.main()
