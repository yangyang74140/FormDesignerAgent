"""Hard gates for persisted identities and indivisible replacement proposals."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_compiler_module, load_fixture_compiler_module
from test_form_proposal import compile_items, host_context
from test_properties import host as property_host, change, run

binding_state = load_compiler_module("persistence").binding_state


def cascader_context():
    from test_capability_profile import host, policy
    context = host()
    context["currentSchema"]["fields"][0].update(componentName="Radio.Group", props={
        "label": "城市", "name": "city", "options": {"dataSource": [
            {"label": "旧选项", "value": "1", "primaryKey": "old", "activeKey": False}]},
    })
    context["nodePolicies"]["existing"] = {**policy("Radio.Group"), "canConvert": True}
    return context


def province_options():
    return {"dataSource": [{"label": f"省{p}", "value": f"p{p}", "children": [
        {"label": f"市{p}{c}", "value": f"c{p}{c}"} for c in range(3)]} for p in range(3)]}


class ConversionFragmentTests(unittest.TestCase):
    def setUp(self):
        self.workflow = load_compiler_module("component_workflow")
        self.context = cascader_context()
        self.host = load_compiler_module("proposal").normalize_host_context(self.context)
        self.item = self.workflow._canonical_item({"operation": "form_actions", "capability": "form.convert_component",
            "label": "城市", "component_name": "Radio.Group", "target_component_name": "CascaderSelect",
            "node_id": "existing", "requirements": "转换为级联选择，推荐三省，每省三市", "properties": ["options"],
            "confirmed": []}, self.host, 1)
        self.menu, _ = self.workflow._menu(self.item, ["options"], self.host, 0)

    def fragment(self, payload):
        return {"plan_items": [{"capability": "form.convert_component", "slots": {"payload": payload}}]}

    def validate(self, payload):
        return self.workflow._validate_fragment(self.fragment(payload), self.item, ["options"], self.host, 0, self.menu)

    def test_frozen_identity_and_aliases_share_one_boundary(self):
        tree = province_options()
        self.host["selection"] = {"nodeId": "existing"}
        for payload in ({"props": {"options": tree}},
                        {"useSelection": True, "props": {"options": tree}},
                        {"props": {"options": tree, "级联数据源": tree}},
                        {"node_id": "existing", "component_name": "Radio.Group",
                         "target_component_name": "CascaderSelect", "properties": {"options": tree}},
                        {"nodeId": "existing", "node_id": "existing", "fieldId": "existing",
                         "componentName": "CascaderSelect", "targetComponentName": "级联选择",
                         "props": {"options": tree}, "properties": {"options": tree}}):
            with self.subTest(payload=payload):
                before = deepcopy(payload)
                entries = self.validate(payload)
                self.assertEqual(entries[0]["slots"]["payload"], {
                    "nodeId": "existing", "componentName": "CascaderSelect", "props": {"options": tree}})
                self.assertEqual(payload, before)
        schema = next(entry["slots_schema"] for entry in self.menu
                      if entry["capability"] == "form.convert_component")["properties"]["payload"]
        self.assertNotIn("nodeId", schema.get("required", []))
        self.assertNotIn("componentName", schema.get("required", []))
        self.assertIn("dataSource", schema["properties"]["props"]["properties"]["options"]["properties"])

    def test_conflicts_and_wrong_explicit_identity_fail_with_exact_locations(self):
        self.host["selection"] = {"nodeId": "another-field"}
        cases = [({"nodeId": "existing", "node_id": "wrong"}, "node_id"),
                 ({"node_id": "wrong"}, "node_id"),
                 ({"useSelection": "existing"}, "useSelection"),
                 ({"useSelection": False}, "useSelection"),
                 ({"useSelection": 1}, "useSelection"),
                 ({"useSelection": True}, "useSelection"),
                 ({"props": []}, "props"),
                 ({"componentName": "Radio.Group"}, "componentName"),
                 ({"target_component_name": "Input"}, "target_component_name"),
                 ({"componentName": "Radio.Group", "targetComponentName": "CascaderSelect"}, "targetComponentName"),
                 ({"props": {"options": province_options()}, "properties": {}}, "properties"),
                 ({"properties": {"options": province_options(), "级联数据源": {"dataSource": []}}},
                  "properties.级联数据源"),
                 ({"component_name": "Radio.Group"}, "component_name")]
        for payload, field in cases:
            with self.subTest(payload=payload):
                before = deepcopy(self.context)
                with self.assertRaises((ValueError, self.workflow.Rejected)) as caught:
                    self.validate(payload)
                failure = self.workflow._failed(caught.exception, "component_fragment_scope_mismatch")
                diagnostic = failure["diagnostics"][0]
                self.assertEqual(diagnostic["path"], f"$.plan_items[0].slots.payload.{field}")
                self.assertIn("actual", diagnostic)
                self.assertIn("expected", diagnostic)
                self.assertNotIn("actions", failure)
                self.assertEqual(self.context, before)

    def test_tree_errors_are_business_paths_not_changed_target_errors(self):
        for kind, field in (("children", "children"), ("cities", "cities"), ("duplicate", "value")):
            tree = province_options()
            if kind == "children":
                tree["dataSource"][0]["children"] = {}
            elif kind == "cities":
                tree["dataSource"][0]["cities"] = tree["dataSource"][0].pop("children")
            else:
                tree["dataSource"][0]["children"][1]["value"] = tree["dataSource"][0]["children"][0]["value"]
            with self.subTest(kind=kind), self.assertRaises((ValueError, self.workflow.Rejected)) as caught:
                self.validate({"props": {"options": tree}})
            failure = self.workflow._failed(caught.exception, "component_fragment_scope_mismatch")
            diagnostic = failure["diagnostics"][0]
            expected = "$.plan_items[0].slots.payload.props.options.dataSource[0]"
            expected += ".children[1].value" if kind == "duplicate" else "." + field
            self.assertEqual(diagnostic["path"], expected)
            self.assertIn("actual", diagnostic)
            self.assertIn("expected", diagnostic)
            self.assertNotIn("改写了骨架", failure["summary"])
            with self.assertRaises((ValueError, self.workflow.Rejected)) as alias_failure:
                self.validate({"properties": {"options": tree}})
            self.assertEqual(alias_failure.exception.diagnostic["path"], expected.replace(".props.", ".properties."))

    def test_cascader_conversion_compiles_without_opening_general_tree_creation(self):
        from test_capability_profile import raw_ir, compile_proposal
        before = deepcopy(self.context)
        result = compile_proposal(self.context, raw_ir("form.convert_component", {
            "nodeId": "existing", "componentName": "CascaderSelect", "props": {"options": province_options()}}))
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertEqual(result["clarificationKind"], "component_conversion")
        self.assertIn("3", result["question"])
        self.assertNotIn("actions", result)
        self.assertEqual(self.context, before)
        creation = raw_ir("form.add_component", {"clientRef": "city", "componentName": "CascaderSelect",
            "props": {"label": "城市", "name": "new_city", "options": province_options()}, "target": {"kind": "root"}})
        self.assertEqual(compile_proposal(self.context, creation)["status"], "unsupported")

    def test_tree_conversion_preserves_capabilities_locks_and_binding_gates(self):
        from test_capability_profile import raw_ir, compile_proposal, restrict
        ir = raw_ir("form.convert_component", {"nodeId": "existing", "componentName": "CascaderSelect",
                    "props": {"options": province_options()}})
        contexts = []
        denied = deepcopy(self.context)
        denied["nodePolicies"]["existing"]["canConvert"] = False
        contexts.append(denied)
        for key in ("lockedProperties", "readOnlyProperties"):
            for prop in ("options", "defaultValue"):
                denied = deepcopy(self.context)
                denied["nodePolicies"]["existing"][key] = [prop]
                contexts.append(denied)
        for binding in ("stored", True):
            denied = deepcopy(self.context)
            denied["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = binding
            contexts.append(denied)
        contexts.append(restrict(deepcopy(self.context), {"components": {"CascaderSelect": {"create": None}}}))
        contexts.append(restrict(deepcopy(self.context), {"components": {"CascaderSelect": {"properties": {"options": None}}}}))
        denied = deepcopy(self.context)
        denied["currentSchema"]["props"] = {"formula": "city + 1"}
        contexts.append(denied)
        for denied in contexts:
            with self.subTest(context=denied):
                before = deepcopy(denied)
                result = compile_proposal(denied, ir)
                self.assertEqual(result["status"], "unsupported", result)
                self.assertNotIn("actions", result)
                self.assertEqual(denied, before)

    def test_incompatible_flat_defaults_need_business_confirmation_not_tree_rewrite(self):
        from test_capability_profile import raw_ir, compile_proposal
        for default in ("1", []):
            context = deepcopy(self.context)
            context["currentSchema"]["fields"][0]["props"]["defaultValue"] = default
            result = compile_proposal(context, raw_ir("form.convert_component", {
                "nodeId": "existing", "componentName": "CascaderSelect", "props": {"options": province_options()}}))
            self.assertEqual(result["status"], "needs_clarification", result)
            self.assertEqual(result["conversionGuidance"]["pending"]["property"], "defaultValue")
            self.assertNotIn("actions", result)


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
