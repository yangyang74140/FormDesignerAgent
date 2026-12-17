"""Independent DatePicker expectations from designer meta, setters and semantic handlers."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change
from test_time_conversion import boundary_schema, fixed, object_schema, time_host

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")

# sharedProperties.ts + date-picker.meta.ts; protected name is accounted for separately.
SOURCE_SEMANTICS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
    "relatedField": "选择关联表单字段", "placeholder": "占位提示", "defaultValue": "默认值",
    "format": "日期格式", "allowClear": "清除按钮", "disabledDays": "可选星期",
    "minTimeCondition": "最早时间", "maxTimeCondition": "最晚时间",
}
DATE_FORMATS = [("YYYY", "年"), ("YYYY-MM", "年-月"), ("YYYY-MM-DD", "年-月-日"),
                ("YYYY-MM-DD HH", "年-月-日 时"), ("YYYY-MM-DD HH:mm", "年-月-日 时:分"),
                ("YYYY-MM-DD HH:mm:ss", "年-月-日 时:分:秒")]


def date_host():
    context = time_host(component="DatePicker")
    properties = {name: {"operations": ["set", "clear", "reset", "copy", "query"]}
                  for name in SOURCE_SEMANTICS if name not in {"enableCustomTitle", "customTitle", "readOnlyDisplay", "relatedField"}}
    properties["format"].update(valueSchema={"enum": [value for value, _ in DATE_FORMATS]}, handlerId="temporal-format.v1")
    bounds = boundary_schema()
    bounds["oneOf"][2]["properties"]["dynamicAnchor"]["enum"] = ["today", "currentWeek", "currentMonth", "nextMonth", "currentQuarter", "currentYear"]
    bounds["oneOf"].append(object_schema({
        "enabled": {"enum": [True]}, "source": {"enum": ["dynamic"]},
        "dynamicMode": {"enum": ["before", "after"]}, "dynamicUnit": {"enum": ["day", "week", "month", "quarter", "year"]},
        "offsetValue": {"type": "integer", "minimum": 0, "maximum": 10000},
    }, ["enabled", "source", "dynamicMode", "dynamicUnit", "offsetValue"]))
    for prop in ("minTimeCondition", "maxTimeCondition"):
        properties[prop].update(valueSchema=bounds, handlerId="temporal-bound.v1")
    properties["disabledDays"].update(handlerId="weekdays.v1", valueSchema=object_schema({
        "enabled": {"type": "boolean", "enum": [True]},
        "days": {"type": "array", "items": {"enum": [str(i) for i in range(7)]}, "minItems": 1, "maxItems": 7, "uniqueItems": True},
    }, ["enabled", "days"]))
    context["capabilities"]["components"]["DatePicker"]["properties"] = properties
    context["currentSchema"]["fields"][0]["props"].update(label="日期", name="date", format="YYYY-MM-DD", placeholder="年-月-日")
    return context


def compile_changes(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context or date_host())


def dynamic(mode, offset=0, unit="day"):
    return {"enabled": True, "source": "dynamic", "dynamicMode": mode, "dynamicUnit": unit, "offsetValue": offset}


class DateConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_source_names_options_and_model_catalog_do_not_grant_missing_permissions(self):
        rules = COMPONENTS.get_component_rules("DatePicker")
        self.assertEqual(COMPONENTS.property_names("DatePicker"), set(SOURCE_SEMANTICS))
        for name, label in SOURCE_SEMANTICS.items():
            self.assertEqual(rules.canonical_property(label), name)
            self.assertEqual(rules.property_metadata(name)["label"], label)
        self.assertEqual(rules.property_metadata("format")["options"], [{"value": value, "label": label} for value, label in DATE_FORMATS])
        context = date_host()
        original = deepcopy(context)
        props = MODEL.model_host_context(context)["capabilities"]["components"]["DatePicker"]["properties"]
        for name, definition in props.items():
            self.assertEqual(definition["label"], SOURCE_SEMANTICS[name])
        self.assertNotIn("readOnlyDisplay", props)
        self.assertEqual(context, original)
        self.rejected(compile_changes([change("只读显示", True)], context), "UNSUPPORTED_PROPERTY")

    def test_knowledge_explains_all_rules_without_reading_current_values(self):
        context = date_host()
        context["nodePolicies"]["a"]["canRead"] = False
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = "private-date-value"
        result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": "日期"}}], context, "component_description")
        self.assertEqual(result["status"], "no_change", result)
        for name, label in SOURCE_SEMANTICS.items():
            self.assertIn(f"`{name}`", result["summary"])
            self.assertIn(label, result["summary"])
        for term in ("系统日期", "公式编辑器", "周一=1", "周日=0", "暂缓", "宿主"):
            self.assertIn(term, result["summary"])
        self.assertNotIn("private-date-value", result["summary"])
        assert_non_executable(self, result)

    def test_format_effects_defaults_and_saved_lock(self):
        rules = COMPONENTS.get_component_rules("DatePicker")
        for value, placeholder in DATE_FORMATS:
            context = date_host()
            node = deepcopy(context["currentSchema"]["fields"][0])
            node["props"].update(format="YYYY-MM-DD HH:mm:ss", placeholder="自定义", disabledDays={"enabled": True, "days": ["1"]})
            effects = rules.simulate(node, "format", {"exists": True, "value": value})
            if value != "YYYY-MM-DD HH:mm:ss":
                self.assertEqual(node["props"]["placeholder"], placeholder)
                self.assertTrue(effects)
            if value in {"YYYY", "YYYY-MM"}:
                self.assertIsNone(node["props"]["disabledDays"])
        context = date_host()
        node = context["currentSchema"]["fields"][0]
        node["props"].pop("format")
        node["props"]["placeholder"] = "自定义"
        action = self.ready(compile_changes([change("日期格式", "YYYY-MM-DD")], context))[0]
        self.assertEqual(action["display"]["effects"], [])
        for source_field_id in ("stored-date", 7):
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source_field_id
            self.rejected(compile_changes([change("格式", "YYYY")], context), "SAVED_PROPERTY_LOCKED")
        context["currentSchema"]["fields"][0]["props"].pop("sourceFieldId")
        context["nodePolicies"]["a"].update(saved=True, disabledName=True)
        self.ready(compile_changes([change("格式", "YYYY")], context))
        for value in ("YYYY/DD/MM", "HH:mm", None, 1, True):
            self.rejected(compile_changes([change("日期格式", value)]))

    def test_date_defaults_are_strict_and_follow_final_format(self):
        for value in ("2024-02-29", "2026-11-30"):
            self.ready(compile_changes([change("默认值", {"mode": "custom", "value": value})]))
        for value in ("2025-02-29", "2026-13-01", "2026-1-01", "", 0, None):
            self.rejected(compile_changes([change("默认值", {"mode": "custom", "value": value})]))
        for items in ([change("默认值", {"mode": "custom", "value": "2026-11"}), change("日期格式", "YYYY-MM")],
                      [change("日期格式", "YYYY-MM"), change("默认值", {"mode": "custom", "value": "2026-11"})]):
            actions = self.ready(compile_changes(items))
            default = next(a for a in actions if a["payload"]["property"] == "defaultValue")
            fmt = next(a for a in actions if a["payload"]["property"] == "format")
            self.assertIn(fmt["actionId"], default["dependsOn"])
        self.ready(compile_changes([change("默认值", {"mode": "systemDate"})]))
        self.rejected(compile_changes([change("默认值", {"mode": "formula", "value": "TODAY()"})]), "UNSUPPORTED_DEFAULT_MODE")
        context = date_host()
        context["currentSchema"]["fields"][0]["props"].update(defaultValueConfig="custom", defaultValue="2026-11-30")
        for operation in ("clear", "reset"):
            action = self.ready(compile_changes([change("默认值", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
            rules = COMPONENTS.get_component_rules("DatePicker")
            after = rules.after(context["currentSchema"]["fields"][0], "defaultValue", operation, {}, {})
            node = deepcopy(context["currentSchema"]["fields"][0])
            rules.simulate(node, "defaultValue", after)
            self.assertEqual(node["props"]["defaultValueConfig"], "undefined")
            self.assertNotIn("defaultValue", node["props"])

    def test_weekday_scope_conflicts_before_and_missing_handlers(self):
        context = date_host()
        original = deepcopy(context)
        value = {"enabled": True, "days": ["1", "2", "3", "4", "5"]}
        action = self.ready(compile_changes([change("可选星期", value)], context))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": False})
        self.assertEqual(context, original)
        for invalid in ({"enabled": True, "days": []}, {"enabled": True, "days": ["1", "1"]},
                        {"enabled": True, "days": [1]}, {"enabled": True, "days": ["7"]}, ["1"], True):
            self.rejected(compile_changes([change("可选星期", invalid)]))
        self.rejected(compile_changes([change("可选星期", value), change("日期格式", "YYYY")]))
        for operation in ("clear", "reset"):
            self.ready(compile_changes([change("可选星期", operation=operation)]))
            context["capabilities"]["components"]["DatePicker"]["properties"]["disabledDays"].pop("handlerId", None)
            self.rejected(compile_changes([change("可选星期", operation=operation)], context), "MISSING_COMPOUND_HANDLER")

    def test_boundaries_references_and_dynamic_contradictions(self):
        self.rejected(compile_changes([change("最早时间", fixed("2026-12-01")), change("默认值", {"mode": "custom", "value": "2026-11-30"})]), "INVALID_DEFAULT_RANGE")
        self.rejected(compile_changes([change("最早时间", fixed("2026-12-01")), change("最晚时间", fixed("2026-11-01"))]), "INVALID_RANGE")
        for anchor in ("today", "currentWeek", "currentMonth", "nextMonth", "currentQuarter", "currentYear"):
            self.ready(compile_changes([change("最早时间", {"enabled": True, "source": "dynamic", "dynamicMode": "current", "dynamicAnchor": anchor})]))
        for minimum, maximum in ((dynamic("after", 2), dynamic("after", 1)), (dynamic("after", 1, "month"), dynamic("before", 1, "year")), (dynamic("before", 0), dynamic("before", 1))):
            self.rejected(compile_changes([change("最早时间", minimum), change("最晚时间", maximum)]), "INVALID_RANGE")
        for invalid in (-1, 1.5, 10001, True):
            context = date_host()
            context["capabilities"]["components"]["DatePicker"]["properties"]["minTimeCondition"]["valueSchema"] = object_schema({
                "enabled": {"type": "boolean"}, "source": {"type": "string"}, "dynamicMode": {"type": "string"},
                "dynamicUnit": {"type": "string"}, "offsetValue": {"type": ["number", "boolean"]},
            }, ["enabled", "source", "dynamicMode", "dynamicUnit", "offsetValue"])
            self.rejected(compile_changes([change("最早时间", dynamic("before", invalid))], context), "INVALID_VALUE")
        context = date_host()
        ref = deepcopy(context["currentSchema"]["fields"][0])
        ref["id"], ref["props"]["name"] = "b", "other_date"
        context["currentSchema"]["fields"].append(ref)
        self.ready(compile_changes([change("最早时间", {"enabled": True, "source": "field", "fieldName": "other_date"})], context))
        ref["componentName"] = "TimePicker"
        self.rejected(compile_changes([change("最早时间", {"enabled": True, "source": "field", "fieldName": "other_date"})], context), "INVALID_REFERENCE")
        context = date_host()
        context["currentSchema"]["fields"][0]["props"]["maxTimeCondition"] = dynamic("before", 1.5)
        self.rejected(compile_changes([change("最早时间", fixed("2026-01-01"))], context), "INVALID_VALUE")

    def test_read_copy_reset_permissions_and_all_modes(self):
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "清除按钮"}}
        row = compile_changes([query], kind="property_query")["presentation"]["items"][0]
        self.assertEqual((row["stored"], row["resolvedValue"], row["source"]), ({"exists": False}, True, "default"))
        context = date_host()
        source = deepcopy(context["currentSchema"]["fields"][0])
        source["id"] = "b"
        source["props"]["allowClear"] = False
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        action = self.ready(compile_changes([change("清除按钮", operation="copy", source_node_id="b")], context))[0]
        self.assertIs(action["payload"]["value"], False)
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(compile_changes([change("清除按钮", operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")
        for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
            context = date_host()
            context["canvas"].update(deviceMode=device, layoutMode=layout)
            self.rejected(compile_changes([change("清除按钮", False)], context))
            self.rejected(compile_changes([query], context, "property_query"))
        context = date_host()
        context["capabilities"]["components"]["DatePicker"]["properties"]["allowClear"]["supported"] = False
        self.rejected(compile_changes([change("描述信息", "说明"), change("清除按钮", False)], context), "UNSUPPORTED_PROPERTY")

    def test_uniform_changes_and_undo_keep_existing_protocols(self):
        actions = self.ready(compile_changes([change("清除按钮", False), change("描述信息", "日期说明")], kind="form_changes"))
        self.assertEqual([a["payload"]["property"] for a in actions], ["allowClear", "description"])
        context = date_host()
        context["supportedActionVersions"] = {"form.undo_property_transaction": ["form_property_actions.v1"]}
        context["history"] = {"transactionId": "date-tx", "canUndo": True, "revision": "r1"}
        result = compile_changes([{"capability": "form.property.undo", "slots": {"transaction_id": "date-tx"}}], context, "property_undo")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["kind"], "component_property_undo")
        self.assertEqual(result["actions"][0]["payload"]["transactionId"], "date-tx")
        context["canvas"]["deviceMode"] = "mobile"
        self.rejected(compile_changes([{"capability": "form.property.undo", "slots": {"transaction_id": "date-tx"}}], context, "property_undo"))


class DateConversionPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_user_request_receives_date_names_and_compiles_selected_ir(self):
        host = date_host()
        request = "把日期字段的可选星期改为周一至周五"
        context = SimpleNamespace(inputs=request, context=host, event_publisher=AsyncMock(),
                                  clarification=SimpleNamespace(request=AsyncMock()))
        ir = {"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}},
            change("可选星期", {"enabled": True, "days": ["1", "2", "3", "4", "5"]}),
        ]}
        calls = []

        async def generate(**kwargs):
            calls.append(kwargs)
            return kwargs["compiler"](ir, None)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        prepared = await self.agent.prepare_form_requirement(context)
        context.inputs = prepared["output"]
        confirmed = await self.agent.collect_guidance(context)
        context.inputs = confirmed["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        props = calls[0]["input_data"]["host_context"]["capabilities"]["components"]["DatePicker"]["properties"]
        self.assertEqual(props["disabledDays"]["label"], "可选星期")
        self.assertEqual(props["format"]["options"], [{"value": v, "label": label} for v, label in DATE_FORMATS])
        self.assertEqual(proposal["actions"][0]["payload"]["property"], "disabledDays")


if __name__ == "__main__":
    unittest.main()
