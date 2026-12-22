"""Hard gates for persisted identities and indivisible replacement proposals."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_compiler_module, load_fixture_compiler_module
from test_form_proposal import compile_items, host_context
from test_properties import host as property_host, change, run

binding_state = load_compiler_module("persistence").binding_state


class ComponentReplacementTests(unittest.IsolatedAsyncioTestCase):
    def context(self):
        context = host_context()
        node = context.context["currentSchema"]["fields"][1]
        node.update(componentName="Input")
        node["props"].update(label="紧急程度", placeholder="请选择")
        caps = context.context["capabilities"]
        caps["components"] = {
            "Input": {"writableProps": ["label", "name", "placeholder", "required"]},
            "Radio.Group": {"create": {"writableProps": ["label", "name", "required", "options"]},
                            "properties": property_host("Radio.Group")["capabilities"]["components"]["Radio.Group"]["properties"]},
        }
        return context

    def items(self, props=None, component="Radio.Group"):
        return [
            {"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "summary": "替换紧急程度"}},
            {"capability": "form.convert_component", "slots": {"payload": {
                "nodeId": "draft-choice", "componentName": component,
                "props": props if props is not None else {
                    "options": [{"label": "紧急", "value": "urgent"}, {"label": "普通", "value": "normal"}],
                    "direction": "vertical"},
            }}},
        ]

    def rejected(self, result, code):
        self.assertEqual(result["status"], "unsupported", result)
        self.assertEqual(result["diagnostics"][0]["code"], code, result)
        self.assertNotIn("actions", result)

    async def test_compiles_one_detached_action_with_all_requested_properties(self):
        context = self.context()
        before = deepcopy(context.context)
        result = compile_items(self.items(), context)
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertNotIn("actions", result)
        context.inputs = {"proposal": result}
        context.clarification = SimpleNamespace(request=AsyncMock(return_value={
            "kind": "selected", "selected_option_id": "continue"}))
        result = (await load_fixture_compiler_module("conversion_guidance").collect_conversion_guidance(context, context.inputs))["output"]["proposal"]
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(context.context, before)
        self.assertEqual(len(result["actions"]), 1)
        action = result["actions"][0]
        self.assertEqual(action["payload"]["props"]["label"], "紧急程度")
        self.assertEqual(action["payload"]["props"]["direction"], "vertical")
        self.assertEqual(action["payload"]["props"]["options"][0]["value"], "1")
        self.assertIn("原位置重建", action["display"]["effects"][0])
        self.assertEqual(result["catalogVersion"], "component-properties.v1")

    def test_props_source_field_id_overrides_all_legacy_unsaved_claims(self):
        for source_field_id in (" stored ", 7, -1.5):
            with self.subTest(source_field_id=source_field_id):
                context = self.context()
                node = context.context["currentSchema"]["fields"][1]
                flags = {"saved": False, "isSaved": False, "persisted": False,
                         "disabledName": False, "bindingState": "temporary"}
                node.update(flags, meta=deepcopy(flags))
                node["props"].update(flags, sourceFieldId=source_field_id)
                context.context["capabilities"]["nodePolicies"]["draft-choice"].update(flags)
                self.rejected(compile_items(self.items(), context), "PERSISTED_FIELD_REPLACEMENT_FORBIDDEN")

    def test_legacy_flags_and_source_field_ids_outside_props_do_not_block_replacement(self):
        for props in ({}, {"sourceFieldId": None}, {"sourceFieldId": " \t"}, {"sourceFieldId": 0}):
            with self.subTest(props=props):
                context = self.context()
                node = context.context["currentSchema"]["fields"][1]
                flags = {"saved": True, "isSaved": True, "persisted": True,
                         "disabledName": True, "bindingState": "persisted"}
                node.update(flags, sourceFieldId="not-authoritative", meta={**flags, "sourceFieldId": "meta-id"})
                node["props"].update(flags, **props)
                context.context["capabilities"]["nodePolicies"]["draft-choice"].update(
                    flags, sourceFieldId="policy-id")
                self.assertEqual(binding_state(node, context.context), "unbound")
                result = compile_items(self.items(), context)
                self.assertEqual(result["status"], "needs_clarification", result)
                self.assertEqual(result["clarificationKind"], "component_conversion")
                self.assertNotIn("actions", result)

    def test_invalid_props_source_field_ids_do_not_authorize_replacement(self):
        for source_field_id in (True, False, [], {}):
            with self.subTest(source_field_id=source_field_id):
                context = self.context()
                node = context.context["currentSchema"]["fields"][1]
                node.pop("isSaved")
                node["props"]["sourceFieldId"] = source_field_id
                context.context["capabilities"]["nodePolicies"]["draft-choice"].pop("bindingState")
                self.rejected(compile_items(self.items(), context), "FIELD_BINDING_UNKNOWN")

    def test_capabilities_and_node_permission_are_required(self):
        for key in ("componentConversion", "nodePolicies", "catalogVersion"):
            context = self.context()
            context.context["capabilities"].pop(key)
            result = compile_items(self.items(), context)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)

    def test_missing_options_clarifies_without_partial_actions(self):
        result = compile_items(self.items({"direction": "vertical"}), self.context())
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertIn("真实选项", result["question"])
        self.assertNotIn("actions", result)

    def test_identity_unknown_and_invalid_target_properties_reject_whole_batch(self):
        for prop, value in (("sourceFieldId", "stored"), ("name", "renamed"), ("disabled", True), ("direction", "diagonal")):
            props = deepcopy(self.items()[1]["slots"]["payload"]["props"])
            props[prop] = value
            result = compile_items(self.items(props), self.context())
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)

    def test_basic_and_semantic_properties_must_hold_together(self):
        props = {"label": "说明", "required": True, "edit": False}
        context = self.context()
        context.context["capabilities"]["components"]["Input"]["properties"] = property_host()["capabilities"]["components"]["Input"]["properties"]
        self.rejected(compile_items(self.items(props, "Input.TextArea"), context), "UNSUPPORTED_COMPONENT")
        context.context["currentSchema"]["fields"][1]["componentName"] = "Input.TextArea"
        self.rejected(compile_items(self.items(props, "Input"), context), "SEMANTIC_CONFLICT")

    def test_existing_references_block_rebuilding(self):
        context = self.context()
        context.context["currentSchema"]["fields"][0]["props"]["formula"] = "leave_type + 1"
        self.rejected(compile_items(self.items(), context), "REPLACEMENT_REFERENCED")

    def test_persisted_remove_create_bypass_is_rejected_but_normal_delete_remains(self):
        context = self.context()
        remove = {"capability": "form.remove_component", "slots": {"payload": {"nodeId": "reason"}}}
        add = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "new-note", "componentName": "Input", "props": {"label": "新说明"}, "target": {"kind": "root"}}}}
        begin = self.items()[0]
        self.rejected(compile_items([begin, remove, add], context), "PERSISTED_FIELD_REPLACEMENT_FORBIDDEN")
        self.assertEqual(compile_items([begin, remove], context)["status"], "ready")

    def test_source_binding_locks_semantic_storage_but_allows_ui(self):
        context = property_host("NumberPicker")
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "persisted-number"
        self.rejected(run([change("precision", 2)], context), "SAVED_PROPERTY_LOCKED")
        self.assertEqual(run([change("label", "金额")], context)["status"], "ready")
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = []
        self.rejected(run([change("precision", 2)], context), "FIELD_BINDING_UNKNOWN")
        self.assertEqual(run([change("label", "金额")], context)["status"], "ready")

    def test_raw_storage_and_identity_cannot_bypass_semantic_locks(self):
        context = self.context()
        context.context["currentSchema"]["fields"][1]["props"]["sourceFieldId"] = "persisted"
        for changes in ({"sourceFieldId": ""}, {"componentName": "Radio.Group"}, {"options": []}):
            items = [self.items()[0], {"capability": "form.update_component", "slots": {"payload": {
                "nodeId": "draft-choice", "changes": changes}}}]
            result = compile_items(items, context)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)

    def test_invalid_basic_values_and_unsupported_modes_never_generate_partial_actions(self):
        for value in (1, "true", None):
            props = deepcopy(self.items()[1]["slots"]["payload"]["props"])
            props["required"] = value
            result = compile_items(self.items(props), self.context())
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)
        for canvas in ({"deviceMode": "mobile", "layoutMode": "flow"}, {"deviceMode": "pc", "layoutMode": "grid"}):
            context = self.context()
            context.context["canvas"] = canvas
            result = compile_items(self.items(), context)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)
