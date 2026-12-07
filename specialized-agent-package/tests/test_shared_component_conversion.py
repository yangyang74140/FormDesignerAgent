"""Shared panel semantics checked against the 2026-11-30 designer sources."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_component_reference import describe
from test_form_field_list import assert_non_executable
from test_form_proposal import compile_items
from test_properties import change, host

COMPONENTS = load_compiler_module("components")
PROPOSAL = load_compiler_module("proposal")
model_host_context = load_compiler_module("model_context").model_host_context
TARGETS = ("Input.TextArea", "NumberPicker", "TimePicker")

# sharedProperties.ts BASE/LAYOUT fields and buildValidationFields, before filtering.
SHARED_PANEL = {
    "label": ("字段标题", "label"),
    "enableCustomTitle": ("自定义标题", "enableCustomTitle"),
    "customTitle": ("自定义标题文字", "customTitle"),
    "name": ("数据库字段名称", "name"),
    "extra": ("描述信息", "description"),
    "extraType": ("描述显示方式", "descriptionDisplay"),
    "required": ("必填", "required"),
    "requiredMessage": ("提示内容（必填）", "requiredMessage"),
    "edit": ("编辑", "edit"),
    "display": ("显示", "display"),
    "disableManualEdit": ("禁止手工编辑", "disableManualEdit"),
    "hideTitle": ("隐藏标题", "titleHidden"),
    "readOnlyDisplay": ("只读显示", "readOnlyDisplay"),
    "textAlign": ("文字对齐方式", "titleAlign"),
    "labelPosition": ("字段标题位置", "titlePosition"),
    "size": ("组件尺寸", "size"),
}


def compile_changes(context, *items, kind="property_changes"):
    return compile_items([
        {"capability": "proposal.begin", "slots": {"result_kind": kind}},
        *items,
    ], context)


class SharedComponentConversionTests(unittest.TestCase):
    def test_source_names_and_options_are_visible_without_adding_authorization(self):
        for component in TARGETS:
            context = host(component)
            original = deepcopy(context)
            rules = COMPONENTS.get_component_rules(component)
            visible = model_host_context(context)["capabilities"]["components"][component]["properties"]
            for storage, (label, semantic) in SHARED_PANEL.items():
                with self.subTest(component=component, storage=storage):
                    self.assertEqual(rules.canonical_property(label), semantic)
                    self.assertEqual(rules.canonical_property(storage), semantic)
                    if semantic == "name":
                        self.assertNotIn(semantic, visible)
                    else:
                        self.assertEqual(visible[semantic]["label"], label)
                        self.assertEqual(visible[semantic]["operations"], original["capabilities"]["components"][component]["properties"][semantic]["operations"])
            self.assertEqual(visible["descriptionDisplay"]["options"], [
                {"value": "text", "label": "平铺"}, {"value": "icon", "label": "问号"},
            ])
            self.assertEqual(context, original)

    def test_common_defaults_and_nonreading_explanations(self):
        expected = {"enableCustomTitle": False, "customTitle": "", "description": "",
                    "descriptionDisplay": "icon", "titleHidden": False,
                    "readOnlyDisplay": False, "requiredMessage": "", "size": "medium"}
        for component in TARGETS:
            rules = COMPONENTS.get_component_rules(component)
            for prop, value in expected.items():
                with self.subTest(component=component, prop=prop):
                    self.assertEqual(rules.default(prop), (True, value))
            context = host(component)
            context["nodePolicies"]["a"]["canRead"] = False
            context["currentSchema"]["fields"][0]["props"]["extra"] = "private-description"
            result = PROPOSAL.compile_form_proposal(describe(component_name=component), context)["output"]["form_proposal"]
            self.assertEqual(result["status"], "no_change", result)
            for label, semantic in SHARED_PANEL.values():
                self.assertIn(label, result["summary"])
            self.assertIn("平铺", result["summary"])
            self.assertIn("问号", result["summary"])
            self.assertNotIn("private-description", result["summary"])
            assert_non_executable(self, result)

    def test_enabling_edit_also_shows_field_and_detects_conflicting_intent(self):
        for component in sorted(COMPONENTS.PROPERTY_COMPONENTS):
            context = host(component)
            original = deepcopy(context)
            result = compile_changes(context, change("编辑", True))
            if "edit" not in COMPONENTS.property_names(component):
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)
                continue
            self.assertEqual(result["status"], "ready", result)
            action = result["actions"][0]
            node = deepcopy(context["currentSchema"]["fields"][0])
            rules = COMPONENTS.get_component_rules(component)
            rules.simulate(node, "edit", {"exists": True, "value": action["payload"]["value"]})
            self.assertTrue(node["props"]["access"]["editable"])
            self.assertTrue(node["props"]["access"]["visible"])
            self.assertEqual(context, original)
            conflict = compile_changes(context, change("显示", False), change("编辑", True))
            self.assertEqual(conflict["status"], "unsupported", conflict)
            self.assertEqual(conflict["diagnostics"][0]["code"], "SEMANTIC_CONFLICT")
            assert_non_executable(self, conflict)

    def test_required_prompt_clear_reset_and_conditional_dependency(self):
        for component in TARGETS:
            context = host(component)
            context["currentSchema"]["fields"][0]["props"]["requiredMessage"] = "旧提示"
            for operation in ("clear", "reset"):
                with self.subTest(component=component, operation=operation):
                    result = compile_changes(context, change("提示内容（必填）", operation=operation))
                    self.assertEqual(result["status"], "ready", result)
                    self.assertEqual(result["actions"][0]["payload"]["property"], "requiredMessage")
                    self.assertNotIn("value", result["actions"][0]["payload"])
                    self.assertEqual(result["actions"][0]["dependsOn"], [])
            failed = compile_changes(context, change("提示内容（必填）", "请填写"))
            self.assertEqual(failed["status"], "needs_clarification", failed)
            assert_non_executable(self, failed)
            success = compile_changes(context, change("必填", True), change("提示内容（必填）", "请填写"))
            self.assertEqual(success["status"], "ready", success)
            self.assertEqual(success["actions"][1]["dependsOn"], [success["actions"][0]["actionId"]])
            rejected = compile_changes(context, change("必填", True), change("提示内容（必填）", "x" * 201))
            self.assertEqual(rejected["status"], "unsupported", rejected)
            assert_non_executable(self, rejected)

    def test_description_override_reads_effective_value_but_preserves_local_before(self):
        for component in TARGETS:
            context = host(component)
            context["currentSchema"]["props"]["extraType"] = "text"
            context["currentSchema"]["fields"][0]["props"]["extraType"] = "icon"
            original = deepcopy(context)
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "描述显示方式"}}
            result = compile_changes(context, query, kind="property_query")
            self.assertEqual(result["status"], "ready", result)
            row = result["presentation"]["items"][0]
            self.assertEqual(row["source"], "inherited")
            self.assertEqual(row["resolvedValue"], "text")
            self.assertEqual(row["stored"], {"exists": True, "value": "icon"})
            modified = compile_changes(context, change("描述显示方式", "text"))
            self.assertEqual(modified["status"], "ready", modified)
            action = modified["actions"][0]
            self.assertEqual(action["payload"]["value"], "text")
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": "icon"})
            self.assertEqual(context, original)
            context["currentSchema"]["props"].pop("extraType")
            self.assertEqual(compile_changes(context, change("描述显示方式", "text"))["status"], "ready")
            context["currentSchema"]["props"] = None
            self.assertEqual(compile_changes(context, change("描述显示方式", "text"))["status"], "ready")

    def test_compound_clear_reset_still_require_host_handler_and_schema(self):
        bound = {"type": "object", "properties": {"value": {"type": "number"}}, "required": ["value"], "additionalProperties": False}
        for component, prop, props, schema in (
            ("NumberPicker", "numericRange", {"minEnable": True, "min": 0}, {"type": "object", "properties": {"min": bound, "max": bound}, "additionalProperties": False}),
            ("TimePicker", "minTimeCondition", {"minTimeCondition": {"enabled": True, "source": "fixed", "fixedValue": "08:00:00"}}, {"type": "object", "properties": {"enabled": {"type": "boolean"}, "source": {"enum": ["fixed"]}, "fixedValue": {"type": "string"}}, "required": ["enabled", "source", "fixedValue"], "additionalProperties": False}),
        ):
            for operation in ("clear", "reset"):
                context = host(component)
                context["currentSchema"]["fields"][0]["props"].update(props)
                definition = context["capabilities"]["components"][component]["properties"][prop]
                definition.update(handlerId="bounded.v1", valueSchema=schema)
                valid = compile_changes(context, change(prop, operation=operation))
                self.assertEqual(valid["status"], "ready", valid)
                for missing in ("handlerId", "valueSchema"):
                    with self.subTest(component=component, operation=operation, missing=missing):
                        invalid = deepcopy(context)
                        del invalid["capabilities"]["components"][component]["properties"][prop][missing]
                        refused = compile_changes(invalid, change(prop, operation=operation))
                        self.assertEqual(refused["status"], "unsupported", refused)
                        self.assertEqual(refused["diagnostics"][0]["code"], "MISSING_COMPOUND_HANDLER", refused)
                        assert_non_executable(self, refused)

    def test_shared_text_default_dependencies_are_preserved_by_input_wrapper(self):
        for component in ("Input", "Input.TextArea"):
            context = host(component)
            result = compile_changes(context, change("显示计数器", 20), change("默认值", {"mode": "custom", "value": "备注"}))
            self.assertEqual(result["status"], "ready", result)
            self.assertIn(result["actions"][0]["actionId"], result["actions"][1]["dependsOn"])
            refused = compile_changes(context, change("显示计数器", 20, selected=False), change("默认值", {"mode": "custom", "value": "备注"}))
            self.assertEqual(refused["status"], "needs_clarification", refused)
            self.assertEqual(refused["diagnostics"][0]["code"], "SELECTION_DEPENDENCY", refused)
            assert_non_executable(self, refused)

    def test_copy_preserves_source_read_authorization_and_value(self):
        for component in TARGETS:
            context = host(component)
            context["currentSchema"]["fields"].append({"id": "b", "componentName": component, "props": {"size": "large"}})
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            original = deepcopy(context)
            result = compile_changes(context, change("组件尺寸", operation="copy", source_node_id="b", source_property="组件尺寸"))
            self.assertEqual(result["status"], "ready", result)
            payload = result["actions"][0]["payload"]
            self.assertEqual(payload["value"], "large")
            self.assertEqual(payload["sourceSnapshot"]["stored"], {"exists": True, "value": "large"})
            self.assertEqual(context, original)
            context["nodePolicies"]["b"]["canRead"] = False
            refused = compile_changes(context, change("组件尺寸", operation="copy", source_node_id="b"))
            self.assertEqual(refused["status"], "unsupported", refused)
            assert_non_executable(self, refused)

    def test_three_components_keep_mode_and_current_value_permissions_separate(self):
        for component in TARGETS:
            for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                with self.subTest(component=component, device=device, layout=layout):
                    context = host(component)
                    context["canvas"].update(deviceMode=device, layoutMode=layout)
                    query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "描述信息"}}
                    context["currentSchema"]["fields"][0]["props"]["extra"] = "说明"
                    for items, kind in (([change("描述信息", "新说明")], "property_changes"), ([query], "property_query")):
                        result = compile_changes(context, *items, kind=kind)
                        if (device, layout) == ("pc", "flow"):
                            self.assertEqual(result["status"], "ready", result)
                        else:
                            self.assertEqual(result["status"], "unsupported", result)
                            assert_non_executable(self, result)
                    explanation = PROPOSAL.compile_form_proposal(describe(component_name=component), context)["output"]["form_proposal"]
                    self.assertEqual(explanation["status"], "no_change", explanation)
            context = host(component)
            context["nodePolicies"]["a"]["canRead"] = False
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "描述信息"}}
            refused = compile_changes(context, query, kind="property_query")
            self.assertEqual(refused["diagnostics"][0]["code"], "QUERY_UNSUPPORTED", refused)
            assert_non_executable(self, refused)

    def test_identity_whitespace_and_missing_host_entries_do_not_partially_execute(self):
        for component in TARGETS:
            for prop, value in (("数据库字段名称", "renamed"), ("字段标题", "   ")):
                result = compile_changes(host(component), change("描述信息", "有效说明"), change(prop, value))
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)
            context = host(component)
            for prop in ("enableCustomTitle", "customTitle", "readOnlyDisplay"):
                context["capabilities"]["components"][component]["properties"].pop(prop)
            visible = model_host_context(context)["capabilities"]["components"][component]["properties"]
            self.assertNotIn("readOnlyDisplay", visible)
            result = compile_changes(context, change("描述信息", "说明"), change("只读显示", True))
            self.assertEqual(result["status"], "unsupported", result)
            assert_non_executable(self, result)


class SharedConversionPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_panel_names_reach_native_model_and_compile_edited_property(self):
        for component in TARGETS:
            with self.subTest(component=component):
                request = "修改选中组件的描述信息为填写说明"
                original_host = host(component)
                context = SimpleNamespace(inputs=request, context=original_host, event_publisher=AsyncMock())

                async def generate(**kwargs):
                    self.assertEqual(kwargs["input_data"]["user_input"], request)
                    properties = kwargs["input_data"]["host_context"]["capabilities"]["components"][component]["properties"]
                    self.assertEqual(properties["requiredMessage"]["label"], "提示内容（必填）")
                    self.assertEqual(properties["descriptionDisplay"]["options"], [
                        {"value": "text", "label": "平铺"}, {"value": "icon", "label": "问号"},
                    ])
                    return kwargs["compiler"]({"plan_items": [
                        {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "field_change"}},
                        change("描述信息", "填写说明"),
                    ]}, None)

                context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
                result = await self.agent.generate_form_proposal(context)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["actions"][0]["payload"]["property"], "description")
                self.assertEqual(proposal["actions"][0]["payload"]["value"], "填写说明")
                self.assertEqual(original_host["currentSchema"]["fields"][0]["props"].get("extra"), None)

    async def test_three_component_questions_reach_final_without_reading_canvas_values(self):
        for component, label in (("Input.TextArea", "多行文本"), ("NumberPicker", "数字"), ("TimePicker", "时间")):
            with self.subTest(component=component):
                request = f"告诉我{label}全部属性和规则"
                context = SimpleNamespace(inputs=request, context={}, event_publisher=AsyncMock(),
                                          clarification=SimpleNamespace(request=AsyncMock()))

                async def generate(**kwargs):
                    self.assertEqual(kwargs["input_data"]["user_input"], request)
                    self.assertIn(label, str(kwargs["input_data"]["component_reference"]))
                    self.assertIn("form.component.describe", {item["capability"] for item in kwargs["allowed_capabilities"]})
                    return kwargs["compiler"](describe(component_name=component), None)

                context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
                context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
                context.inputs = (await self.agent.collect_guidance(context))["output"]
                result = await self.agent.generate_confirmed_proposal(context)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "no_change", proposal)
                self.assertIn("提示内容（必填）", proposal["summary"])
                self.assertIn("平铺", proposal["summary"])
                assert_non_executable(self, proposal)
                context.native_capability.generate.assert_awaited_once()
                context.clarification.request.assert_not_awaited()
                context.event_publisher.assert_awaited_once()
