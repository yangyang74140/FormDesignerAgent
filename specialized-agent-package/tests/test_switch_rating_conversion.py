"""Source-derived Switch/Rating panel rules through the public proposal compiler."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview
from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change, host

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
COMMON_PANEL = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
    "relatedField": "选择关联表单字段",
}
SOURCE_PROPERTIES = {
    "Switch": {**{k: v for k, v in COMMON_PANEL.items() if k not in {"required", "requiredMessage"}},
               "type": "开关类型", "defaultValue": "默认开启", "checkedChildren": "开启代称", "unCheckedChildren": "关闭代称"},
    "Rating": {**COMMON_PANEL, "character": "外观显示", "allowHalf": "支持半分", "defaultValue": "默认分数", "count": "最大分数", "size": "图标大小"},
}


def fixture(component="Switch"):
    context = host(component)
    context["currentSchema"]["fields"][0]["props"] = {"label": "开关" if component == "Switch" else "评分", "name": "value", "defaultValue": False if component == "Switch" else 0}
    definitions = context["capabilities"]["components"][component]["properties"]
    for prop, definition in definitions.items():
        schema = COMPONENTS.get_component_rules(component).intrinsic_schema(prop)
        if schema:
            definition["valueSchema"] = schema
        definition["handlerId"] = "test-only-scalar.v1"
    return context


def compile_requests(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context if context is not None else fixture())


class SwitchRatingTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_source_properties_labels_and_model_metadata(self):
        for component, expected in SOURCE_PROPERTIES.items():
            rules = COMPONENTS.get_component_rules(component)
            self.assertEqual(COMPONENTS.property_names(component), set(expected))
            context = fixture(component)
            original = deepcopy(context)
            model = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            for prop, label in expected.items():
                self.assertEqual(rules.canonical_property(label), prop)
                self.assertEqual(model[prop]["label"], label)
            self.assertEqual(context, original)
        context = fixture()
        context["capabilities"]["components"]["Switch"]["properties"]["required"] = {"valueSchema": {"type": "boolean"}, "operations": ["set"]}
        context["capabilities"]["components"]["Switch"]["writableProps"] = ["label", "name", "required"]
        self.assertEqual(MODEL.model_host_context(context)["capabilities"]["components"]["Switch"]["writableProps"], ["label", "name", "required"])
        self.assertNotIn("required", MODEL.model_host_context(context)["capabilities"]["components"]["Switch"]["properties"])
        self.assertEqual(COMPONENTS.get_component_rules("Switch").property_metadata("type")["options"], [{"value": "button", "label": "按钮开关"}, {"value": "checkbox", "label": "复选框"}])
        self.assertEqual(COMPONENTS.get_component_rules("Rating").property_metadata("size")["options"], [{"value": "small", "label": "小"}, {"value": "medium", "label": "中"}, {"value": "large", "label": "大"}])
        rating = COMPONENTS.get_component_rules("Rating")
        for alias in ("评分量表", "星数", "星级数", "星级数量", "最大星级", "星级上限", "maxStars", "starCount"):
            self.assertEqual(rating.canonical_property(alias), "count")
            self.assertIn(alias, rating.property_name_index()["count"])
        narrow = fixture("Rating")
        narrow["capabilities"]["components"]["Rating"]["properties"]["count"]["valueSchema"] = {"type": "integer", "minimum": 1, "maximum": 10}
        self.rejected(compile_requests([change("最大分数", 3.8)], narrow), "INVALID_VALUE")
        self.ready(compile_requests([change("最大分数", 3)], narrow))

    def test_switch_boolean_default_does_not_create_mode_or_change_runtime_value(self):
        context = fixture()
        original = deepcopy(context)
        context["currentSchema"]["fields"][0]["value"] = True
        actions = self.ready(compile_requests([change("默认开启", True), change("开关类型", "checkbox"), change("开启代称", "开启"), change("关闭代称", "关闭")], context))
        rules = COMPONENTS.get_component_rules("Switch")
        node = deepcopy(context["currentSchema"]["fields"][0])
        for action in actions:
            payload = action["payload"]
            rules.simulate(node, payload["property"], {"exists": True, "value": payload["value"]})
        self.assertNotIn("defaultValueConfig", node["props"])
        self.assertTrue(node["value"])
        self.assertTrue(node["props"]["defaultValue"])
        self.assertEqual(node["props"]["type"], "checkbox")
        self.assertEqual(context["currentSchema"]["fields"][0]["props"], original["currentSchema"]["fields"][0]["props"])
        for value in (1, "true", None, {"mode": "custom", "value": True}):
            self.rejected(compile_requests([change("默认开启", value)]))
        for prop in ("required", "requiredMessage", "disabled", "placeholder", "functionFormula", "monitoredFields"):
            self.rejected(compile_requests([change(prop, True)]), "UNSUPPORTED_PROPERTY")

    def test_rating_stores_panel_decimals_without_renderer_rounding(self):
        context = fixture("Rating")
        actions = self.ready(compile_requests([change("默认分数", 7.25), change("最大分数", 3.8), change("支持半分", False)], context))
        self.assertEqual([a["payload"]["value"] for a in actions], [7.25, 3.8, False])
        self.assertTrue(all(not a["dependsOn"] for a in actions))
        for prop, values in {"默认分数": [-1, 10.1, "3", True, {"mode": "custom", "value": 3}], "最大分数": [0, 11, "5", False], "支持半分": [0, "false"], "外观显示": ["heart", "Star", {}], "图标大小": ["default", 20]}.items():
            for value in values:
                self.rejected(compile_requests([change(prop, value)], context))
        for value in ("star", "like", "thumbsUp", "trophy", "lotus"):
            self.ready(compile_requests([change("外观显示", value)], context))

    def test_clear_reset_unset_and_inherited_title_are_distinct(self):
        for component, value in (("Switch", False), ("Rating", 0)):
            context = fixture(component)
            context["currentSchema"]["fields"][0]["props"]["defaultValue"] = True if component == "Switch" else 4.5
            rules = COMPONENTS.get_component_rules(component)
            for op in ("clear", "reset"):
                action = self.ready(compile_requests([change("默认值", operation=op)], context))[0]
                self.assertNotIn("value", action["payload"])
                self.assertEqual(action["preconditions"]["before"]["value"], True if component == "Switch" else 4.5)
                after = rules.after(context["currentSchema"]["fields"][0], "defaultValue", op, {}, context["capabilities"]["components"][component]["properties"]["defaultValue"])
                self.assertEqual(after, {"exists": True, "value": value})
            self.rejected(compile_requests([change("默认值", operation="unset")], context), "UNSET_UNSUPPORTED")
            context["currentSchema"]["fields"][0]["props"]["textAlign"] = "left"
            self.ready(compile_requests([change("文字对齐方式", operation="reset")], context))

    def test_query_preserves_false_zero_and_missing_sources(self):
        for component, expected in (("Switch", False), ("Rating", 0)):
            context = fixture(component)
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认值"}}
            result = compile_requests([query], context, "property_query")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": True, "value": expected})
            context["currentSchema"]["fields"][0]["props"].pop("defaultValue")
            result = compile_requests([query], context, "property_query")
            if component == "Rating":
                self.rejected(result, "MISSING_RESOLVED_PROPERTY")
                context["resolvedProperties"] = {"a": {"defaultValue": {"stored": {"exists": False}, "source": "default", "resolvedValue": 0}}}
                result = compile_requests([query], context, "property_query")
            row = result["presentation"]["items"][0]
            self.assertEqual(row["stored"], {"exists": False})
            self.assertEqual((row["source"], row["resolvedValue"]), ("default", expected))
            context["nodePolicies"]["a"]["canRead"] = False
            self.rejected(compile_requests([query], context, "property_query"), "QUERY_UNSUPPORTED")

    def test_copy_uses_true_read_source_and_keeps_semantic_types(self):
        for component, value in (("Switch", True), ("Rating", 4.75)):
            context = fixture(component)
            source = deepcopy(context["currentSchema"]["fields"][0])
            source.update(id="b")
            source["props"].update(name="source", defaultValue=value)
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            action = self.ready(compile_requests([change("默认值", operation="copy", source_node_id="b")], context))[0]
            self.assertEqual(action["payload"]["value"], value)
            if component == "Rating":
                source["props"].pop("defaultValue")
                self.rejected(compile_requests([change("默认值", operation="copy", source_node_id="b")], context), "MISSING_RESOLVED_PROPERTY")
                context["resolvedProperties"] = {"b": {"defaultValue": {"stored": {"exists": False}, "source": "default", "resolvedValue": 0}}}
                context["currentSchema"]["fields"][0]["props"]["defaultValue"] = 2
                copied = self.ready(compile_requests([change("默认值", operation="copy", source_node_id="b")], context))[0]
                self.assertEqual(copied["payload"]["value"], 0)
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(compile_requests([change("默认值", operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")

    def test_deferred_and_legacy_shadowed_configurations_are_explicit(self):
        for component in SOURCE_PROPERTIES:
            context = fixture(component)
            for op in ("set", "clear", "reset", "unset", "copy"):
                item = change("选择关联表单字段", {"fieldId": "invented"}, op, **({"source_node_id": "a"} if op == "copy" else {}))
                self.rejected(compile_requests([item], context), component.upper() + "_CONFIGURATION_DEFERRED")
            for shadow in ({"defaultValueConfig": "undefined"}, {"defaultValueConfig": "formula"}, {"enableDefaultValue": False}):
                current = deepcopy(context)
                current["currentSchema"]["fields"][0]["props"].update(shadow)
                self.rejected(compile_requests([change("默认值", True if component == "Switch" else 2)], current), component.upper() + "_DEFAULT_SHADOWED")
            context["capabilities"]["components"][component]["properties"]["defaultValue"]["handlerId"] = "modeled-default.v1"
            self.rejected(compile_requests([change("默认值", operation="reset")], context), "MISSING_COMPOUND_HANDLER")

    def test_undo_uses_real_history_without_reconstructing_inverse_values(self):
        for component in SOURCE_PROPERTIES:
            context = fixture(component)
            context["history"] = {"current": {"canUndo": True, "transactionId": "tx", "revision": "r1"}}
            context["supportedActionVersions"]["form.undo_property_transaction"] = ["form_property_actions.v1"]
            item = {"capability": "form.property.undo", "slots": {"transaction_id": "tx"}}
            result = compile_requests([item], context, "property_undo")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["presentation"]["kind"], "component_property_undo")
            self.assertEqual(result["actions"][0]["payload"], {"transactionId": "tx", "revision": "r1"})
            context["history"]["current"]["revision"] = "old"
            self.rejected(compile_requests([item], context, "property_undo"), "UNDO_UNAVAILABLE")

    def test_knowledge_and_all_modes_respect_independent_authorization(self):
        for component, label in (("Switch", "开关"), ("Rating", "评分")):
            context = fixture(component)
            context["nodePolicies"]["a"]["canRead"] = False
            for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                result = compile_requests([{"capability": "form.component.describe", "slots": {"component_name": label}}], context, "component_description")
                self.assertEqual(result["status"], "no_change", result)
                self.assertIn("接口", result["summary"])
                self.assertIn("暂缓", result["summary"])
                if (device, layout) != ("pc", "flow"):
                    self.rejected(compile_requests([change("字段标题", "新")], context))
            missing = fixture(component)
            missing["capabilities"]["components"][component].pop("properties")
            self.rejected(compile_requests([change("默认值", True if component == "Switch" else 0)], missing), "MISSING_PROPERTY_CATALOG")


class SwitchRatingPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_natural_language_gets_source_labels_and_single_proposal(self):
        for component, label in (("Switch", "开关"), ("Rating", "评分")):
            request = f"将{label}的默认值改成{'开启' if component == 'Switch' else '3.5分'}"
            context = SimpleNamespace(inputs=request, context=fixture(component), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))
            async def generate(**kwargs):
                self.assertEqual(kwargs["input_data"]["user_input"], request)
                definitions = kwargs["input_data"]["host_context"]["capabilities"]["components"][component]["properties"]
                self.assertEqual(definitions["defaultValue"]["label"], SOURCE_PROPERTIES[component]["defaultValue"])
                return kwargs["compiler"]({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, change("默认值", True if component == "Switch" else 3.5)]}, None)
            context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
            prepared = await self.agent.prepare_form_requirement(context)
            self.assertEqual(prepared["status"], "completed", prepared)
            context.inputs = prepared["output"]
            confirmed = await self.agent.collect_guidance(context)
            context.inputs = confirmed["output"]
            result = await self.agent.generate_confirmed_proposal(context)
            self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
            self.assertEqual(set(result["output"]), {"form_proposal"})
            context.clarification.request.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
