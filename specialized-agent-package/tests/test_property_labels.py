"""Designer labels identify semantics without granting host capabilities."""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_proposal import compile_items
from test_properties import change, host
from test_form_field_list import assert_non_executable

COMPONENTS = load_compiler_module("components")
model_host_context = load_compiler_module("model_context").model_host_context


class PropertyLabelTests(unittest.TestCase):
    def compile(self, items, context, kind="property_changes"):
        return compile_items([
            {"capability": "proposal.begin", "slots": {"result_kind": kind}},
            *items,
        ], context)

    def test_designer_names_compile_to_existing_semantic_keys(self):
        for label, prop, value in (
            ("显示计数器", "textLengthLimit", 100),
            ("组件尺寸", "size", "large"),
            ("字段标题位置", "titlePosition", "top"),
            ("文字对齐方式", "titleAlign", "right"),
            ("只读显示", "readOnlyDisplay", True),
        ):
            with self.subTest(label=label):
                context = host()
                before = deepcopy(context)
                result = self.compile([change(label, value)], context)
                self.assertEqual(result["status"], "ready", result)
                action = result["actions"][0]
                self.assertEqual(action["payload"]["property"], prop)
                self.assertEqual(action["payload"]["value"], value)
                self.assertEqual(set(action["display"]), {"selectedByDefault", "effects", "property"})
                self.assertEqual(action["display"]["property"]["label"], label)
                self.assertEqual(context, before)

    def test_custom_title_panel_names_compile_with_switch_dependency(self):
        context = host()
        context["currentSchema"]["fields"][0]["props"].update(enableCustomTitle=False, customTitle="")
        original = deepcopy(context)
        visible = model_host_context(context)["capabilities"]["components"]["Input"]["properties"]
        self.assertEqual(visible["enableCustomTitle"]["label"], "自定义标题")
        self.assertEqual(visible["customTitle"]["label"], "自定义标题文字")
        result = self.compile([change("label", "姓名"), change("自定义标题", True), change("自定义标题内容", "男女")], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["kind"], "shared.form-change-confirm")
        actions = result["actions"]
        self.assertEqual([a["payload"]["property"] for a in actions], ["label", "enableCustomTitle", "customTitle"])
        self.assertEqual(actions[2]["dependsOn"], [actions[1]["actionId"]])
        self.assertEqual(actions[1]["preconditions"]["before"], {"exists": True, "value": False})
        self.assertEqual(actions[2]["preconditions"]["before"], {"exists": True, "value": ""})
        self.assertEqual(context, original)
        del context["capabilities"]["components"]["Input"]["properties"]["customTitle"]
        refused = self.compile([change("label", "姓名"), change("自定义标题", True), change("自定义标题文字", "男女")], context)
        self.assertEqual(refused["status"], "unsupported", refused)
        assert_non_executable(self, refused)

    def test_common_labels_and_existing_aliases_remain_component_scoped(self):
        for component in sorted(COMPONENTS.PROPERTY_COMPONENTS):
            for label in ("组件尺寸", "尺寸", "size"):
                with self.subTest(component=component, label=label):
                    result = self.compile([change(label, "large")], host(component))
                    if "size" not in COMPONENTS.property_names(component):
                        self.assertEqual(result["status"], "unsupported", result)
                        assert_non_executable(self, result)
                        continue
                    self.assertEqual(result["status"], "ready", result)
                    self.assertEqual(result["actions"][0]["payload"]["property"], "size")
        result = self.compile([change("不允许重复值", True)], host("Input.TextArea"))
        self.assertEqual(result["status"], "unsupported", result)
        assert_non_executable(self, result)

    def test_labels_do_not_authorize_missing_or_disabled_properties(self):
        for label, prop, value in (
            ("只读显示", "readOnlyDisplay", True),
            ("不允许重复值", "isUnique", True),
            ("显示计数器", "textLengthLimit", 100),
        ):
            for missing in (True, False):
                with self.subTest(label=label, missing=missing):
                    context = host()
                    properties = context["capabilities"]["components"]["Input"]["properties"]
                    if missing:
                        del properties[prop]
                    else:
                        properties[prop]["supported"] = False
                    result = self.compile([change(label, value)], context)
                    self.assertEqual(result["status"], "unsupported", result)
                    self.assertIn(label, result["summary"])
                    assert_non_executable(self, result)

    def test_unique_configuration_requires_a_handler_but_not_a_validation_service(self):
        context = host()
        result = self.compile([change("不允许重复值", True)], context)
        self.assertEqual(result["diagnostics"][0]["code"], "MISSING_COMPOUND_HANDLER", result)
        definition = context["capabilities"]["components"]["Input"]["properties"]["isUnique"]
        definition.update(handlerId="scalar.v1", valueSchema={"type": "boolean"}, serviceAvailable=False)
        result = self.compile([change("不允许重复值", True), change("重复提示", "值重复请重写")], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual([action["payload"]["property"] for action in result["actions"]], ["isUnique", "uniqueMessage"])
        self.assertEqual(result["actions"][1]["dependsOn"], [result["actions"][0]["actionId"]])
        self.assertNotIn("请求已注册的唯一性检查服务", str(result))
        visible = model_host_context(context)["capabilities"]["components"]["Input"]["properties"]
        self.assertEqual(visible["uniqueMessage"]["label"], "提示内容（不允许重复值）")

    def test_property_targets_accept_active_custom_titles_and_reject_ambiguity(self):
        context = host()
        node = context["currentSchema"]["fields"][0]
        node["props"].update(label="姓名", enableCustomTitle=True, customTitle="男女")
        item = {"capability": "form.property.change", "slots": {"node_label": "男女", "property": "placeholder", "operation": "set", "value": "新提示"}}
        result = self.compile([item], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["nodeId"], node["id"])
        context["currentSchema"]["fields"].append({"id": "b", "componentName": "Input", "props": {"label": "男女"}})
        self.assertEqual(self.compile([item], context)["status"], "needs_clarification")
        context["currentSchema"]["fields"].pop()
        node["props"]["enableCustomTitle"] = False
        self.assertEqual(self.compile([item], context)["status"], "needs_clarification")
        item["slots"]["node_label"] = "姓名"
        self.assertEqual(self.compile([item], context)["status"], "ready")
        node["props"].update(enableCustomTitle=True, customTitle="   ")
        self.assertEqual(self.compile([item], context)["status"], "ready")
        item["slots"]["node_label"] = "   "
        self.assertEqual(self.compile([item], context)["status"], "needs_clarification")
        node["props"]["customTitle"] = "男女"
        item["slots"].update(node_label="男女", node_id="missing")
        self.assertEqual(self.compile([item], context)["status"], "needs_clarification")

    def test_database_field_name_alias_cannot_bypass_identity_protection(self):
        context = host()
        context["capabilities"]["components"]["Input"]["properties"]["name"] = {
            "operations": ["set"], "valueSchema": {"type": "string"},
        }
        result = self.compile([change("数据库字段名称", "new_name")], context)
        self.assertEqual(result["diagnostics"][0]["code"], "FORBIDDEN_PROPERTY", result)
        self.assertIn("数据库字段名称", result["summary"])
        assert_non_executable(self, result)

    def test_query_copy_and_conflict_share_name_resolution(self):
        context = host()
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "组件尺寸"}}
        result = self.compile([query], context, "property_query")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["items"][0]["property"], "size")
        self.assertNotIn("actions", result)
        context["currentSchema"]["fields"].append({"id": "b", "componentName": "Input", "props": {"size": "large"}})
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        result = self.compile([change("组件尺寸", operation="copy", source_node_id="b", source_property="组件尺寸")], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["sourceProperty"], "size")
        result = self.compile([change("组件尺寸", "large"), change("size", "small")], context)
        self.assertEqual(result["diagnostics"][0]["code"], "PROPERTY_CONFLICT", result)
        assert_non_executable(self, result)

    def test_counter_label_uses_grouped_semantics_not_boolean_leaf(self):
        context = host()
        properties = context["capabilities"]["components"]["Input"]["properties"]
        properties.pop("showLimitHint")
        properties.pop("textMaxLength")
        properties["textLengthLimit"].update(valueSchema={"type": "integer", "minimum": 1}, handlerId="text-length.v1")
        result = self.compile([change("显示计数器", 100)], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["property"], "textLengthLimit")
        result = self.compile([change("显示计数器", operation="clear")], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertNotIn("value", result["actions"][0]["payload"])
        result = self.compile([change("显示计数器", True)], context)
        self.assertEqual(result["status"], "unsupported", result)
        assert_non_executable(self, result)

    def test_model_metadata_uses_panel_labels_without_changing_authorization(self):
        context = host()
        properties = context["capabilities"]["components"]["Input"]["properties"]
        properties["size"].update(label="尺寸", aliases=["尺寸", "组件尺寸"], valueSchema={"enum": ["medium", "large"]})
        properties["titleAlign"]["label"] = "标题对齐"
        properties["titlePosition"]["label"] = "标题位置"
        properties["textLengthLimit"]["label"] = "长度限制"
        del properties["isUnique"]
        properties["readOnlyDisplay"]["supported"] = False
        before = deepcopy(context)
        visible = model_host_context(context)["capabilities"]["components"]["Input"]["properties"]
        for prop, label in (("size", "组件尺寸"), ("titleAlign", "文字对齐方式"), ("titlePosition", "字段标题位置"), ("textLengthLimit", "显示计数器")):
            self.assertEqual(visible[prop]["label"], label)
            self.assertEqual(visible[prop]["aliases"].count(label), 1)
            self.assertEqual(visible[prop]["operations"], properties[prop]["operations"])
        self.assertEqual(visible["size"]["options"], [{"value": "medium", "label": "默认"}, {"value": "large", "label": "大"}])
        self.assertEqual(visible["size"]["valueSchema"], properties["size"]["valueSchema"])
        refused = self.compile([change("组件尺寸", "small")], context)
        self.assertEqual(refused["status"], "unsupported", refused)
        assert_non_executable(self, refused)
        self.assertEqual(visible["size"]["aliases"], COMPONENTS.get_component_rules("Input").property_metadata("size")["aliases"])
        self.assertNotIn("isUnique", visible)
        self.assertNotIn("readOnlyDisplay", visible)
        self.assertNotIn("name", visible)
        self.assertEqual(context, before)

    def test_rule_metadata_is_detached_and_does_not_copy_common_definitions(self):
        rules = COMPONENTS.get_component_rules("Input")
        metadata = rules.property_metadata("size")
        metadata["options"][0]["label"] = "changed"
        metadata["aliases"].clear()
        self.assertEqual(rules.property_metadata("size")["label"], "组件尺寸")
        self.assertEqual(rules.property_metadata("size")["options"][0]["label"], "默认")
        self.assertEqual(rules.property_metadata("name"), {})
