"""Source-derived RichText/SerialNo/Calculate rules through the public compiler.

The catalog below is test authorization. The inspected real host lacks these
three property catalogs and handlers; these fixtures do not claim host support.
"""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change, host

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
COMMON = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示", "disableManualEdit": "禁止手工编辑",
    "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示", "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
}
SOURCE_PROPERTIES = {
    "RichText": {**COMMON, "placeholder": "占位提示", "defaultValue": "默认值", "contentHeight": "内容高度", "autoHeight": "允许高度自撑", "autoFocus": "自动获取光标", "pasteConfig": "粘贴设置", "enableLinkParser": "识别链接", "functionFormula": "函数公式"},
    "SerialNo": {**COMMON, "numberingOptionType": "编号选项", "numberingOptionComponent": "选项组件（编号选项）", "dateOptionComponent": "日期选项", "dateOptionType": "日期组件（日期选项）", "dateRuleType": "日期规则", "repeatCycle": "重复周期", "numberOfDigits": "编号位数", "startingNumber": "起始编号", "connector": "连接符", "prefixConditions": "前缀", "suffixConditions": "后缀", "functionFormula": "函数公式"},
    "Calculate": {**{key: value for key, value in COMMON.items() if key not in {"required", "requiredMessage", "edit", "disableManualEdit", "readOnlyDisplay"}}, "precision": "小数位数", "showAmountInUppercase": "金额大写", "amountInUppercase": "大写显示位置", "amountInUppercaseInnerMode": "大写在输入框内时", "thousandsSeparator": "千分位", "monitoredType": "监控类型", "monitoredFields": "监控字段", "functionFormula": "函数公式"},
}
COMPOUND = {
    "RichText": {"defaultValue"},
    "SerialNo": {"numberingOptionComponent", "dateOptionComponent", "dateOptionType", "dateRuleType", "numberOfDigits", "prefixConditions", "suffixConditions"},
    "Calculate": set(),
}


def fixture(component="RichText"):
    context = host(component)
    context["currentSchema"]["fields"][0]["props"] = {"name": "value", "label": "字段", "access": {"required": False, "editable": True, "visible": True, "forbidManualInput": False}}
    definitions = context["capabilities"]["components"][component]["properties"]
    rules = COMPONENTS.get_component_rules(component)
    for prop, definition in definitions.items():
        definition["handlerId"] = "test-only-" + component.lower() + ".v1" if prop in COMPOUND[component] else "scalar.v1"
        definition["valueSchema"] = rules.intrinsic_schema(prop) or {"type": "object", "properties": {}, "additionalProperties": False}
    return context


def request(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context if context is not None else fixture())


def add_source(context, component="DatePicker", name="date", label="日期", node_id="b"):
    node = {"id": node_id, "componentName": component, "props": {"label": label, "name": name}}
    context["currentSchema"]["fields"].append(node)
    return node


class RichNumberCalculationTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def apply(self, context, items):
        actions = self.ready(request(items, context))
        node = deepcopy(context["currentSchema"]["fields"][0])
        rules = COMPONENTS.get_component_rules(node["componentName"])
        for action in actions:
            payload = action["payload"]
            self.assertEqual(action["preconditions"]["before"], rules.snapshot(context["currentSchema"]["fields"][0], payload["property"]))
            after = {"exists": True, "value": payload["value"]} if payload["operation"] in {"set", "copy"} else rules.after(node, payload["property"], payload["operation"], {}, context["capabilities"]["components"][node["componentName"]]["properties"][payload["property"]])
            rules.simulate(node, payload["property"], after)
        return node, actions

    def test_independent_source_inventory_names_and_model_metadata(self):
        for component, expected in SOURCE_PROPERTIES.items():
            self.assertEqual(COMPONENTS.property_names(component), set(expected))
            context = fixture(component)
            before = deepcopy(context)
            model = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            rules = COMPONENTS.get_component_rules(component)
            for prop, label in expected.items():
                with self.subTest(component=component, prop=prop):
                    self.assertEqual(rules.canonical_property(label), prop)
                    self.assertEqual(model[prop]["label"], label)
            self.assertEqual(before, context)
        self.assertEqual(COMPONENTS.get_component_rules("Calculate").property_metadata("precision")["options"], [{"value": v, "label": str(v)} for v in range(16)])
        self.assertEqual(COMPONENTS.get_component_rules("RichText").property_metadata("pasteConfig")["options"], [{"value": "original", "label": "保留源格式"}, {"value": "clean", "label": "不保留格式"}, {"value": "text", "label": "只粘贴文本"}])

    def test_every_source_label_and_key_share_public_query_identity(self):
        for component, expected in SOURCE_PROPERTIES.items():
            context = fixture(component)
            context["resolvedProperties"] = {"a": {prop: {"stored": {"exists": False}, "source": "default", "resolvedValue": None} for prop in expected}}
            for prop, label in expected.items():
                rows = []
                for name in (prop, label):
                    result = request([{"capability": "form.property.query", "slots": {"node_id": "a", "property": name}}], context, "property_query")
                    self.assertEqual(result["status"], "ready", result)
                    rows.append(result["presentation"]["items"][0])
                self.assertEqual(rows[0], rows[1])
                self.assertEqual(rows[0]["property"], prop)

    def test_richtext_ordinary_static_configuration_and_no_input_mutation(self):
        context = fixture()
        context["currentSchema"]["fields"][0]["value"] = "当前业务值"
        before = deepcopy(context)
        node, actions = self.apply(context, [change("默认值", "<p>静态正文</p>"), change("内容高度", 0), change("允许高度自撑", True), change("自动获取光标", True), change("粘贴设置", "clean"), change("识别链接", False)])
        self.assertEqual(context, before)
        self.assertEqual(node["value"], "当前业务值")
        self.assertEqual(node["props"]["defaultValue"], "<p>静态正文</p>")
        self.assertNotIn("defaultValueConfig", node["props"])
        self.assertEqual(node["props"]["contentHeight"], 0)
        self.assertEqual(actions[-1]["payload"]["value"], False)
        for prop, values in {"内容高度": [-1, True, "300px", float("inf")], "默认值": [{"mode": "custom", "value": "正文"}, False, []], "粘贴设置": ["保留源格式", "html", {}], "允许高度自撑": [1, "true"]}.items():
            for value in values:
                self.rejected(request([change(prop, value)]))
        cleared, _ = self.apply(context, [change("默认值", "<p><br></p>")])
        self.assertEqual(cleared["props"]["defaultValue"], "")
        self.rejected(request([change("默认值", "__FORMULA__SUM(A)")] ), "RICHTEXT_CONFIGURATION_DEFERRED")
        for flags in ({"defaultValueConfig": "undefined"}, {"enableDefaultValue": False}):
            flagged_context = deepcopy(context)
            flagged_context["currentSchema"]["fields"][0]["props"].update(flags)
            self.rejected(request([change("默认值", "内容")], flagged_context), "RICHTEXT_DEFAULT_SHADOWED")
            self.ready(request([change("默认值", operation="clear")], flagged_context))
        context["currentSchema"]["fields"][0]["props"]["defaultValueConfig"] = "formula"
        self.rejected(request([change("默认值", "内容")], context), "RICHTEXT_DEFAULT_SHADOWED")

    def test_compound_handlers_and_clear_reset_cannot_bypass(self):
        for component, prop, value in (("RichText", "defaultValue", "正文"), ("SerialNo", "prefixConditions", [{"type": "constant", "value": "前缀"}]), ("SerialNo", "dateRuleType", "year"), ("SerialNo", "numberOfDigits", "3")):
            for op in ("set", "clear", "reset", "unset"):
                context = fixture(component)
                context["capabilities"]["components"][component]["properties"][prop]["handlerId"] = "scalar.v1"
                self.rejected(request([change(prop, value, op)], context), "MISSING_COMPOUND_HANDLER")
            context = fixture(component)
            context["capabilities"]["components"][component]["properties"][prop].pop("valueSchema")
            self.rejected(request([change(prop, value)], context), "MISSING_COMPOUND_HANDLER")
        context = fixture()
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = "正文"
        for op in ("clear", "reset"):
            node, actions = self.apply(context, [change("默认值", operation=op)])
            self.assertEqual(node["props"]["defaultValue"], "")
            self.assertNotIn("value", actions[0]["payload"])
        self.rejected(request([change("默认值", operation="unset")], context), "UNSET_UNSUPPORTED")

    def test_numbering_digits_atomic_clamp_and_explicit_final_start_dependencies(self):
        context = fixture("SerialNo")
        context["currentSchema"]["fields"][0]["props"].update(numberOfDigits="5", startingNumber=99999, connector="-")
        node, actions = self.apply(context, [change("编号位数", "2")])
        self.assertEqual(node["props"]["startingNumber"], 99)
        self.assertEqual(actions[0]["preconditions"]["before"], {"exists": True, "value": {"numberOfDigits": "5", "startingNumber": 99999}})
        node, actions = self.apply(context, [change("编号位数", "2"), change("起始编号", 50.5), change("连接符", "")])
        self.assertEqual(node["props"]["startingNumber"], 50.5)
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(request([change("编号位数", "2", selected=False), change("起始编号", 50)], context), "SELECTION_DEPENDENCY")
        self.rejected(request([change("起始编号", 50), change("编号位数", "1")], context), "SEMANTIC_CONFLICT")
        for prop, value in (("编号位数", 5), ("编号位数", "11"), ("起始编号", 100000), ("起始编号", True)):
            self.rejected(request([change(prop, value)], context))

    def test_numbering_local_sources_and_final_candidate_type_checks(self):
        context = fixture("SerialNo")
        source = add_source(context)
        option = add_source(context, "SelectSingle", "choice", "选项", "c")
        before = deepcopy(context)
        node, actions = self.apply(context, [change("选项组件（编号选项）", "choice"), change("编号选项", "option"), change("日期组件（日期选项）", "date"), change("日期选项", "dateComponent")])
        self.assertEqual(context, before)
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.assertEqual(actions[3]["dependsOn"], [actions[2]["actionId"]])
        self.assertEqual(node["props"]["dateOptionType"], "date")
        self.assertEqual(source, context["currentSchema"]["fields"][1])
        self.assertEqual(option, context["currentSchema"]["fields"][2])
        title_context = deepcopy(context)
        input_context = host("Input")
        title_context["capabilities"]["components"]["DatePicker"] = input_context["capabilities"]["components"]["Input"]
        title_context["nodePolicies"]["b"] = deepcopy(title_context["nodePolicies"]["a"])
        renamed = change("字段标题", "新日期", node_id="b")
        self.rejected(request([renamed, change("前缀", [{"type": "date", "label": "新日期", "value": ""}])], title_context), "SERIAL_REFERENCE_BATCH_CONFLICT")
        for prop, value in (("选项组件（编号选项）", "date"), ("日期组件（日期选项）", "choice"), ("日期组件（日期选项）", "b"), ("日期组件（日期选项）", "value"), ("日期选项", "dateComponent")):
            self.rejected(request([change(prop, value)], context), "INVALID_SERIAL_REFERENCE")
        self.rejected(request([change("选项组件（编号选项）", "choice", selected=False), change("编号选项", "option")], context), "SELECTION_DEPENDENCY")
        add_source(context, "DatePicker", "date", "重复日期", "d")
        self.rejected(request([change("日期组件（日期选项）", "date")], context), "INVALID_SERIAL_REFERENCE")

    def test_numbering_cycle_linkage_and_order(self):
        context = fixture("SerialNo")
        context["currentSchema"]["fields"][0]["props"].update(dateOptionComponent="systemDate", dateRuleType="yearMonthDay", repeatCycle="day")
        node, actions = self.apply(context, [change("日期规则", "year")])
        self.assertNotIn("repeatCycle", node["props"])
        self.assertEqual(actions[0]["preconditions"]["before"], {"exists": True, "value": {"dateRuleType": "yearMonthDay", "repeatCycle": "day"}})
        node, actions = self.apply(context, [change("日期规则", "year"), change("重复周期", "year")])
        self.assertEqual(node["props"]["repeatCycle"], "year")
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(request([change("日期规则", "year"), change("重复周期", "month")], context), "INVALID_SERIAL_CYCLE")
        self.rejected(request([change("重复周期", "year"), change("日期规则", "year")], context), "SEMANTIC_CONFLICT")
        self.rejected(request([change("日期规则", "year", selected=False), change("重复周期", "year")], context), "SELECTION_DEPENDENCY")
        node, _ = self.apply(context, [change("重复周期", operation="clear")])
        self.assertEqual(node["props"]["repeatCycle"], "")

    def test_numbering_conditions_bounded_local_references_and_cycles(self):
        context = fixture("SerialNo")
        add_source(context, "Input", "title", "标题")
        valid = [{"type": "常量", "label": "常量", "value": "单据"}, {"type": "title", "label": "标题", "value": ""}]
        node, _ = self.apply(context, [change("前缀", valid)])
        self.assertEqual(node["props"]["prefixConditions"][0]["type"], "constant")
        self.assertEqual(valid[0]["type"], "常量")
        invalid = [[], [{"type": "constant", "value": "a"}] * 3, [{"type": "constant", "value": 1}], [{"type": "constant", "value": "x", "unknown": True}], [{"type": "title", "label": "伪造", "value": ""}], [{"type": "missing", "label": "未知", "value": ""}], [{"type": "value", "label": "自己", "value": ""}], [{"type": "title", "label": "标题", "value": "override"}]]
        for value in invalid:
            self.rejected(request([change("前缀", value)], context))
        other = add_source(context, "SerialNo", "other", "其他编号", "c")
        other["props"]["prefixConditions"] = [{"type": "value", "label": "字段", "value": ""}]
        self.rejected(request([change("前缀", [{"type": "other", "label": "其他编号", "value": ""}])], context), "INVALID_SERIAL_REFERENCE")
        context["currentSchema"]["fields"].append({"id": "sub", "componentName": "CustomSubForm", "children": [{"id": "nested", "componentName": "Input", "props": {"name": "nested", "label": "子表"}}], "props": {"name": "sub"}})
        self.rejected(request([change("前缀", [{"type": "nested", "label": "子表", "value": ""}])], context), "INVALID_SERIAL_REFERENCE")

    def test_calculation_static_display_conditions_and_saved_policy(self):
        context = fixture("Calculate")
        context["currentSchema"]["fields"][0]["props"]["functionFormula"] = {"formulaContent": "existing"}
        context["nodePolicies"]["a"]["saved"] = True
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-calculation"
        node, actions = self.apply(context, [change("小数位数", 15), change("金额大写", True), change("大写显示位置", "inner"), change("大写在输入框内时", "uppercaseOnly"), change("千分位", True)])
        self.assertEqual(node["props"]["precision"], 15)
        self.assertIn(actions[1]["actionId"], actions[3]["dependsOn"])
        self.assertIn(actions[2]["actionId"], actions[3]["dependsOn"])
        self.assertEqual(node["props"]["functionFormula"], {"formulaContent": "existing"})
        for prop, value in (("小数位数", 15.5), ("小数位数", "2"), ("小数位数", -1), ("大写显示位置", "内部"), ("大写在输入框内时", "both")):
            self.rejected(request([change(prop, value)], context))
        self.rejected(request([change("金额大写", True), change("大写在输入框内时", "uppercaseOnly")], context), "PROPERTY_CONDITION_UNMET")
        context["nodePolicies"]["a"]["lockedProperties"] = ["precision"]
        self.rejected(request([change("小数位数", 3)], context), "PROPERTY_READ_ONLY")
        for prop in ("required", "requiredMessage", "edit", "disableManualEdit", "readOnlyDisplay", "defaultValue", "relatedField"):
            self.rejected(request([change(prop, True)], context), "UNSUPPORTED_PROPERTY")

    def test_all_deferred_operations_and_raw_bypasses_reject_atomically(self):
        for component, props in {"RichText": ("functionFormula",), "SerialNo": ("functionFormula",), "Calculate": ("monitoredType", "monitoredFields", "functionFormula")}.items():
            context = fixture(component)
            for prop in props:
                for op in ("set", "clear", "unset", "reset", "copy"):
                    item = change(prop, {"formulaContent": "manual", "id": "invented"}, op, **({"source_node_id": "a"} if op == "copy" else {}))
                    self.rejected(request([change("字段标题", "已改"), item], context), component.upper() + "_CONFIGURATION_DEFERRED")
            context["capabilities"]["actions"] = ["form.update_component"]
            context["capabilities"]["supportedActionVersions"] = ["1.0", "form_change_actions.v1"]
            context["capabilities"]["components"][component]["writableProps"] = ["functionFormula", "monitoredFields", "defaultValue", "precision"]
            raw = {"capability": "form.update_component", "slots": {"payload": {"nodeId": "a", "changes": {"functionFormula": {"formulaContent": "manual"}}}}}
            result = compile_items([{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "request_intent": "other", "mode": "append"}}, raw], context)
            self.rejected(result)
        for component in SOURCE_PROPERTIES:
            self.rejected(request([change("数据库字段名称", "renamed")], fixture(component)), "FORBIDDEN_PROPERTY")
            self.rejected(request([change("relatedField", {"fieldId": "invented"})], fixture(component)), "UNSUPPORTED_PROPERTY")

    def test_generic_formula_action_cannot_bypass_component_deferral(self):
        targets = ({"nodeId": "a"}, {"fieldId": "a"}, {"useSelection": True}, {"targetFieldId": "a"}, {"fieldRef": "a"})
        formulas = ({"formulaContent": "manual"}, {"function": "SUM"}, {"id": "invented", "formulaContent": "manual"})
        for component in SOURCE_PROPERTIES:
            context = fixture(component)
            context["capabilities"]["actions"] = ["form.set_formula"]
            context["capabilities"]["supportedActionVersions"] = ["form_change_actions.v1"]
            context["capabilities"]["functions"] = ["SUM"]
            before = deepcopy(context)
            for target in targets:
                for formula in formulas:
                    with self.subTest(component=component, target=target, formula=formula):
                        payload = {**target, "formula": formula}
                        items = [{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "request_intent": "other"}}, {"capability": "form.set_formula", "slots": {"payload": payload}}]
                        self.rejected(compile_items(items, context), "CONFIGURATION_DEFERRED")
            self.assertEqual(context, before)

    def test_generic_linkage_and_validation_cannot_bypass_local_semantics(self):
        targets = ({"nodeId": "a"}, {"fieldId": "a"}, {"useSelection": True}, {"targetFieldId": "a"}, {"fieldRef": "a"})
        extensions = {
            "form.upsert_linkage": {"linkage": {"targetProperty": "functionFormula", "value": {"formulaContent": "manual"}}},
            "form.set_validation": {"validation": {"required": True}},
        }
        for component in SOURCE_PROPERTIES:
            for action, configuration in extensions.items():
                context = fixture(component)
                context["capabilities"]["actions"] = [action]
                context["capabilities"]["supportedActionVersions"] = ["form_change_actions.v1"]
                before = deepcopy(context)
                for target in targets:
                    with self.subTest(component=component, action=action, target=target):
                        payload = {**target, **configuration}
                        items = [{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "request_intent": "other"}}, {"capability": action, "slots": {"payload": payload}}]
                        expected = "UNSUPPORTED_CAPABILITY" if action == "form.set_validation" else "CONFIGURATION_DEFERRED"
                        self.rejected(compile_items(items, context), expected)
                self.assertEqual(context, before)

    def test_historical_missing_numbering_digits_follow_real_preview_default(self):
        context = fixture("SerialNo")
        before = deepcopy(context)
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "编号位数"}}
        result = request([query], context, "property_query")
        row = result["presentation"]["items"][0]
        self.assertEqual(row["stored"], {"exists": False})
        self.assertEqual(row["source"], "default")
        self.assertEqual(row["resolvedValue"], "1")
        self.ready(request([change("起始编号", 9)], context))
        self.rejected(request([change("起始编号", 10)], context), "INVALID_VALUE")
        node, _ = self.apply(context, [change("编号位数", operation="reset")])
        self.assertEqual(node["props"]["numberOfDigits"], "5")
        self.assertEqual(context, before)

    def test_queries_copy_zero_false_missing_and_true_source_snapshots(self):
        for component, prop, value in (("RichText", "contentHeight", 0), ("RichText", "enableLinkParser", False), ("Calculate", "precision", 0), ("SerialNo", "connector", "")):
            context = fixture(component)
            context["currentSchema"]["fields"][0]["props"][prop] = value
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": prop}}
            result = request([query], context, "property_query")
            self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": True, "value": value})
            source = deepcopy(context["currentSchema"]["fields"][0])
            source.update(id="b")
            source["props"]["name"] = "other"
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            context["currentSchema"]["fields"][0]["props"].pop(prop)
            action = self.ready(request([change(prop, operation="copy", source_node_id="b")], context))[0]
            self.assertEqual(action["payload"]["value"], value)
            self.assertEqual(action["payload"]["sourceSnapshot"]["stored"], {"exists": True, "value": value})
            self.assertEqual(action["preconditions"]["before"], {"exists": False})
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(request([change(prop, operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")

    def test_undo_and_missing_repeat_cycle_source_remain_host_owned(self):
        for component in SOURCE_PROPERTIES:
            context = fixture(component)
            context["history"] = {"current": {"canUndo": True, "transactionId": "tx", "revision": "r1"}}
            context["supportedActionVersions"]["form.undo_property_transaction"] = ["form_property_actions.v1"]
            item = {"capability": "form.property.undo", "slots": {"transaction_id": "tx"}}
            result = request([item], context, "property_undo")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["actions"][0]["payload"], {"transactionId": "tx", "revision": "r1"})
            context["history"]["current"]["revision"] = "stale"
            self.rejected(request([item], context, "property_undo"), "UNDO_UNAVAILABLE")
        context = fixture("SerialNo")
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "重复周期"}}
        self.rejected(request([query], context, "property_query"), "MISSING_RESOLVED_PROPERTY")
        context["resolvedProperties"] = {"a": {"repeatCycle": {"stored": {"exists": False}, "source": "default", "resolvedValue": ""}}}
        result = request([query], context, "property_query")
        self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": False})

    def test_knowledge_modes_and_actual_host_catalog_gap(self):
        for component, label in (("RichText", "富文本"), ("SerialNo", "编号"), ("Calculate", "运算组件")):
            for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context = fixture(component)
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                context["nodePolicies"]["a"]["canRead"] = False
                result = request([{"capability": "form.component.describe", "slots": {"component_name": label}}], context, "component_description")
                self.assertEqual(result["status"], "no_change", result)
                for prop_label in SOURCE_PROPERTIES[component].values():
                    self.assertIn(prop_label, result["summary"])
                self.assertIn("暂缓", result["summary"])
                if (device, layout) != ("pc", "flow"):
                    self.rejected(request([change("字段标题", "新标题")], context))
            context = fixture(component)
            context["capabilities"]["components"][component].pop("properties")
            self.rejected(request([change("字段标题", "新标题")], context), "MISSING_PROPERTY_CATALOG")
            self.assertNotIn(component, COMPONENTS.FLOW_COMPONENTS)


if __name__ == "__main__":
    unittest.main()
