"""Time conversion expectations come from designer metadata, setters and runtime, not registry iteration."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change
import test_output_preview

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")

# sharedProperties.ts + time-picker.meta.ts; name is protected and defaults are paired.
SOURCE_SEMANTICS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
    "relatedField": "选择关联表单字段", "placeholder": "占位提示", "defaultValue": "默认值",
    "format": "格式", "allowClear": "清除按钮", "minuteStep": "分钟步长", "secondStep": "秒步长",
    "minTimeCondition": "最早时间", "maxTimeCondition": "最晚时间",
    # No panel label exists: preserve the runtime key rather than invent a Chinese standard name.
    "hourStep": "hourStep",
}


def object_schema(properties, required):
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def boundary_schema():
    common = {"enabled": {"type": "boolean", "enum": [True]}}
    return {"oneOf": [
        object_schema({**common, "source": {"enum": ["fixed"]}, "fixedValue": {"type": "string"}}, ["enabled", "source", "fixedValue"]),
        object_schema({**common, "source": {"enum": ["field"]}, "fieldName": {"type": "string", "minLength": 1}}, ["enabled", "source", "fieldName"]),
        object_schema({**common, "source": {"enum": ["dynamic"]}, "dynamicMode": {"enum": ["current"]}, "dynamicAnchor": {"enum": ["today"]}}, ["enabled", "source", "dynamicMode", "dynamicAnchor"]),
    ]}


def time_host(*, include_local=False, component="TimePicker"):
    # Synthetic authorization for public compiler tests. Current designer omits the four local-only rules.
    names = list(SOURCE_SEMANTICS)
    if not include_local:
        names = [name for name in names if name not in {"hourStep", "enableCustomTitle", "customTitle", "readOnlyDisplay", "relatedField"}]
    properties = {name: {"operations": ["set", "reset", "clear", "copy", "query"]} for name in names}
    properties["format"].update(valueSchema={"enum": ["HH:mm:ss", "HH:mm"]}, handlerId="temporal-format.v1")
    for name in ("minTimeCondition", "maxTimeCondition"):
        properties[name].update(valueSchema=boundary_schema(), handlerId="temporal-bound.v1")
    return {
        "target": {"schemaId": "time-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": component, "props": {
            "label": "时间", "name": "start_time", "format": "HH:mm:ss", "placeholder": "请选择时间",
            "defaultValueConfig": "undefined", "defaultValue": "", "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False},
        }}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "time-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"],
            "components": {component: {"properties": properties}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    slots = {"result_kind": kind, "request_intent": "other"}
    if kind == "form_fields":
        slots["mode"] = "append"
    return compile_items([{"capability": "proposal.begin", "slots": slots}, *items], context or time_host())


def fixed(value):
    return {"enabled": True, "source": "fixed", "fixedValue": value}


class TimeConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_source_inventory_matches_public_registry_names_and_labels(self):
        rules = COMPONENTS.get_component_rules("TimePicker")
        self.assertEqual(COMPONENTS.property_names("TimePicker"), set(SOURCE_SEMANTICS))
        for semantic, label in SOURCE_SEMANTICS.items():
            with self.subTest(semantic=semantic):
                self.assertEqual(rules.property_metadata(semantic)["label"], label)
                self.assertEqual(rules.canonical_property(label), semantic)
        self.assertEqual(rules.property_metadata("format")["options"], [
            {"value": "HH:mm:ss", "label": "时:分:秒"}, {"value": "HH:mm", "label": "时:分"}])
        self.assertNotIn("disabledDays", COMPONENTS.property_names("TimePicker"))
        self.assertNotIn("hourStep", COMPONENTS.property_names("DatePicker"))

    def test_model_catalog_uses_source_names_and_preserves_permissions(self):
        context = time_host()
        props = context["capabilities"]["components"]["TimePicker"]["properties"]
        props["format"].update(label="日期格式", valueSchema={"enum": ["HH:mm"]})
        original = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["TimePicker"]["properties"]
        for prop in props:
            self.assertEqual(visible[prop]["label"], SOURCE_SEMANTICS[prop])
        self.assertEqual(visible["format"]["options"], [{"value": "HH:mm", "label": "时:分"}])
        self.assertNotIn("hourStep", visible)
        self.assertNotIn("readOnlyDisplay", visible)
        self.assertEqual(context, original)

    def test_explanation_all_source_rules_without_current_value_authorization(self):
        context = time_host()
        context["nodePolicies"]["a"]["canRead"] = False
        for definition in context["capabilities"]["components"]["TimePicker"]["properties"].values():
            definition.update(operations=["set"], readable=False)
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = "private-current-value"
        result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": "时间"}}], context, "component_description")
        self.assertEqual(result["status"], "no_change", result)
        assert_non_executable(self, result)
        for prop, label in SOURCE_SEMANTICS.items():
            self.assertIn(f"`{prop}`", result["summary"])
            self.assertIn(label, result["summary"])
        for term in ("系统时间", "公式", "当前表单", "默认1", "23", "59", "宿主"):
            self.assertIn(term, result["summary"])
        self.assertNotIn("private-current-value", result["summary"])

    def test_format_names_aliases_operations_and_save_locks(self):
        for label in ("格式", "时间格式", "format"):
            actions = self.ready(compile_changes([change(label, "HH:mm")]))
            self.assertEqual(actions[0]["payload"]["property"], "format")
            self.assertEqual(actions[0]["preconditions"]["before"], {"exists": True, "value": "HH:mm:ss"})
            self.assertEqual(actions[0]["display"]["effects"], [])
        for value in ("HH", "hh:mm", "YYYY-MM-DD", True, None):
            self.rejected(compile_changes([change("格式", value)]))
        for source_field_id in ("stored-time", 7):
            context = time_host()
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source_field_id
            self.rejected(compile_changes([change("格式", "HH:mm")], context), "SAVED_PROPERTY_LOCKED")
        context = time_host()
        context["nodePolicies"]["a"].update(saved=True, disabledName=True)
        self.ready(compile_changes([change("格式", "HH:mm")], context))
        self.rejected(compile_changes([change("格式", operation="clear")]), "CLEAR_UNSUPPORTED")

    def test_steps_are_integer_bounded_and_default_to_one(self):
        for prop, maximum in (("hourStep", 23), ("分钟步长", 59), ("秒步长", 59)):
            for value in (1, maximum):
                self.ready(compile_changes([change(prop, value)], time_host(include_local=True)))
            for value in (0, maximum + 1, 1.5, True, "2", None):
                self.rejected(compile_changes([change(prop, value)], time_host(include_local=True)), "INVALID_VALUE")
            self.ready(compile_changes([change(prop, operation="reset")], time_host(include_local=True)))
        self.rejected(compile_changes([change("hourStep", 2)]), "UNSUPPORTED_PROPERTY")
        self.ready(compile_changes([change("format", "HH:mm"), change("secondStep", 10)]))
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "minuteStep"}}
        row = compile_changes([query], kind="property_query")["presentation"]["items"][0]
        self.assertEqual((row["stored"], row["resolvedValue"], row["source"]), ({"exists": False}, 1, "default"))

    def test_clear_button_default_and_explicit_false_are_preserved(self):
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "清除按钮"}}
        row = compile_changes([query], kind="property_query")["presentation"]["items"][0]
        self.assertEqual((row["resolvedValue"], row["source"]), (True, "default"))
        context = time_host()
        context["currentSchema"]["fields"][0]["props"]["allowClear"] = False
        row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
        self.assertEqual(row["stored"], {"exists": True, "value": False})
        self.assertIs(row["resolvedValue"], False)
        for operation in ("set", "reset"):
            self.ready(compile_changes([change("清除按钮", True, operation)], context))
        self.rejected(compile_changes([change("清除按钮", 1)], context), "INVALID_VALUE")

    def test_default_formats_modes_cleanup_and_no_change(self):
        for value in ({"mode": "custom", "value": "00:00:00"}, {"mode": "systemTime"}):
            self.ready(compile_changes([change("默认值", value)]))
        context = time_host()
        del context["currentSchema"]["fields"][0]["props"]["format"]
        self.ready(compile_changes([change("defaultValue", {"mode": "custom", "value": "09:30:00"})], context))
        for value in ({"mode": "custom", "value": "24:00:00"}, {"mode": "custom", "value": "9:30:00"},
                      {"mode": "custom", "value": "09:30"}, {"mode": "custom", "value": ""},
                      {"mode": "custom", "value": 0}, {"mode": "systemDate"}, {"mode": "formula", "value": "NOW()"}):
            self.rejected(compile_changes([change("默认值", value)]))
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(defaultValueConfig="custom", defaultValue="10:00:00")
        for operation in ("clear", "reset"):
            action = self.ready(compile_changes([change("默认值", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
            rules = COMPONENTS.get_component_rules("TimePicker")
            after = rules.after(deepcopy(context["currentSchema"]["fields"][0]), "defaultValue", operation, {}, {})
            node = deepcopy(context["currentSchema"]["fields"][0])
            rules.simulate(node, "defaultValue", after)
            self.assertEqual(node["props"]["defaultValueConfig"], "undefined")
            self.assertNotIn("defaultValue", node["props"])
        props.update(defaultValueConfig="systemTime")
        result = compile_changes([change("默认值", {"mode": "systemTime"})], context)
        self.assertEqual(result["status"], "ready", result)  # removes stale static content
        props.pop("defaultValue")
        self.assertEqual(compile_changes([change("默认值", {"mode": "systemTime"})], context)["status"], "no_change")

    def test_legacy_missing_default_mode_handles_empty_and_static_values(self):
        for value in ("", "   ", None):
            context = time_host()
            props = context["currentSchema"]["fields"][0]["props"]
            props.pop("defaultValueConfig")
            props["defaultValue"] = value
            self.ready(compile_changes([change("format", "HH:mm")], context))
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "defaultValue"}}
            row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
            self.assertEqual(row["stored"]["value"], {"mode": "undefined"})
        context = time_host()
        props = context["currentSchema"]["fields"][0]["props"]
        props.pop("defaultValueConfig")
        props["defaultValue"] = "09:00:00"
        self.rejected(compile_changes([change("format", "HH:mm")], context), "INVALID_DATE")

    def test_format_and_bounds_have_selection_dependencies_and_final_validation(self):
        items = [change("defaultValue", {"mode": "custom", "value": "09:30"}), change("最早时间", fixed("08:00")), change("格式", "HH:mm")]
        context = time_host()
        before = deepcopy(context)
        actions = self.ready(compile_changes(items, context))
        self.assertEqual(actions[0]["dependsOn"], [actions[2]["actionId"]])
        self.assertEqual(actions[1]["dependsOn"], [actions[2]["actionId"]])
        self.assertEqual(context, before)
        items[-1]["slots"]["selected"] = False
        self.rejected(compile_changes(items), "SELECTION_DEPENDENCY")
        context["currentSchema"]["fields"][0]["props"]["minTimeCondition"] = fixed("08:00:00")
        self.rejected(compile_changes([change("格式", "HH:mm")], context), "INVALID_DATE")
        self.ready(compile_changes([change("最早时间", operation="clear"), change("格式", "HH:mm")], context))
        context["currentSchema"]["fields"][0]["props"].update(defaultValueConfig="custom", defaultValue="09:00:00")
        self.rejected(compile_changes([change("最早时间", fixed("10:00:00"))], context), "INVALID_DEFAULT_RANGE")
        context["currentSchema"]["fields"][0]["props"]["maxTimeCondition"] = fixed(42)
        self.rejected(compile_changes([change("最早时间", fixed("08:00:00"))], context), "INVALID_DATE")

    def test_bounds_fixed_dynamic_field_and_invalid_references(self):
        self.ready(compile_changes([change("最早时间", fixed("08:00:00")), change("最晚时间", fixed("18:00:00"))]))
        self.rejected(compile_changes([change("最早时间", fixed("18:00:00")), change("最晚时间", fixed("08:00:00"))]), "INVALID_RANGE")
        current = {"enabled": True, "source": "dynamic", "dynamicMode": "current", "dynamicAnchor": "today"}
        self.ready(compile_changes([change("最早时间", current)]))
        for value in ({**current, "dynamicMode": "before"}, {**current, "dynamicAnchor": "currentWeek"},
                      {**fixed("10:00:00"), "fieldName": "other"}, {"enabled": False, "source": "fixed", "fixedValue": "10:00:00"}):
            self.rejected(compile_changes([change("最早时间", value)]))
        context = time_host()
        source = {"id": "b", "componentName": "TimePicker", "props": {"name": "other"}}
        context["currentSchema"]["fields"].append(source)
        ref = {"enabled": True, "source": "field", "fieldName": "other"}
        self.ready(compile_changes([change("最早时间", ref)], context))
        for name in ("missing", "start_time", ""):
            self.rejected(compile_changes([change("最早时间", {**ref, "fieldName": name})], context))
        source["componentName"] = "DatePicker"
        self.rejected(compile_changes([change("最早时间", ref)], context), "INVALID_REFERENCE")
        source["componentName"] = "TimePicker"
        context["currentSchema"]["fields"].append({**deepcopy(source), "id": "c"})
        self.rejected(compile_changes([change("最早时间", ref)], context), "INVALID_REFERENCE")

    def test_boundary_references_cannot_target_nested_fields_or_id_fallback(self):
        context = time_host()
        source = {"id": "b", "componentName": "TimePicker", "props": {"name": "other"}}
        context["currentSchema"]["fields"].append({"id": "section", "componentName": "Section", "props": {}, "children": [source]})
        self.rejected(compile_changes([change("最早时间", {"enabled": True, "source": "field", "fieldName": "other"})], context), "INVALID_REFERENCE")
        context["currentSchema"]["fields"][-1] = {"id": "b", "componentName": "TimePicker", "props": {}}
        self.rejected(compile_changes([change("最早时间", {"enabled": True, "source": "field", "fieldName": "b"})], context), "INVALID_REFERENCE")

    def test_existing_reference_is_revalidated_when_format_changes(self):
        context = time_host()
        context["currentSchema"]["fields"][0]["props"]["minTimeCondition"] = {"enabled": True, "source": "field", "fieldName": "gone"}
        self.rejected(compile_changes([change("format", "HH:mm")], context), "INVALID_REFERENCE")

    def test_bounds_require_actual_catalog_schema_handler_and_operation(self):
        for missing in ("handlerId", "valueSchema"):
            context = time_host()
            del context["capabilities"]["components"]["TimePicker"]["properties"]["minTimeCondition"][missing]
            self.rejected(compile_changes([change("最早时间", fixed("10:00:00"))], context), "MISSING_COMPOUND_HANDLER")
        for prop in ("format", "minuteStep", "allowClear"):
            context = time_host()
            context["capabilities"]["components"]["TimePicker"]["properties"][prop]["supported"] = False
            self.rejected(compile_changes([change(prop, True)], context), "UNSUPPORTED_PROPERTY")

    def test_legacy_format_shadowing_does_not_claim_an_ineffective_change(self):
        context = time_host()
        props = context["currentSchema"]["fields"][0]["props"]
        props["timeFormat"] = "HH:mm:ss"
        self.rejected(compile_changes([change("格式", "HH:mm")], context), "TIME_FORMAT_SHADOWED")
        props["timeFormat"] = "HH:mm"
        self.rejected(compile_changes([change("默认值", {"mode": "custom", "value": "09:00:00"})], context), "TIME_FORMAT_SHADOWED")
        self.ready(compile_changes([change("description", "说明")], context))
        props["format"] = "HH:mm"
        self.ready(compile_changes([change("默认值", {"mode": "custom", "value": "09:00"})], context))

    def test_range_copy_query_clear_reset_and_source_permissions(self):
        context = time_host()
        source = deepcopy(context["currentSchema"]["fields"][0])
        source.update(id="b")
        source["props"].update(name="other", minTimeCondition=fixed("08:00:00"))
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        self.ready(compile_changes([change("最早时间", operation="copy", source_node_id="b", source_property="最早时间")], context))
        query = {"capability": "form.property.query", "slots": {"node_id": "b", "property": "最早时间"}}
        row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
        self.assertEqual(row["stored"], {"exists": True, "value": fixed("08:00:00")})
        context["currentSchema"]["fields"][0]["props"]["minTimeCondition"] = fixed("09:00:00")
        for operation in ("clear", "reset"):
            self.assertNotIn("value", self.ready(compile_changes([change("最早时间", operation=operation)], context))[0]["payload"])
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(compile_changes([change("最早时间", operation="copy", source_node_id="b")], context))

    def test_modes_and_new_field_slots_stay_restricted(self):
        for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
            context = time_host()
            context["canvas"].update(deviceMode=device, layoutMode=layout)
            self.rejected(compile_changes([change("分钟步长", 5)], context))
        context = time_host()
        context["capabilities"]["components"]["TimePicker"]["writableProps"] = ["label", "name", "required", "placeholder", "format"]
        context["capabilities"]["actions"] = ["form.add_component"]
        result = compile_changes([{"capability": "form.field.define", "slots": {"client_ref": "end", "component_name": "TimePicker", "label": "结束时间", "name": "end_time", "required": False, "format": "HH:mm"}}], context, "form_fields")
        self.rejected(result)

    def test_datepicker_shared_defaults_formats_and_weekday_effects_remain_compatible(self):
        context = time_host(component="DatePicker")
        context["capabilities"]["components"]["DatePicker"]["properties"]["format"]["valueSchema"] = {"enum": ["YYYY-MM-DD", "YYYY"]}
        props = context["currentSchema"]["fields"][0]["props"]
        props["format"] = "YYYY-MM-DD"
        self.ready(compile_changes([change("defaultValue", {"mode": "systemDate"})], context))
        self.ready(compile_changes([change("defaultValue", {"mode": "custom", "value": "2026-11-30"})], context))
        self.rejected(compile_changes([change("defaultValue", {"mode": "systemTime"})], context))
        props["minTimeCondition"] = fixed("2026-01-01")
        self.rejected(compile_changes([change("format", "YYYY")], context), "INVALID_DATE")
        del props["minTimeCondition"]
        action = self.ready(compile_changes([change("format", "YYYY")], context))[0]
        self.assertIn("年/月", str(action["display"]["effects"]))


class TimeConversionModelTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_time_request_reaches_model_with_catalog_and_compiles_public_output(self):
        request = "把时间组件的格式改为时:分，分钟步长设置为5"
        context = SimpleNamespace(inputs=request, context=time_host(), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))

        async def generate(**kwargs):
            data = kwargs["input_data"]
            self.assertEqual(data["user_input"], request)
            self.assertIn("分钟步长", str(data))
            self.assertIn("时:分", str(data))
            return kwargs["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}},
                change("格式", "HH:mm"), change("分钟步长", 5),
            ]}, None)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        prepared = await self.agent.prepare_form_requirement(context)
        context.inputs = prepared["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([a["payload"]["property"] for a in proposal["actions"]], ["format", "minuteStep"])
        context.clarification.request.assert_not_awaited()
