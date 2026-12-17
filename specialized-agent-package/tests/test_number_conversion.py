"""NumberPicker conversion expectations transcribed from designer sources, not rules.

Sources (2026-11-30): number-picker.meta.ts propertyFields/defaultProps,
sharedProperties.ts BASE/LAYOUT/buildValidationFields and property-engine-catalog.ts.
Local authorization fixtures deliberately include leaves absent from the real catalog.
"""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_component_reference import describe
from test_form_field_list import assert_action_draft, assert_non_executable, blank_context, compile_fields
from test_properties import change, host, run

COMPONENTS = load_compiler_module("components")
PROPOSAL = load_compiler_module("proposal")
MODEL = load_compiler_module("model_context")
RULES = COMPONENTS.get_component_rules("NumberPicker")

# 16 shared panel keys, 11 component keys and six numeric validation keys.
SOURCE_TO_SEMANTIC = {
    "label": "label", "enableCustomTitle": "enableCustomTitle", "customTitle": "customTitle",
    "name": None, "extra": "description", "extraType": "descriptionDisplay",
    "edit": "edit", "display": "display", "disableManualEdit": "disableManualEdit",
    "hideTitle": "titleHidden", "readOnlyDisplay": "readOnlyDisplay", "textAlign": "titleAlign",
    "labelPosition": "titlePosition", "size": "size", "required": "required",
    "requiredMessage": "requiredMessage", "placeholder": "placeholder",
    "defaultValueConfig": "defaultValue", "defaultValue": "defaultValue", "precision": "precision",
    "numberType": "numberType", "showAmountInUppercase": "showAmountInUppercase",
    "amountInUppercase": "amountInUppercase", "thousandsSeparator": "thousandsSeparator",
    "step": "step", "innerAfter": "innerAfter", "relatedField": "relatedField",
    "minEnable": "minEnable", "min": "min", "minMessage": "minMessage",
    "maxEnable": "maxEnable", "max": "max", "maxMessage": "maxMessage",
}
EXPECTED_PROPERTIES = frozenset(value for value in SOURCE_TO_SEMANTIC.values() if value) | {"numericRange"}
NUMBER_LABELS = {
    "placeholder": "占位提示", "defaultValue": "默认值", "precision": "小数位数",
    "numberType": "类型", "showAmountInUppercase": "金额大写", "amountInUppercase": "金额大写显示",
    "thousandsSeparator": "千位分隔符", "step": "步长", "innerAfter": "单位",
    "minEnable": "最小值", "min": "最小值数值", "minMessage": "提示内容（最小值）",
    "maxEnable": "最大值", "max": "最大值数值", "maxMessage": "提示内容（最大值）",
    "numericRange": "数值范围",
}
BOUND = {"type": "object", "properties": {
    "value": {"type": "number"}, "message": {"type": "string", "maxLength": 200},
}, "required": ["value"], "additionalProperties": False}
RANGE_SCHEMA = {"type": "object", "properties": {"min": BOUND, "max": BOUND}, "additionalProperties": False}


def number_host(real_catalog=False):
    context = host("NumberPicker")
    definitions = {prop: {"operations": ["set", "clear", "unset", "reset", "copy", "query"]}
                   for prop in EXPECTED_PROPERTIES}
    definitions["numericRange"].update(handlerId="numeric-range.v1", valueSchema=deepcopy(RANGE_SCHEMA), default={})
    if real_catalog:
        # Mirrors actual missing entries and operations; not a deployment assertion.
        for prop in ("enableCustomTitle", "customTitle", "readOnlyDisplay", "relatedField",
                     "minEnable", "min", "minMessage", "maxEnable", "max", "maxMessage"):
            definitions.pop(prop)
        string_clear = {"placeholder", "description", "requiredMessage", "innerAfter", "defaultValue", "numericRange"}
        for prop, definition in definitions.items():
            definition["operations"] = ["set", "clear", "reset"] if prop in string_clear else ["set", "reset"]
        for prop in ("titleAlign", "titlePosition"):
            definitions[prop]["operations"] = ["set", "unset", "reset"]
        definitions["precision"]["valueSchema"] = {"type": "integer", "minimum": 0, "maximum": 10}
        definitions["innerAfter"]["valueSchema"] = {"type": "string", "maxLength": 50}
    context["capabilities"]["components"]["NumberPicker"]["properties"] = definitions
    return context


class NumberConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], ("unsupported", "needs_clarification"), result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def applied(self, context, result):
        node = deepcopy(context["currentSchema"]["fields"][0])
        definitions = context["capabilities"]["components"]["NumberPicker"]["properties"]
        for action in self.ready(result):
            payload = action["payload"]
            prop, op = payload["property"], payload["operation"]
            after = {"exists": True, "value": deepcopy(payload["value"])} if op in ("set", "copy") else RULES.after(node, prop, op, {}, definitions[prop])
            RULES.simulate(node, prop, after)
        return node["props"]

    def explanation(self, **slots):
        result = PROPOSAL.compile_form_proposal(describe(component_name="NumberPicker", **slots), {})["output"]["form_proposal"]
        self.assertEqual(result["status"], "no_change", result)
        assert_non_executable(self, result)
        return result["summary"]

    def test_source_inventory_has_no_missing_or_invented_rules(self):
        self.assertEqual(len(SOURCE_TO_SEMANTIC), 33)
        self.assertEqual(len(EXPECTED_PROPERTIES), 32)
        self.assertEqual(COMPONENTS.property_names("NumberPicker"), EXPECTED_PROPERTIES)
        for prop in EXPECTED_PROPERTIES:
            self.assertTrue(RULES.property_metadata(prop).get("label"), prop)
        for prop in ("rows", "hourStep", "allowClear", "isUnique", "functionFormula", "monitoredFields", "value", "disabled", "name", "id", "identifiers"):
            self.assertNotIn(prop, EXPECTED_PROPERTIES)
            self.rejected(run([change(prop, True)], number_host()))

    def test_all_numeric_labels_aliases_and_options_are_source_based(self):
        for prop, label in NUMBER_LABELS.items():
            with self.subTest(prop=prop):
                metadata = RULES.property_metadata(prop)
                self.assertEqual(metadata["label"], label)
                for name in (prop, label, *metadata["aliases"]):
                    if name != "提示内容":
                        self.assertEqual(RULES.canonical_property(name), prop)
                self.assertIn(f"`{prop}`", self.explanation(property=label))
        self.assertEqual(RULES.property_metadata("numberType")["options"], [
            {"value": "numeric", "label": "数值"}, {"value": "permille", "label": "千分比"},
            {"value": "percent", "label": "百分比"}])
        self.assertEqual(RULES.property_metadata("amountInUppercase")["options"], [
            {"value": "inner", "label": "大写显示在输入框内"}, {"value": "outer", "label": "大写显示在输入框外"}])
        self.rejected(run([change("提示内容", "提示")], number_host()), "AMBIGUOUS_PROPERTY")

    def test_numeric_names_compile_query_and_detect_duplicate_aliases(self):
        for prop, value in (("小数位数", 2), ("类型", "percent"), ("步长", 0), ("单位", "元"),
                            ("金额大写", True), ("千位分隔符", True)):
            with self.subTest(prop=prop):
                result = run([change(prop, value)], number_host())
                self.assertEqual(self.ready(result)[0]["payload"]["property"], RULES.canonical_property(prop))
        self.rejected(run([change("类型", "percent"), change("数字类型", "permille")], number_host()), "PROPERTY_CONFLICT")
        context = number_host()
        context["currentSchema"]["fields"][0]["props"]["innerAfter"] = "元"
        result = run([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "单位"}}], context, "property_query")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["items"][0]["resolvedValue"], "元")

    def test_model_metadata_changes_names_without_synthesizing_authorization(self):
        context = number_host(real_catalog=True)
        definitions = context["capabilities"]["components"]["NumberPicker"]["properties"]
        definitions["numberType"]["valueSchema"] = {"type": "string", "enum": ["numeric", "percent"]}
        before = deepcopy(context)
        model = MODEL.model_host_context(context)["capabilities"]["components"]["NumberPicker"]["properties"]
        self.assertEqual(set(model), set(definitions))
        self.assertEqual(model["numberType"]["label"], "类型")
        self.assertEqual(model["numberType"]["options"], [{"value": "numeric", "label": "数值"}, {"value": "percent", "label": "百分比"}])
        self.assertEqual(model["numericRange"]["operations"], ["set", "clear", "reset"])
        self.assertEqual(context, before)
        for prop in NUMBER_LABELS:
            if prop in definitions:
                self.assertEqual(model[prop]["label"], NUMBER_LABELS[prop])

    def test_knowledge_explains_scale_and_limits_without_current_value_reads(self):
        text = self.explanation()
        for prop in EXPECTED_PROPERTIES:
            self.assertIn(f"`{prop}`", text)
        for phrase in ("100", "1000", "存储值", "步进器", "公式编辑器", "接口", "保存锁", "PC Flow", "200"):
            self.assertIn(phrase, text)
        self.assertIn("当前暂不支持通过 Agent 配置", self.explanation(property="默认值"))
        context = number_host()
        context["nodePolicies"]["a"]["canRead"] = False
        definitions = context["capabilities"]["components"]["NumberPicker"]["properties"]
        definitions["numberType"]["operations"] = ["set"]
        request = describe(component_name="NumberPicker", property="类型")
        result = PROPOSAL.compile_form_proposal(request, context)["output"]["form_proposal"]
        self.assertEqual(result["status"], "no_change", result)
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "类型"}}
        self.rejected(run([query], context, "property_query"))

    def test_zero_defaults_bool_nonfinite_and_legacy_inference(self):
        context = number_host()
        for number in (0, -0.5, 0.125):
            props = self.applied(context, run([change("默认值", {"mode": "custom", "value": number})], context))
            self.assertEqual(props["defaultValue"], number)
            self.assertEqual(props["defaultValueConfig"], "custom")
        for value in (True, "0", None, float("nan"), float("inf"), float("-inf")):
            self.rejected(run([change("defaultValue", {"mode": "custom", "value": value})], context))
        for value in ({"mode": "formula", "value": {"formulaContent": "x"}}, {"mode": "custom"}, {"mode": "undefined", "value": 0}, {"mode": "custom", "value": 1, "extra": 2}):
            self.rejected(run([change("defaultValue", value)], context))
        for value, expected in ((0, {"mode": "custom", "value": 0}), (False, {"mode": "undefined"}), ("0", {"mode": "undefined"}), (None, {"mode": "undefined"})):
            node = {"props": {"defaultValue": value}}
            self.assertEqual(RULES.snapshot(node, "defaultValue"), {"exists": True, "value": expected})

    def test_clear_reset_unset_and_before_keep_distinct_storage(self):
        context = number_host()
        node = context["currentSchema"]["fields"][0]
        node["props"].update(defaultValueConfig="custom", defaultValue=0, innerAfter="元")
        for operation in ("clear", "reset"):
            result = run([change("defaultValue", operation=operation)], context)
            action = self.ready(result)[0]
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": {"mode": "custom", "value": 0}})
            self.assertNotIn("value", action["payload"])
            props = self.applied(context, result)
            self.assertEqual(props["defaultValueConfig"], "undefined")
            self.assertNotIn("defaultValue", props)
            self.assertEqual(self.applied(context, run([change("单位", operation=operation)], context))["innerAfter"], "")
        self.rejected(run([change("defaultValue", operation="unset")], context), "UNSET_UNSUPPORTED")
        for prop in ("step", "precision", "numberType", "amountInUppercase", "min", "max"):
            self.rejected(run([change(prop, operation="clear")], context), "CLEAR_UNSUPPORTED")
        for prop, expected in (("step", 1), ("precision", 0), ("numberType", "numeric"), ("showAmountInUppercase", False), ("thousandsSeparator", False)):
            props = self.applied(context, run([change(prop, operation="reset")], context))
            self.assertEqual(props[prop], expected)

    def test_numeric_scalars_preserve_source_and_catalog_intersection(self):
        context = number_host()
        self.ready(run([change("precision", 2.5)], context))
        self.rejected(run([change("precision", 2.5)], number_host(real_catalog=True)))
        for prop, values in (("precision", (-1, 11, True, "2", float("inf"))),
                             ("step", (-1, True, "1", float("nan"))),
                             ("numberType", ("percentage", "permil", 1)),
                             ("innerAfter", (None, 1)), ("thousandsSeparator", (1, "true"))):
            for value in values:
                with self.subTest(prop=prop, value=value):
                    self.rejected(run([change(prop, value)], context))
        self.ready(run([change("step", 0)], context))
        self.rejected(run([change("innerAfter", "元" * 51)], number_host(real_catalog=True)))
        self.ready(run([change("innerAfter", "元" * 51)], context))

    def test_uppercase_dependency_and_non_numeric_configuration_is_preserved(self):
        self.rejected(run([change("金额大写显示", "inner")], number_host()), "PROPERTY_CONDITION_UNMET")
        result = run([change("金额大写显示", "inner"), change("金额大写", True), change("类型", "percent")], number_host())
        actions = self.ready(result)
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        props = self.applied(number_host(), result)
        self.assertTrue(props["showAmountInUppercase"])
        self.assertEqual(props["numberType"], "percent")
        self.rejected(run([change("amountInUppercase", "inner"), change("showAmountInUppercase", True, selected=False)], number_host()), "SELECTION_DEPENDENCY")

    def test_grouped_range_clears_exact_keys_and_validates_final_defaults(self):
        context = number_host()
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(numberType="percent", minEnable=True, min=-2, minMessage="旧下界", maxEnable=True, max=20, maxMessage="旧上界", defaultValueConfig="custom", defaultValue=0)
        value = {"min": {"value": 0, "message": "不可为负"}, "max": {"value": 0.5}}
        original = deepcopy(context)
        result = run([change("数值范围", value)], context)
        applied = self.applied(context, result)
        self.assertEqual(applied["min"], 0)
        self.assertEqual(applied["max"], 0.5)
        self.assertNotIn("maxMessage", applied)
        self.assertEqual(context, original)
        for operation in ("clear", "reset"):
            applied = self.applied(context, run([change("numericRange", operation=operation)], context))
            self.assertFalse(applied["minEnable"])
            self.assertFalse(applied["maxEnable"])
            for key in ("min", "max", "minMessage", "maxMessage"):
                self.assertNotIn(key, applied)
        for value in ({"min": {"value": True}}, {"min": {"value": float("inf")}}, {"min": {"message": "缺值"}}, {"min": {"value": 0, "extra": 1}}, {"min": {"value": 0, "message": "x" * 201}}, {"min": {"value": 2}, "max": {"value": 1}}):
            self.rejected(run([change("numericRange", value)], context))
        self.rejected(run([change("numericRange", {"min": {"value": 0.1}})], context), "INVALID_DEFAULT_RANGE")
        for items in ([change("numericRange", {"max": {"value": 0.5}}), change("defaultValue", {"mode": "custom", "value": 1})],
                      [change("defaultValue", {"mode": "custom", "value": 1}), change("numericRange", {"max": {"value": 0.5}})]):
            self.rejected(run(items, context), "INVALID_DEFAULT_RANGE")

    def test_range_final_dependencies_and_unselected_changes_cannot_invalidate_subset(self):
        context = number_host()
        context["currentSchema"]["fields"][0]["props"].update(minEnable=True, min=1)
        result = run([change("defaultValue", {"mode": "custom", "value": 0}), change("numericRange", {"min": {"value": 0}})], context)
        actions = self.ready(result)
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        self.rejected(run([change("defaultValue", {"mode": "custom", "value": 0}), change("numericRange", {"min": {"value": 0}}, selected=False)], context), "SELECTION_DEPENDENCY")
        legacy = number_host()
        legacy["currentSchema"]["fields"][0]["props"].update(defaultValue=20)
        legacy["currentSchema"]["fields"][0]["props"].pop("defaultValueConfig")
        self.rejected(run([change("numericRange", {"max": {"value": 10}})], legacy), "INVALID_DEFAULT_RANGE")
        for key, value in (("minEnable", True), ("maxEnable", True)):
            self.rejected(run([change(key, value)], number_host()))
        self.rejected(run([change("minMessage", "x" * 201), change("minEnable", True), change("min", 0)], number_host()))
        result = run([change("minEnable", True), change("min", 0)], number_host())
        actions = self.ready(result)
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        for props in ({"minEnable": True, "min": True}, {"minEnable": True, "min": float("inf")}, {"defaultValueConfig": "custom", "defaultValue": False}):
            context = number_host()
            context["currentSchema"]["fields"][0]["props"].update(props)
            self.rejected(run([change("numericRange", {"min": {"value": 0}})], context)) if "defaultValue" in props else self.rejected(run([change("defaultValue", {"mode": "custom", "value": 0})], context))

    def test_saved_lock_authorization_and_real_host_gaps_remain_explicit(self):
        for prop, value in (("小数位数", 2), ("类型", "percent")):
            for source_field_id in ("stored-number", 7):
                with self.subTest(property=prop, source_field_id=source_field_id):
                    context = number_host()
                    context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source_field_id
                    for operation in ("set", "reset", "unset"):
                        self.rejected(run([change(prop, value, operation=operation)], context), "SAVED_PROPERTY_LOCKED")
            for flags in ({}, {"saved": True, "disabledName": True}):
                with self.subTest(property=prop, flags=flags):
                    context = number_host()
                    context["nodePolicies"]["a"] = {"system": False, "writable": True, **flags}
                    self.ready(run([change(prop, value)], context))
            context = number_host()
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = []
            self.rejected(run([change(prop, value)], context), "FIELD_BINDING_UNKNOWN")
            context = number_host()
            context["nodePolicies"]["a"] = {"canModify": True, "allowedProperties": list(EXPECTED_PROPERTIES)}
            self.ready(run([change(prop, value)], context))
            for key in ("canModify", "allowedProperties"):
                missing_permission = deepcopy(context)
                missing_permission["nodePolicies"]["a"].pop(key)
                self.rejected(run([change(prop, value)], missing_permission), "MISSING_NODE_POLICY")
        context = number_host(real_catalog=True)
        for prop, value in (("customTitle", "新"), ("readOnlyDisplay", True), ("minEnable", True), ("relatedField", {})):
            self.rejected(run([change(prop, value)], context), "UNSUPPORTED_PROPERTY")
        context["capabilities"]["components"]["NumberPicker"]["properties"]["step"]["supported"] = False
        self.rejected(run([change("步长", 2)], context), "UNSUPPORTED_PROPERTY")
        for metadata in ({}, {"handlerId": "numeric-range.v1"}, {"valueSchema": RANGE_SCHEMA}):
            context = number_host()
            context["capabilities"]["components"]["NumberPicker"]["properties"]["numericRange"] = {"operations": ["set"], **metadata}
            self.rejected(run([change("numericRange", {"min": {"value": 0}})], context), "MISSING_COMPOUND_HANDLER")
        context = number_host()
        context["capabilities"]["components"]["NumberPicker"]["properties"]["step"]["serviceAvailable"] = False
        self.ready(run([change("step", 2)], context))

    def test_copy_uses_real_source_state_and_real_catalog_rejects_copy(self):
        context = number_host()
        source = deepcopy(context["currentSchema"]["fields"][0])
        source.update(id="b")
        source["props"].update(name="other", innerAfter="kg")
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        result = run([change("单位", operation="copy", source_node_id="b", source_property="单位")], context)
        action = self.ready(result)[0]
        self.assertEqual(action["payload"]["value"], "kg")
        self.assertEqual(action["payload"]["sourceProperty"], "innerAfter")
        self.assertEqual(action["payload"]["sourceSnapshot"]["stored"], {"exists": True, "value": "kg"})
        self.rejected(run([change("单位", operation="copy", source_node_id="b")], number_host(real_catalog=True)), "OPERATION_UNSUPPORTED")
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(run([change("单位", operation="copy", source_node_id="b")], context))

    def test_public_proposal_entry_and_field_ir_do_not_accept_extra_numeric_slots(self):
        context = number_host(real_catalog=True)
        ir = {"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "summary": "修改数字类型"}},
            change("类型", "percent"),
        ]}
        compiled = PROPOSAL.compile_form_proposal(ir, context)["output"]["form_proposal"]
        self.assertEqual(self.ready(compiled)[0]["payload"]["property"], "numberType")
        field = {"client_ref": "amount", "component_name": "NumberPicker", "label": "金额", "name": "amount", "required": False}
        for prop, value in (("precision", 2), ("step", 0.1), ("defaultValue", {"mode": "custom", "value": 0}), ("numberType", "percent"), ("innerAfter", "元")):
            with self.subTest(prop=prop):
                self.rejected(compile_fields([{**field, prop: value}], blank_context()))
        self.assertEqual(compile_fields([field], blank_context())["status"], "ready")

    def test_raw_host_props_cannot_expand_numeric_panel_scope(self):
        def compile_raw(action, payload, context):
            return PROPOSAL.compile_form_proposal({"plan_items": [
                {"capability": "proposal.begin", "slots": {"result_kind": "form_actions"}},
                {"capability": action, "slots": {"payload": payload}},
            ]}, context)["output"]["form_proposal"]

        for creation in (False, True):
            for prop, value in (("style", {"height": 20}), ("height", 20), ("value", 1),
                                ("precision", 2), ("minEnable", True), ("relatedField", {}),
                                ("functionFormula", {})):
                with self.subTest(creation=creation, prop=prop):
                    context = number_host(real_catalog=True)
                    context["capabilities"]["actions"] = ["form.add_component", "form.update_component"]
                    metadata = context["capabilities"]["components"]["NumberPicker"]
                    metadata["writableProps"] = ["label", "required", "placeholder", prop]
                    metadata["create"] = {"writableProps": ["label", "name", "required", "placeholder", prop]}
                    action = "form.add_component" if creation else "form.update_component"
                    payload = {"clientRef": "amount", "componentName": "NumberPicker", "props": {"label": "金额", "name": "amount", prop: value}, "target": {"kind": "root"}} if creation else {"nodeId": "a", "changes": {prop: value}}
                    result = compile_raw(action, payload, context)
                    self.rejected(result, "UNSUPPORTED_PROPERTY")
        context = number_host(real_catalog=True)
        metadata = context["capabilities"]["components"]["NumberPicker"]
        metadata["writableProps"] = ["label", "required", "placeholder", "style", "precision", "relatedField"]
        metadata["create"] = {"writableProps": ["label", "name", "required", "placeholder", "style", "precision"]}
        original = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["NumberPicker"]
        self.assertEqual(visible["writableProps"], ["label", "required", "placeholder"])
        self.assertEqual(visible["create"]["writableProps"], ["label", "name", "required", "placeholder"])
        self.assertEqual(context, original)
        context["capabilities"]["actions"] = ["form.update_component"]
        payload = {"nodeId": "a", "changes": {"placeholder": "请输入金额"}}
        self.assertEqual(compile_raw("form.update_component", payload, context)["status"], "ready")

    def test_expanded_host_metadata_cannot_add_numeric_properties(self):
        context = number_host()
        definitions = context["capabilities"]["components"]["NumberPicker"]["properties"]
        extras = {"style": {"height": 20}, "height": 20, "value": 1, "disabled": True,
                  "functionFormula": {}, "monitoredFields": [], "isUnique": True}
        for prop in extras:
            definitions[prop] = {"operations": ["set", "query"], "handlerId": "test-only.v1",
                                 "valueSchema": {"type": "object" if isinstance(extras[prop], dict) else "array" if isinstance(extras[prop], list) else "boolean" if type(extras[prop]) is bool else "number"}}
        original = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["NumberPicker"]["properties"]
        self.assertEqual(set(visible), EXPECTED_PROPERTIES - {"relatedField"})
        self.assertEqual(context, original)
        for prop, value in extras.items():
            with self.subTest(prop=prop):
                self.rejected(run([change("步长", 2), change(prop, value)], context), "UNSUPPORTED_PROPERTY")

    def test_no_change_and_stored_zero_are_preserved(self):
        context = number_host()
        context["currentSchema"]["fields"][0]["props"].update(step=0, defaultValueConfig="custom", defaultValue=0)
        for prop, value in (("step", 0), ("defaultValue", {"mode": "custom", "value": 0})):
            result = run([change(prop, value)], context)
            self.assertEqual(result["status"], "no_change", result)
            assert_non_executable(self, result)

    def test_all_four_modes_keep_semantic_operations_pc_flow_only(self):
        for device, layout, allowed in (("pc", "flow", True), ("pc", "grid", False), ("mobile", "flow", False), ("mobile", "grid", False)):
            context = number_host()
            context["canvas"].update(deviceMode=device, layoutMode=layout)
            result = run([change("step", 2)], context)
            self.ready(result) if allowed else self.rejected(result)
            description = PROPOSAL.compile_form_proposal(describe(component_name="NumberPicker"), context)["output"]["form_proposal"]
            self.assertEqual(description["status"], "no_change", description)


if __name__ == "__main__":
    unittest.main()
