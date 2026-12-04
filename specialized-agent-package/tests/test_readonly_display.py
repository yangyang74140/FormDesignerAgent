"""Input readonly display uses the designer's boolean contract without access changes."""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change, host

COMPONENTS = load_compiler_module("components")
model_host_context = load_compiler_module("model_context").model_host_context


def readonly_context():
    context = host()
    context["requestId"] = "readonly-request"
    context["capabilities"]["catalogVersion"] = "component-properties.v1"
    context["capabilities"]["components"] = {"Input": {
        "devices": ["pc"], "layouts": ["flow"],
        "properties": {"readOnlyDisplay": {
            "label": "只读显示", "aliases": ["只读显示"],
            "valueSchema": {"type": "boolean"},
            "handlerId": "scalar.v1", "storageKeys": ["readOnlyDisplay"],
            "operations": ["set", "reset"], "default": False,
            "devices": ["pc"], "layouts": ["flow"],
        }},
    }}
    context["capabilities"]["nodePolicies"] = {"a": {
        "canRead": True, "canModify": True, "saved": False,
        "allowedProperties": ["readOnlyDisplay"],
    }}
    context.pop("nodePolicies")
    return context


def compile_readonly(context, item, kind="form_changes"):
    return compile_items([
        {"capability": "proposal.begin", "slots": {
            "result_kind": kind, "summary": "修改只读显示形式。",
        }},
        item,
    ], context)


class ReadonlyDisplayTests(unittest.TestCase):
    def test_boolean_changes_preserve_stored_state_and_never_modify_access(self):
        for stored, value in ((None, True), (None, False), (False, True), (True, False)):
            with self.subTest(stored=stored, value=value):
                context = readonly_context()
                node = context["currentSchema"]["fields"][0]
                if stored is not None:
                    node["props"]["readOnlyDisplay"] = stored
                before = deepcopy(context)
                result = compile_readonly(context, change("只读显示", value))
                self.assertEqual(result["status"], "ready", result)
                assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
                self.assertEqual(len(result["actions"]), 1)
                action = result["actions"][0]
                self.assertEqual(action["payload"], {
                    "nodeId": "a", "componentName": "Input", "property": "readOnlyDisplay",
                    "operation": "set", "value": value,
                })
                self.assertIs(action["payload"]["value"], value)
                self.assertEqual(action["preconditions"]["before"],
                                 {"exists": False} if stored is None else {"exists": True, "value": stored})
                candidate = deepcopy(node)
                rules = COMPONENTS.get_component_rules("Input")
                rules.simulate(candidate, "readOnlyDisplay", {"exists": True, "value": value})
                self.assertEqual(candidate["props"], {**node["props"], "readOnlyDisplay": value})
                self.assertEqual(context, before)

    def test_reset_uses_host_default_and_has_no_second_value(self):
        context = readonly_context()
        context["currentSchema"]["fields"][0]["props"]["readOnlyDisplay"] = True
        result = compile_readonly(context, change("只读显示", operation="reset"))
        self.assertEqual(result["status"], "ready", result)
        action = result["actions"][0]
        self.assertEqual(action["payload"]["operation"], "reset")
        self.assertNotIn("value", action["payload"])
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": True})
        self.assertNotIn("after", action)
        node = deepcopy(context["currentSchema"]["fields"][0])
        rules = COMPONENTS.get_component_rules("Input")
        definition = context["capabilities"]["components"]["Input"]["properties"]["readOnlyDisplay"]
        rules.simulate(node, "readOnlyDisplay", rules.after(node, "readOnlyDisplay", "reset", {}, definition))
        self.assertEqual(node["props"], {**context["currentSchema"]["fields"][0]["props"], "readOnlyDisplay": False})

    def test_query_and_model_options_distinguish_missing_and_false(self):
        for stored in (None, False, True):
            with self.subTest(stored=stored):
                context = readonly_context()
                context["capabilities"]["components"]["Input"]["properties"]["readOnlyDisplay"]["readable"] = True
                if stored is not None:
                    context["currentSchema"]["fields"][0]["props"]["readOnlyDisplay"] = stored
                query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "只读显示"}}
                result = compile_readonly(context, query, "property_query")
                self.assertEqual(result["status"], "ready", result)
                item = result["presentation"]["items"][0]
                self.assertEqual(item["property"], "readOnlyDisplay")
                self.assertEqual(item["stored"],
                                 {"exists": False} if stored is None else {"exists": True, "value": stored})
                self.assertIs(item["resolvedValue"], False if stored is None else stored)
                self.assertNotIn("actions", result)
        context = readonly_context()
        before = deepcopy(context)
        definition = model_host_context(context)["capabilities"]["components"]["Input"]["properties"]["readOnlyDisplay"]
        self.assertEqual(definition["label"], "只读显示")
        self.assertEqual(definition["options"], [
            {"value": False, "label": "显示输入框"}, {"value": True, "label": "显示文本"},
        ])
        self.assertEqual(definition["operations"], ["set", "reset"])
        self.assertEqual(context, before)
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "只读显示"}}
        result = compile_readonly(context, query, "property_query")
        self.assertEqual(result["status"], "unsupported", result)
        self.assertEqual(result["diagnostics"][0]["code"], "QUERY_UNSUPPORTED")
        assert_non_executable(self, result)

    def test_invalid_values_operations_and_modes_remain_non_executable(self):
        for value in ("显示文本", "显示输入框", "true", "false", 0, 1, None, [], {}):
            with self.subTest(value=value):
                result = compile_readonly(readonly_context(), change("只读显示", value))
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)
        for operation in ("clear", "unset", "copy"):
            with self.subTest(operation=operation):
                result = compile_readonly(readonly_context(), change("只读显示", operation=operation))
                self.assertEqual(result["status"], "unsupported", result)
                self.assertEqual(result["diagnostics"][0]["code"], "OPERATION_UNSUPPORTED")
                assert_non_executable(self, result)
        for device, layout in (("mobile", "flow"), ("pc", "grid"), ("mobile", "grid")):
            with self.subTest(device=device, layout=layout):
                context = readonly_context()
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                result = compile_readonly(context, change("只读显示", True))
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)

    def test_missing_catalog_or_node_authorization_cannot_use_local_registration(self):
        for restriction in ("missing", "unsupported", "node-policy"):
            with self.subTest(restriction=restriction):
                context = readonly_context()
                definitions = context["capabilities"]["components"]["Input"]["properties"]
                if restriction == "missing":
                    definitions.clear()
                elif restriction == "unsupported":
                    definitions["readOnlyDisplay"]["supported"] = False
                else:
                    context["capabilities"]["nodePolicies"]["a"]["allowedProperties"] = []
                result = compile_readonly(context, change("只读显示", True))
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)
