"""Component explanations use registered rules without reading field values."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_non_executable
from test_properties import host, run
import test_output_preview

PROPOSAL = load_compiler_module("proposal")
COMPONENTS = load_compiler_module("components")


def describe(**slots):
    return {"plan_items": [
        {"capability": "proposal.begin", "slots": {
            "request_intent": "other", "result_kind": "component_description", "summary": "介绍组件属性",
        }},
        {"capability": "form.component.describe", "slots": slots},
    ]}


class ComponentReferenceTests(unittest.TestCase):
    def compile(self, context=None, **slots):
        return PROPOSAL.compile_form_proposal(describe(**slots), context or {})["output"]["form_proposal"]

    def explanation(self, result):
        self.assertEqual(result["status"], "no_change", result)
        self.assertEqual(result["contractVersion"], "form_agent_proposal.v1")
        assert_non_executable(self, result)
        self.assertNotIn("presentation", result)
        return result["summary"]

    def test_component_list_without_host_or_canvas(self):
        text = self.explanation(self.compile())
        for component, label in COMPONENTS.COMPONENT_LABELS.items():
            self.assertIn(component, text)
            self.assertIn(label, text)
        self.assertIn(f"{len(COMPONENTS.PROPERTY_COMPONENTS)} 类", text)
        self.assertIn(f"{len(COMPONENTS.FIELD_COMPONENTS)} 种支持基础字段生成", text)
        self.assertIn("级联选择", text)
        self.assertIn("CascaderSelect", text)
        self.assertIn("当前未登记基础字段生成", text)
        self.assertIn("宿主", text)


    def test_input_all_registered_rules_without_query_permission_or_value_leak(self):
        context = host()
        for definition in context["capabilities"]["components"]["Input"]["properties"].values():
            definition["operations"] = ["set"]
            definition["readable"] = False
        context["nodePolicies"]["a"]["canRead"] = False
        context["currentSchema"]["fields"][0]["props"]["placeholder"] = "private-current-value"
        context["resolvedProperties"] = {"a": {"placeholder": {"resolvedValue": "private-resolved-value"}}}
        original = deepcopy(context)
        text = self.explanation(self.compile(context, component_name="Input"))
        for prop in COMPONENTS.property_names("Input"):
            self.assertIn(f"`{prop}`", text)
        for term in ("自定义标题文字", "显示计数器", "只读显示", "不允许重复值", "formula", "关联", "宿主"):
            self.assertIn(term, text)
        self.assertNotIn("private-current-value", text)
        self.assertNotIn("private-resolved-value", text)
        self.assertEqual(context, original)

    def test_single_property_uses_standard_name_and_registered_prerequisite(self):
        text = self.explanation(self.compile(component_name="单行文本", property="自定义标题文字"))
        self.assertIn("`customTitle`", text)
        self.assertIn("enableCustomTitle", text)
        self.assertIn("50", text)
        self.assertNotIn("`allowClear`", text)
        text = self.explanation(self.compile(component_name="Input", property="只读显示"))
        self.assertIn("显示输入框", text)
        self.assertIn("显示文本", text)
        self.assertIn("false", text)

    def test_choice_properties_explain_saved_editability(self):
        for component in ("下拉单选", "下拉复选", "单选框", "复选框"):
            for prop in ("自定义选项", "颜色", "关联父字段"):
                text = self.explanation(self.compile(component_name=component, property=prop))
                self.assertIn("保存后仍可修改", text)
                self.assertNotIn("已保存字段受保存锁限制", text)
                if prop == "关联父字段":
                    self.assertNotIn("当前真实目录未开放", text)
                    self.assertIn("本轮授权", text)

    def test_description_display_explains_configuration_without_form_or_saved_gate(self):
        text = self.explanation(self.compile(component_name="Input", property="描述显示方式"))
        self.assertIn("不因表单级 extraType、字段保存或入库状态限制配置", text)
        self.assertIn("平铺", text)
        self.assertIn("问号", text)
        self.assertNotIn("局部修改不能改变实际展示", text)

    def test_reference_in_mobile_grid_does_not_authorize_operations(self):
        context = {"canvas": {"deviceMode": "mobile", "layoutMode": "grid"}}
        self.explanation(self.compile(context, component_name="Input"))

    def test_selected_component_only_reads_its_type(self):
        self.explanation(self.compile(host(), use_selection=True))
        missing = self.compile(use_selection=True)
        self.assertEqual(missing["status"], "needs_clarification", missing)
        assert_non_executable(self, missing)
        mismatch = self.compile(host(), use_selection=True, component_name="NumberPicker")
        self.assertEqual(mismatch["status"], "needs_clarification", mismatch)

    def test_unknown_component_property_and_unregistered_rules_are_explicit(self):
        for slots in ({"component_name": "Unknown"}, {"component_name": "Input", "property": "disabled"},
                      {"component_name": "Switch", "property": "placeholder"}, {"property": "placeholder"}):
            with self.subTest(slots=slots):
                result = self.compile(**slots)
                self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
                assert_non_executable(self, result)

    def test_explanations_cannot_mix_in_mutation_or_value_queries(self):
        for extra in ({"capability": "form.property.query", "slots": {"node_id": "a", "property": "placeholder"}},
                      {"capability": "form.remove_component", "slots": {"nodeId": "a"}}):
            ir = describe(component_name="Input")
            ir["plan_items"].append(extra)
            result = PROPOSAL.compile_form_proposal(ir, host())["output"]["form_proposal"]
            self.assertEqual(result["status"], "unsupported", result)
            assert_non_executable(self, result)

    def test_all_property_components_use_their_own_registered_rules(self):
        for component in sorted(COMPONENTS.PROPERTY_COMPONENTS):
            with self.subTest(component=component):
                text = self.explanation(self.compile(component_name=component))
                for prop in COMPONENTS.property_names(component):
                    self.assertIn(f"`{prop}`", text)
                if component != "Input":
                    self.assertNotIn("`isUnique`", text)

    def test_identity_can_be_explained_without_becoming_writable(self):
        text = self.explanation(self.compile(component_name="Input", property="数据库字段名称"))
        self.assertIn("`name`", text)
        self.assertIn("不能通过普通属性修改", text)
        self.assertNotIn("`allowClear`", text)

    def test_invalid_description_slots_are_rejected(self):
        for slots in ({"component_name": "Input", "value": "fabricated"}, {"use_selection": "true"},
                      {"component_name": ""}, {"property": 1}):
            with self.subTest(slots=slots):
                result = self.compile(**slots)
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)

    def test_current_value_queries_still_require_read_authorization(self):
        context = host()
        definition = context["capabilities"]["components"]["Input"]["properties"]["placeholder"]
        definition["operations"] = ["set"]
        query = {"capability": "form.property.query", "slots": {"use_selection": True, "property": "placeholder"}}
        result = run([query], context, "property_query")
        self.assertEqual(result["diagnostics"][0]["code"], "QUERY_UNSUPPORTED")
        definition["readable"] = True
        self.assertEqual(run([query], context, "property_query")["status"], "ready")
