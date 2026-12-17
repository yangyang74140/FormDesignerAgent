"""RangePicker expectations derived from sharedProperties, range meta, setters and renderers."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change

COMPONENTS = load_compiler_module("components")
REGISTRY = load_compiler_module("components.registry")
RANGE = load_compiler_module("components.definitions.RangePicker")
MODEL = load_compiler_module("model_context")
REJECTED = load_compiler_module("components.validation").Rejected

# Independent source inventory: 16 shared panel keys (name protected), 8 range keys,
# with relatedField also composed by common.py and default mode/value paired.
SOURCE_SEMANTICS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
    "relatedField": "选择关联表单字段", "dateFormat": "日期格式", "allowClear": "清除按钮",
    "defaultValue": "默认值", "disabledDays": "可选星期", "minTimeCondition": "最早时间", "maxTimeCondition": "最晚时间",
}
SOURCE_FORMATS = [("YYYY", "年"), ("YYYY-MM", "年-月"), ("YYYY-MM-DD", "年-月-日"),
    ("YYYY-MM-DD HH", "年-月-日 时"), ("YYYY-MM-DD HH:mm", "年-月-日 时:分"), ("YYYY-MM-DD HH:mm:ss", "年-月-日 时:分:秒")]


def obj(properties, required):
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def default_schema():
    return {"oneOf": [obj({"mode": {"enum": ["undefined", "systemDate"]}}, ["mode"]),
        obj({"mode": {"enum": ["custom"]}, "value": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}}, ["mode", "value"])]}


def boundary_schema():
    common = {"enabled": {"type": "boolean", "enum": [True]}}
    return {"oneOf": [
        obj({**common, "source": {"enum": ["fixed"]}, "fixedValue": {"type": "string"}}, ["enabled", "source", "fixedValue"]),
        obj({**common, "source": {"enum": ["field"]}, "fieldName": {"type": "string", "minLength": 1}}, ["enabled", "source", "fieldName"]),
        obj({**common, "source": {"enum": ["dynamic"]}, "dynamicMode": {"enum": ["current"]}, "dynamicAnchor": {"enum": ["today", "currentWeek", "currentMonth", "nextMonth", "currentQuarter", "currentYear"]}}, ["enabled", "source", "dynamicMode", "dynamicAnchor"]),
        obj({**common, "source": {"enum": ["dynamic"]}, "dynamicMode": {"enum": ["before", "after"]}, "dynamicUnit": {"enum": ["day", "week", "month", "quarter", "year"]}, "offsetValue": {"type": "number", "minimum": 0}}, ["enabled", "source", "dynamicMode", "dynamicUnit", "offsetValue"]),
    ]}


def range_host():
    # Synthetic authorization only: current real designer AI catalog has no RangePicker entry.
    properties = {name: {"operations": ["set", "clear", "reset", "copy", "query", "unset"]} for name in SOURCE_SEMANTICS if name != "relatedField"}
    properties["dateFormat"].update(handlerId="test-range-format.v1", valueSchema={"enum": [value for value, _ in SOURCE_FORMATS]})
    properties["defaultValue"].update(handlerId="test-range-default.v1", valueSchema=default_schema())
    properties["disabledDays"].update(handlerId="test-range-weekdays.v1", valueSchema=obj({"enabled": {"type": "boolean"}, "days": {"type": "array", "items": {"enum": [str(i) for i in range(7)]}, "uniqueItems": True}}, ["enabled", "days"]))
    for bound in ("minTimeCondition", "maxTimeCondition"):
        properties[bound].update(handlerId="test-range-bound.v1", valueSchema=boundary_schema())
    return {
        "target": {"schemaId": "range-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": "RangePicker", "props": {
            "label": "日期区间", "name": "period", "dateFormat": "YYYY-MM-DD", "defaultValueConfig": "undefined", "defaultValue": [],
            "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False},
        }}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "test-range.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"],
            "components": {"RangePicker": {"properties": properties}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context or range_host())


def fixed(value):
    return {"enabled": True, "source": "fixed", "fixedValue": value}


class RangeRuleHookTests(unittest.TestCase):
    def setUp(self):
        self.rules = REGISTRY._compose(RANGE)
        self.node = range_host()["currentSchema"]["fields"][0]

    def test_source_inventory_and_format_mapping(self):
        self.assertEqual(set(self.rules.properties), set(SOURCE_SEMANTICS))
        for prop, label in SOURCE_SEMANTICS.items():
            self.assertEqual(self.rules.property_metadata(prop)["label"], label)
            self.assertEqual(self.rules.canonical_property(label), prop)
        self.assertEqual(self.rules.property_metadata("dateFormat")["options"], [{"value": v, "label": label} for v, label in SOURCE_FORMATS])
        for unsupported in ("format", "placeholder", "start", "end", "defaultValueConfig", "hourStep", "isUnique"):
            self.assertNotIn(unsupported, self.rules.properties)

    def test_atomic_default_mode_and_range_preserves_unrelated_state(self):
        self.node["props"]["customData"] = {"keep": [1]}
        for value in ({"mode": "custom", "value": ["2024-02-29", "2024-03-01"]}, {"mode": "systemDate"}, {"mode": "undefined"}):
            self.rules.validate(self.node, "defaultValue", value, range_host()["capabilities"]["components"]["RangePicker"]["properties"]["defaultValue"])
            self.rules.simulate(self.node, "defaultValue", {"exists": True, "value": value})
            self.assertEqual(self.node["props"]["defaultValueConfig"], value["mode"])
            self.assertEqual("defaultValue" in self.node["props"], value["mode"] == "custom")
            self.assertNotIn("start", self.node["props"])
            self.assertNotIn("end", self.node["props"])
            self.assertEqual(self.node["props"]["customData"], {"keep": [1]})

    def test_snapshot_preserves_missing_empty_false_legacy_and_formula(self):
        for props, expected in (({}, {"exists": False}), ({"defaultValue": []}, {"exists": True, "value": {"mode": "undefined"}}),
                ({"defaultValue": None}, {"exists": True, "value": {"mode": "undefined"}}),
                ({"defaultValue": ["2024-02-29", "2024-03-01"]}, {"exists": True, "value": {"mode": "custom", "value": ["2024-02-29", "2024-03-01"]}}),
                ({"defaultValue": {"mode": "formula", "formulaContent": "NOW()"}}, {"exists": True, "value": {"mode": "formula", "value": {"mode": "formula", "formulaContent": "NOW()"}}})):
            self.assertEqual(RANGE.snapshot({"props": props}, "defaultValue"), expected)
        self.assertIsNone(RANGE.snapshot(self.node, "allowClear"))

    def test_direct_hooks_reject_formula_and_remote_association(self):
        with self.assertRaises(REJECTED) as error:
            self.rules.simulate(self.node, "defaultValue", {"exists": True, "value": {"mode": "formula", "value": "NOW()"}})
        self.assertEqual(error.exception.code, "UNSUPPORTED_DEFAULT_MODE")
        with self.assertRaises(REJECTED) as error:
            self.rules.simulate(self.node, "relatedField", {"exists": True, "value": None})
        self.assertEqual(error.exception.code, "DEFERRED_REMOTE_PROPERTY")


class RangeConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_registration_and_properties_only_generation_boundary(self):
        self.assertIn("RangePicker", COMPONENTS.PROPERTY_COMPONENTS)
        self.assertNotIn("RangePicker", COMPONENTS.FLOW_COMPONENTS)
        self.assertEqual(COMPONENTS.COMPONENT_LABELS["RangePicker"], "日期区间")
        self.assertEqual(COMPONENTS.property_names("RangePicker"), set(SOURCE_SEMANTICS))

    def test_model_names_do_not_synthesize_real_permissions(self):
        context = range_host()
        before = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["RangePicker"]["properties"]
        self.assertEqual(context, before)
        for prop, definition in visible.items():
            self.assertEqual(definition["label"], SOURCE_SEMANTICS[prop])
        self.assertNotIn("relatedField", visible)
        context["capabilities"]["components"] = {}
        self.rejected(compile_changes([change("日期格式", "YYYY")], context))

    def test_knowledge_explains_all_rules_without_current_value_read(self):
        context = range_host()
        context["nodePolicies"]["a"]["canRead"] = False
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = "private-default"
        result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": "日期区间"}}], context, "component_description")
        self.assertEqual(result["status"], "no_change", result)
        assert_non_executable(self, result)
        for prop, label in SOURCE_SEMANTICS.items():
            self.assertIn(f"`{prop}`", result["summary"])
            self.assertIn(label, result["summary"])
        for word in ("两", "dateFormat", "系统日期", "公式", "接口", "DatePicker", "PC"):
            self.assertIn(word, result["summary"])
        self.assertNotIn("private-default", result["summary"])

    def test_format_defaults_save_locks_and_no_placeholder_side_effect(self):
        for value, _ in SOURCE_FORMATS:
            context = range_host()
            context["currentSchema"]["fields"][0]["props"]["dateFormat"] = "YYYY-MM-DD HH:mm" if value == "YYYY-MM-DD" else "YYYY-MM-DD"
            actions = self.ready(compile_changes([change("日期格式", value)], context))
            self.assertEqual(actions[0]["payload"]["property"], "dateFormat")
            self.assertEqual(actions[0]["preconditions"]["before"], {"exists": True, "value": context["currentSchema"]["fields"][0]["props"]["dateFormat"]})
        for prop in ("format", "placeholder", "start", "end", "数据库字段名称"):
            self.rejected(compile_changes([change(prop, "x")]))
        for value in ("HH:mm", "YYYY-MM-DD HH:mm:ss.SSS", True, None):
            self.rejected(compile_changes([change("日期格式", value)]))
        for source_field_id in ("stored-range", 7):
            context = range_host()
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source_field_id
            self.rejected(compile_changes([change("日期格式", "YYYY")], context), "SAVED_PROPERTY_LOCKED")
        context = range_host()
        context["nodePolicies"]["a"].update(saved=True, disabledName=True)
        self.ready(compile_changes([change("日期格式", "YYYY")], context))
        node = range_host()["currentSchema"]["fields"][0]
        node["props"].update(placeholder="legacy untouched", disabledDays={"enabled": True, "days": ["1"]})
        COMPONENTS.get_component_rules("RangePicker").simulate(node, "dateFormat", {"exists": True, "value": "YYYY"})
        self.assertIsNone(node["props"]["disabledDays"])
        self.assertEqual(node["props"]["placeholder"], "legacy untouched")

    def test_format_default_and_bounds_validate_final_candidate_in_both_orders(self):
        items = [change("默认值", {"mode": "custom", "value": ["2024-01", "2024-12"]}), change("日期格式", "YYYY-MM"), change("最早时间", fixed("2024-01"))]
        for batch in (items, list(reversed(items))):
            actions = self.ready(compile_changes(batch))
            format_action = next(action for action in actions if action["payload"]["property"] == "dateFormat")
            for action in actions:
                if action != format_action:
                    self.assertIn(format_action["actionId"], action["dependsOn"])
        self.rejected(compile_changes([change("默认值", {"mode": "custom", "value": ["2024-01-01", "2024-12-31"]}), change("日期格式", "YYYY-MM")]))
        missing_dependency = deepcopy(items)
        missing_dependency[1]["slots"]["selected"] = False
        self.rejected(compile_changes(missing_dependency), "SELECTION_DEPENDENCY")

    def test_default_range_types_order_calendar_and_mode_cleanup(self):
        context = range_host()
        before = deepcopy(context)
        self.ready(compile_changes([change("默认值", {"mode": "custom", "value": ["2024-02-29", "2024-02-29"]})], context))
        self.assertEqual(context, before)
        for dates in (["2023-02-29", "2023-03-01"], ["2024-03-01", "2024-02-29"], ["2024-02-29"], [], [None, "2024-03-01"], {"start": "2024-01-01", "end": "2024-01-02"}):
            self.rejected(compile_changes([change("默认值", {"mode": "custom", "value": dates})]))
        for value in ({"mode": "systemTime"}, {"mode": "undefined", "value": []}, {"mode": "custom"}, {"mode": "formula", "value": "NOW()"}):
            self.rejected(compile_changes([change("默认值", value)]))
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(defaultValueConfig="custom", defaultValue=["2024-01-01", "2024-12-31"])
        for operation in ("clear", "reset"):
            action = self.ready(compile_changes([change("默认值", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
        self.ready(compile_changes([change("默认值", {"mode": "systemDate"})], context))
        props.update(defaultValueConfig="systemDate")
        props.pop("defaultValue")
        self.assertEqual(compile_changes([change("默认值", {"mode": "systemDate"})], context)["status"], "no_change")

    def test_date_range_uses_panel_precision_for_fixed_boundaries(self):
        context = range_host()
        context["currentSchema"]["fields"][0]["props"]["dateFormat"] = "YYYY-MM-DD HH:mm"
        self.ready(compile_changes([change("默认值", {"mode": "custom", "value": ["2024-01-01 01:00", "2024-01-02 23:00"]}),
            change("最早时间", fixed("2024-01-01 09:00")), change("最晚时间", fixed("2024-01-02 12:00"))], context))
        self.rejected(compile_changes([change("默认值", {"mode": "custom", "value": ["2023-12-31 23:59", "2024-01-02 23:00"]}), change("最早时间", fixed("2024-01-01 09:00"))], context), "INVALID_DEFAULT_RANGE")
        self.rejected(compile_changes([change("最早时间", fixed("2024-01-03 00:00")), change("最晚时间", fixed("2024-01-02 23:59"))], context), "INVALID_RANGE")

    def test_bound_branches_current_schema_reference_and_no_remote_dependency(self):
        for anchor in ("today", "currentWeek", "currentMonth", "nextMonth", "currentQuarter", "currentYear"):
            self.ready(compile_changes([change("最早时间", {"enabled": True, "source": "dynamic", "dynamicMode": "current", "dynamicAnchor": anchor})]))
        for unit in ("day", "week", "month", "quarter", "year"):
            self.ready(compile_changes([change("最晚时间", {"enabled": True, "source": "dynamic", "dynamicMode": "after", "dynamicUnit": unit, "offsetValue": 0})]))
        context = range_host()
        context["currentSchema"]["fields"].append({"id": "b", "componentName": "DatePicker", "props": {"label": "基准日期", "name": "base_date"}})
        self.ready(compile_changes([change("最早时间", {"enabled": True, "source": "field", "fieldName": "base_date"})], context))
        for name in ("missing", "period", "b"):
            self.rejected(compile_changes([change("最早时间", {"enabled": True, "source": "field", "fieldName": name})], context), "INVALID_REFERENCE")
        context["currentSchema"]["fields"][1]["componentName"] = "RangePicker"
        self.rejected(compile_changes([change("最早时间", {"enabled": True, "source": "field", "fieldName": "base_date"})], context), "INVALID_REFERENCE")
        self.rejected(compile_changes([change("最早时间", {**fixed("2024-01-01"), "fieldName": "extra"})]))

    def test_weekdays_clear_reset_and_format_conflicts(self):
        self.ready(compile_changes([change("可选星期", {"enabled": True, "days": ["1", "0"]})]))
        for value in ({"enabled": True, "days": []}, {"enabled": True, "days": ["1", "1"]}, {"enabled": True, "days": [1]}, {"enabled": True, "days": ["7"]}, ["1"]):
            self.rejected(compile_changes([change("可选星期", value)]))
        self.rejected(compile_changes([change("日期格式", "YYYY"), change("可选星期", {"enabled": True, "days": ["1"]})]))
        for prop in ("disabledDays", "minTimeCondition", "maxTimeCondition"):
            for op in ("clear", "reset"):
                self.ready(compile_changes([change(prop, operation=op)]))

    def test_special_handlers_cannot_be_bypassed_by_clear_or_reset(self):
        for prop in ("dateFormat", "defaultValue", "disabledDays", "minTimeCondition", "maxTimeCondition"):
            for missing in ("handlerId", "valueSchema"):
                context = range_host()
                context["capabilities"]["components"]["RangePicker"]["properties"][prop].pop(missing)
                self.rejected(compile_changes([change(prop, operation="reset")], context), "MISSING_COMPOUND_HANDLER")

    def test_remote_and_formula_refusals_block_whole_batch(self):
        context = range_host()
        context["capabilities"]["components"]["RangePicker"]["properties"]["relatedField"] = {
            "operations": ["set", "clear", "reset"], "remoteMetadataAvailable": True, "handlerId": "test-remote.v1",
            "valueSchema": obj({"fieldId": {"type": "string"}}, ["fieldId"]), "default": None,
        }
        for operation in ("set", "clear", "reset"):
            items = [change("描述信息", "保留该请求"), change("选择关联表单字段", {"fieldId": "fake-id"}, operation)]
            self.rejected(compile_changes(items, context), "DEFERRED_REMOTE_PROPERTY")
        result = compile_changes([change("描述信息", "保留该请求"), change("默认值", {"mode": "formula", "value": "NOW()"})])
        self.rejected(result, "UNSUPPORTED_DEFAULT_MODE")
        self.assertIn("接口", result["summary"])

    def test_operations_read_policy_saved_status_and_common_dependencies(self):
        context = range_host()
        context["capabilities"]["components"]["RangePicker"]["properties"]["allowClear"]["operations"] = ["query"]
        self.rejected(compile_changes([change("清除按钮", False)], context))
        context = range_host()
        context["nodePolicies"]["a"].pop("saved")
        context["nodePolicies"]["a"].pop("disabledName")
        self.ready(compile_changes([change("日期格式", "YYYY")], context))
        for key in ("system", "writable"):
            missing_permission = deepcopy(context)
            missing_permission["nodePolicies"]["a"].pop(key)
            self.rejected(compile_changes([change("日期格式", "YYYY")], missing_permission), "MISSING_NODE_POLICY")
        context = range_host()
        context["nodePolicies"]["a"]["canRead"] = False
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认值"}}
        self.rejected(compile_changes([query], context, "property_query"))
        actions = self.ready(compile_changes([change("自定义标题文字", "有效标题"), change("自定义标题", True)]))
        self.assertIn(actions[1]["actionId"], actions[0]["dependsOn"])
        self.rejected(compile_changes([change("自定义标题文字", "缺少开关")] ))
        self.rejected(compile_changes([change("日期格式", "YYYY"), change("dateFormat", "YYYY-MM")]), "PROPERTY_CONFLICT")

    def test_preserved_existing_values_are_revalidated_and_unrelated_edits_remain_possible(self):
        context = range_host()
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(defaultValueConfig="custom", defaultValue=["2024-01-01", "2024-01-02"])
        self.rejected(compile_changes([change("日期格式", "YYYY")], context))
        props["minTimeCondition"] = {"enabled": True, "source": "field", "fieldName": "missing"}
        self.rejected(compile_changes([change("默认值", {"mode": "custom", "value": ["2024-01-01", "2024-01-03"]})], context), "INVALID_REFERENCE")
        self.ready(compile_changes([change("描述信息", "无关文字不触发日期清理")], context))

    def test_existing_single_value_and_scalar_handlers_cannot_authorize_range(self):
        for prop, handler in (("dateFormat", "temporal-format.v1"), ("defaultValue", "modeled-default.v1"),
                ("minTimeCondition", "temporal-bound.v1"), ("disabledDays", "scalar.v1")):
            for operation in ("set", "reset"):
                context = range_host()
                context["capabilities"]["components"]["RangePicker"]["properties"][prop]["handlerId"] = handler
                value = {"dateFormat": "YYYY", "defaultValue": {"mode": "systemDate"},
                    "minTimeCondition": fixed("2024-01-01"), "disabledDays": {"enabled": True, "days": ["1"]}}[prop]
                self.rejected(compile_changes([change(prop, value, operation)], context), "INCOMPATIBLE_RANGE_HANDLER")

    def test_query_copy_modes_and_common_readonly_false(self):
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "清除按钮"}}
        row = compile_changes([query], kind="property_query")["presentation"]["items"][0]
        self.assertEqual((row["stored"], row["resolvedValue"], row["source"]), ({"exists": False}, True, "default"))
        self.ready(compile_changes([change("只读显示", False)]))
        context = range_host()
        source = deepcopy(context["currentSchema"]["fields"][0])
        source["id"] = "b"
        source["props"].update(name="other_period", defaultValueConfig="custom", defaultValue=["2024-01-01", "2024-12-31"])
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        copy = {"capability": "form.property.change", "slots": {"node_id": "a", "property": "默认值", "operation": "copy", "source_node_id": "b"}}
        action = self.ready(compile_changes([copy], context))[0]
        self.assertEqual(action["payload"]["value"], {"mode": "custom", "value": ["2024-01-01", "2024-12-31"]})
        for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
            context = range_host()
            context["canvas"].update(deviceMode=device, layoutMode=layout)
            self.rejected(compile_changes([change("清除按钮", False)], context))
            self.rejected(compile_changes([query], context, "property_query"))


class RangeConversionModelTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_original_request_model_catalog_and_final_output(self):
        request = "把日期区间改成年-月，默认值设置为2024年1月至12月"
        context = SimpleNamespace(inputs=request, context=range_host(), event_publisher=AsyncMock(),
            clarification=SimpleNamespace(request=AsyncMock()))

        async def generate(**kwargs):
            data = kwargs["input_data"]
            self.assertEqual(data["user_input"], request)
            self.assertIn("日期格式", str(data))
            self.assertIn("年-月", str(data))
            self.assertIn("dateFormat", str(data))
            return kwargs["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}},
                change("日期格式", "YYYY-MM"), change("默认值", {"mode": "custom", "value": ["2024-01", "2024-12"]}),
            ]}, None)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["property"] for action in proposal["actions"]], ["dateFormat", "defaultValue"])
        context.clarification.request.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
