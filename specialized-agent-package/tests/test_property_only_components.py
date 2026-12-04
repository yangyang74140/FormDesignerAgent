"""Explicit creation rules never grant raw updates or type conversion."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_component_reference import describe
from test_form_field_list import assert_non_executable, blank_context, compile_fields
from test_form_proposal import compile_items
from test_properties import change, host, run

COMPONENTS = load_compiler_module("components")
CREATION = load_compiler_module("creation")
PROPOSAL = load_compiler_module("proposal")
REFERENCE = load_compiler_module("reference")

PROPERTY_ONLY = {name: label for name, label in COMPONENTS.COMPONENT_LABELS.items()
                 if name in COMPONENTS.PROPERTY_COMPONENTS and name not in COMPONENTS.FLOW_COMPONENTS}
AUXILIARY_COMPONENTS = {"CustomText", "CustomButton", "Divider", "CustomParagraph",
                        "CustomSlider", "PowerPoint", "ProjectId"}


class PropertyOnlyComponentTests(unittest.TestCase):
    def test_index_and_explanations_keep_generation_separate(self):
        self.assertEqual(len(COMPONENTS.COMPONENT_LABELS), 37)
        self.assertEqual(len(COMPONENTS.PROPERTY_COMPONENTS), 37)
        self.assertEqual(len(PROPERTY_ONLY), 27)
        self.assertEqual(len(COMPONENTS.FLOW_COMPONENTS), 10)
        index = {item["componentName"]: item for item in REFERENCE.component_reference_index()}
        for name, label in PROPERTY_ONLY.items():
            self.assertIn(name, COMPONENTS.PROPERTY_COMPONENTS)
            self.assertNotIn(name, COMPONENTS.FLOW_COMPONENTS)
            self.assertEqual(index[name]["label"], label)
            self.assertTrue(index[name]["propertyRulesRegistered"])
            result = PROPOSAL.compile_form_proposal(describe(component_name=label), {})["output"]["form_proposal"]
            self.assertEqual(result["status"], "no_change", result)
            self.assertIn(f"`{name}`", result["summary"])
            self.assertEqual(index[name]["creationRegistered"], name in COMPONENTS.FIELD_COMPONENTS)
            self.assertEqual(index[name]["fieldGenerationRegistered"], name in COMPONENTS.FIELD_COMPONENTS)
            assert_non_executable(self, result)

    def test_requested_component_labels_and_rule_metadata_are_registered(self):
        requested = {"关联流程", "人员选择", "部门选择", "关联表单", "关联文档", "富文本", "编号", "运算组件",
                     "国家地区", "进度条", "幻灯片", "数据级联", "项目ID", "关联数据", "收发文单位", "重复周期", "消息提醒"}
        self.assertTrue(requested.issubset(set(PROPERTY_ONLY.values())))
        for name in PROPERTY_ONLY:
            rules = COMPONENTS.get_component_rules(name)
            for prop, rule in rules.properties.items():
                with self.subTest(component=name, property=prop):
                    self.assertTrue(rule.label)
                    self.assertEqual(rules.canonical_property(rule.label), prop)
                    metadata = rules.property_metadata(prop)
                    metadata["aliases"].clear()
                    self.assertTrue(rules.property_metadata(prop)["aliases"])
                    if rule.options:
                        metadata["options"][0]["label"] = "changed"
                        self.assertEqual(rules.property_metadata(prop)["options"][0]["label"], rule.options[0][1])
            context = host(name)
            context["capabilities"]["components"][name]["properties"]["name"] = {"operations": ["set"], "valueSchema": {"type": "string"}}
            result = run([change("数据库字段名称", "new_name")], context)
            self.assertEqual(result["diagnostics"][0]["code"], "FORBIDDEN_PROPERTY", result)
            assert_non_executable(self, result)

    def test_common_changes_queries_and_copy_keep_host_authorization(self):
        for name in PROPERTY_ONLY:
            context = host(name)
            context["currentSchema"]["fields"].append({"id": "b", "componentName": name, "props": {"label": "来源标题"}})
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            original = deepcopy(context)
            result = run([change("字段标题", operation="copy", source_node_id="b")], context)
            self.assertEqual(result["status"], "ready", result)
            action = result["actions"][0]
            self.assertEqual(action["payload"]["value"], "来源标题")
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": "说明"})
            self.assertEqual(action["payload"]["sourceSnapshot"]["stored"], {"exists": True, "value": "来源标题"})
            self.assertEqual(context, original)
            context["nodePolicies"]["b"]["canRead"] = False
            refused = run([change("字段标题", operation="copy", source_node_id="b")], context)
            self.assertEqual(refused["status"], "unsupported", refused)
            assert_non_executable(self, refused)
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "字段标题"}}
            for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                scoped = deepcopy(original)
                scoped["canvas"].update(deviceMode=device, layoutMode=layout)
                for items, kind in (([change("字段标题", "新标题")], "property_changes"), ([query], "property_query")):
                    result = run(items, scoped, kind)
                    self.assertEqual(result["status"], "ready" if (device, layout) == ("pc", "flow") else "unsupported", result)
                    if (device, layout) != ("pc", "flow"):
                        assert_non_executable(self, result)
            for missing in ("catalog", "policy"):
                blocked = deepcopy(original)
                if missing == "catalog":
                    blocked["capabilities"]["components"] = {}
                else:
                    blocked["nodePolicies"]["a"]["writable"] = False
                result = run([change("字段标题", "新标题")], blocked)
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)

    def test_property_only_components_use_unified_change_and_real_undo_contracts(self):
        for name in PROPERTY_ONLY:
            context = host(name)
            result = compile_items([
                {"capability": "proposal.begin", "slots": {"result_kind": "form_changes", "mode": "append"}},
                change("字段标题", "新标题"),
            ], context)
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["contractVersion"], "form_change_proposal.v1")
            self.assertEqual(result["presentation"]["kind"], "shared.form-change-confirm")
            self.assertEqual(result["actions"][0]["payload"]["componentName"], name)
            self.assertNotIn("result", result)
            context["history"] = {"transactionId": "transaction-1", "revision": "r1", "canUndo": True}
            context["supportedActionVersions"]["form.undo_property_transaction"] = ["form_property_actions.v1"]
            undo = {"capability": "form.property.undo", "slots": {"transaction_id": "transaction-1"}}
            result = run([undo], context, "property_undo")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["presentation"]["kind"], "component_property_undo")
            self.assertEqual(result["actions"][0]["payload"]["transactionId"], "transaction-1")
            context["history"]["canUndo"] = False
            result = run([undo], context, "property_undo")
            self.assertEqual(result["status"], "unsupported", result)
            assert_non_executable(self, result)

    def test_user_component_aliases_resolve_to_source_identity(self):
        for alias, component, label in (("图片", "ImageUpload", "图片上传"), ("运算", "Calculate", "运算组件")):
            result = PROPOSAL.compile_form_proposal(describe(component_name=alias), {})["output"]["form_proposal"]
            self.assertEqual(result["status"], "no_change", result)
            self.assertIn(component, result["summary"])
            self.assertIn(label, result["summary"])
            assert_non_executable(self, result)

    def test_host_create_authorization_requires_explicit_local_creation_rules(self):
        for name, label in PROPERTY_ONLY.items():
            context = deepcopy(blank_context())
            context["capabilities"]["components"][name] = {
                "create": {"writableProps": list(CREATION.creation_schemas(name))}}
            field = {"client_ref": "new_field", "component_name": name, "label": label}
            if name not in AUXILIARY_COMPONENTS:
                field["name"] = "new_field"
            result = compile_fields([field], context)
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["actions"][0]["payload"]["componentName"], name)
            self.assertTrue(set(result["actions"][0]["payload"]["props"]) <=
                            set(CREATION.creation_schemas(name)))

    def test_raw_creation_conversion_and_options_cannot_bypass_registration(self):
        for name, label in PROPERTY_ONLY.items():
            context = deepcopy(blank_context())
            context["canvas"]["isBlank"] = False
            context["currentSchema"]["fields"] = [{"id": "a", "componentName": name, "isSaved": False,
                                                     "props": {"label": label, "name": "field"}}]
            context["capabilities"]["components"][name] = {
                "writableProps": ["label", "name", "options"],
                "create": {"writableProps": ["label", "name", "options"]},
            }
            for action, payload in (
                ("form.add_component", {"clientRef": "new_field", "componentName": name,
                                        "props": {"label": label, "name": "new_field"}, "target": {"kind": "root"}}),
                ("form.convert_component", {"nodeId": "a", "componentName": name}),
                ("form.update_component_options", {"nodeId": "a", "options": []}),
            ):
                with self.subTest(component=name, action=action):
                    original = deepcopy(context)
                    result = compile_items([
                        {"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "mode": "append", "request_intent": "other"}},
                        {"capability": action, "slots": {"payload": payload}},
                    ], context)
                    accepted = action == "form.add_component" and name not in AUXILIARY_COMPONENTS
                    self.assertEqual(result["status"], "ready" if accepted else "unsupported", result)
                    if not accepted:
                        assert_non_executable(self, result)
                    self.assertEqual(context, original)

    def test_raw_updates_cannot_bypass_semantic_rules(self):
        for name, label in PROPERTY_ONLY.items():
            context = deepcopy(blank_context())
            context["canvas"]["isBlank"] = False
            context["currentSchema"]["fields"] = [{"id": "a", "componentName": name, "props": {"label": label, "name": "field"}}]
            context["capabilities"]["components"][name] = {"writableProps": ["label", "options", "maxCount", "relatedField"]}
            items = [{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "mode": "append", "request_intent": "other"}},
                     {"capability": "form.update_component", "slots": {"payload": {"nodeId": "a", "changes": {"label": "新标题"}}}}]
            result = compile_items(items, context)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertIn("form.property.change", result["summary"])
            assert_non_executable(self, result)

    def test_helper_creation_preserves_field_limit_and_does_not_offer_required(self):
        context = blank_context()
        context["capabilities"]["fieldNameRules"]["maxFields"] = 1
        context["capabilities"]["components"]["Divider"] = {
            "create": {"writableProps": ["label", "name", "required", "placeholder"]}}
        fields = [
            {"client_ref": "name", "component_name": "Input", "label": "姓名", "name": "name"},
            {"client_ref": "separator", "component_name": "Divider", "label": "分隔"},
        ]
        result = compile_fields(fields, context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(len(result["actions"]), 2)
        props = result["actions"][1]["payload"]["props"]
        self.assertEqual(props, {"label": "分隔"})
        result = compile_fields([{**fields[1], "required": True}], context)
        self.assertEqual(result["status"], "unsupported", result)
        assert_non_executable(self, result)


class PropertyOnlyPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_source_names_are_available_to_the_model_and_explanations_do_not_need_host_access(self):
        for name, label in PROPERTY_ONLY.items():
            request = f"告诉我{label}有哪些属性规则"
            context = SimpleNamespace(inputs=request, context={}, event_publisher=AsyncMock(),
                                      clarification=SimpleNamespace(request=AsyncMock()))

            async def generate(**kwargs):
                self.assertEqual(kwargs["input_data"]["user_input"], request)
                index = {item["componentName"]: item for item in kwargs["input_data"]["component_reference"]}
                self.assertEqual(index[name]["label"], label)
                return kwargs["compiler"](describe(component_name=name), None)

            context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
            prepared = await self.agent.prepare_form_requirement(context)
            context.inputs = prepared["output"]
            confirmed = await self.agent.collect_guidance(context)
            context.inputs = confirmed["output"]
            result = await self.agent.generate_confirmed_proposal(context)
            proposal = result["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "no_change", proposal)
            assert_non_executable(self, proposal)
            self.assertIn(label, proposal["summary"])
            context.clarification.request.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
