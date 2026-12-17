"""Textarea conversion evidence uses an independent source inventory and public APIs.

The catalog below transcribes the reviewed designer catalog for TextArea. The
expanded-catalog helper grants extra operations and leaves to test that host
metadata cannot reopen excluded TextArea rules; Input retains its leaf tests.
"""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_non_executable, blank_context, compile_fields
from test_properties import change, host

PROPOSAL = load_compiler_module("proposal")
COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")

# input-textarea.meta.ts, sharedProperties.ts, before panel filtering.
SOURCE_PANEL_MAPPING = {
    "label": "label", "enableCustomTitle": "enableCustomTitle", "customTitle": "customTitle",
    "name": None, "extra": "description", "extraType": "descriptionDisplay",
    "edit": "edit", "display": "display", "disableManualEdit": "disableManualEdit",
    "hideTitle": "titleHidden", "readOnlyDisplay": "readOnlyDisplay",
    "textAlign": "titleAlign", "labelPosition": "titlePosition", "size": "size",
    "required": "required", "requiredMessage": "requiredMessage",
    "placeholder": "placeholder", "defaultValueConfig": "defaultValue", "defaultValue": "defaultValue",
    "rows": "rows", "disableAutoHeight": "disableAutoHeight", "showEmptyLines": "showEmptyLines",
    "showLimitHint": "showLimitHint", "textMaxLength": "textMaxLength",
    "enableQuickCopy": "enableQuickCopy", "enableLinkParser": "enableLinkParser", "relatedField": "relatedField",
}
SOURCE_TEXT_LABELS = {
    "placeholder": ("占位符", "新占位"), "defaultValue": ("默认值", {"mode": "custom", "value": "首行\n次行"}),
    "textLengthLimit": ("显示计数器", 80),
    "enableQuickCopy": ("快捷复制", True), "enableLinkParser": ("解析超链接", True),
    "rows": ("行数", 5), "disableAutoHeight": ("禁止高度自撑", True), "showEmptyLines": ("显示空行", True),
}


def actual_catalog_host():
    context = host("Input.TextArea")
    definitions = {}

    def scalar(prop, schema, default, operations=("set", "reset"), **extras):
        definitions[prop] = {"operations": list(operations), "valueSchema": schema,
                             "default": default, "handlerId": "scalar.v1", **extras}

    scalar("label", {"type": "string", "minLength": 1, "maxLength": 50}, "多行文本")
    scalar("enableCustomTitle", {"type": "boolean"}, False)
    scalar("customTitle", {"type": "string", "maxLength": 50}, "", ("set", "clear", "reset"))
    scalar("readOnlyDisplay", {"type": "boolean"}, False)
    scalar("placeholder", {"type": "string", "maxLength": 4096}, "", ("set", "clear", "reset"))
    scalar("description", {"type": "string", "maxLength": 200}, "", ("set", "clear", "reset"))
    scalar("descriptionDisplay", {"type": "string", "enum": ["text", "icon"]}, "icon")
    scalar("titleHidden", {"type": "boolean"}, False)
    scalar("titleAlign", {"type": "string", "enum": ["left", "right"]}, "left", ("set", "unset", "reset"))
    scalar("titlePosition", {"type": "string", "enum": ["top", "left"]}, "left", ("set", "unset", "reset"))
    scalar("size", {"type": "string", "enum": ["small", "medium", "large"]}, "medium")
    for prop, default in (("required", False), ("edit", True), ("display", True), ("disableManualEdit", False)):
        scalar(prop, {"type": "boolean"}, default, handlerId="access.v1")
    scalar("requiredMessage", {"type": "string", "maxLength": 200}, "", ("set", "clear", "reset"))
    scalar("textLengthLimit", {"type": "integer", "minimum": 1}, {"enabled": False, "maxLength": 200},
           ("set", "clear", "reset"), handlerId="text-length.v1")
    for prop in ("enableQuickCopy", "enableLinkParser", "disableAutoHeight", "showEmptyLines"):
        scalar(prop, {"type": "boolean"}, False)
    scalar("rows", {"type": "integer", "minimum": 3, "maximum": 10}, 3)
    scalar("defaultValue", {"oneOf": [
        {"type": "object", "properties": {"mode": {"type": "string", "enum": ["undefined"]}},
         "required": ["mode"], "additionalProperties": False},
        {"type": "object", "properties": {"mode": {"type": "string", "enum": ["custom"]}, "value": {"type": "string", "maxLength": 100000}},
         "required": ["mode", "value"], "additionalProperties": False},
    ]}, {"mode": "undefined"}, ("set", "clear", "reset"), handlerId="modeled-default.v1")
    metadata = context["capabilities"]["components"]["Input.TextArea"]
    metadata.update(properties=definitions, writableProps=["label", "required", "placeholder"],
                    create={"writableProps": ["label", "name", "required", "placeholder"]})
    context["currentSchema"]["fields"][0]["props"].update(
        rows=3, disableAutoHeight=False, showEmptyLines=False, showLimitHint=False, textMaxLength=200,
        enableQuickCopy=False, enableLinkParser=False,
    )
    return context


def leaf_catalog_host(component="Input.TextArea"):
    context = actual_catalog_host()
    metadata = context["capabilities"]["components"].pop("Input.TextArea")
    context["capabilities"]["components"][component] = metadata
    context["currentSchema"]["fields"][0]["componentName"] = component
    for prop in ("showLimitHint", "textMaxLength"):
        metadata["properties"][prop] = {"operations": ["set", "reset", "copy", "query"]}
    for definition in metadata["properties"].values():
        definition["operations"] = list(dict.fromkeys([*definition["operations"], "copy", "query"]))
    return context


def compile_changes(items, context=None, kind="property_changes"):
    return PROPOSAL.compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": {"result_kind": kind}}, *items,
    ]}, context or actual_catalog_host())["output"]["form_proposal"]


def describe(context=None, **slots):
    return PROPOSAL.compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": {"result_kind": "component_description", "request_intent": "other"}},
        {"capability": "form.component.describe", "slots": {"component_name": "Input.TextArea", **slots}},
    ]}, context or {})["output"]["form_proposal"]


class TextAreaConversionTests(unittest.TestCase):
    def rejected(self, result, code=None):
        self.assertIn(result["status"], ("unsupported", "needs_clarification"), result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def apply(self, context, action):
        node = deepcopy(context["currentSchema"]["fields"][0])
        payload = action["payload"]
        rules = COMPONENTS.get_component_rules(node["componentName"])
        definition = context["capabilities"]["components"][node["componentName"]]["properties"][payload["property"]]
        after = {"exists": True, "value": payload["value"]} if "value" in payload else rules.after(node, payload["property"], payload["operation"], {}, definition)
        rules.simulate(node, payload["property"], after)
        return node["props"]

    def test_independent_panel_inventory_reconciles_registered_semantics(self):
        expected = set(SOURCE_PANEL_MAPPING.values()) - {None, "showLimitHint", "textMaxLength", "relatedField"}
        expected.add("textLengthLimit")  # Composite projection of two source keys.
        self.assertEqual(COMPONENTS.property_names("Input.TextArea"), expected)
        self.assertEqual(len(SOURCE_PANEL_MAPPING), 27)
        self.assertEqual(len(expected), 23)
        for excluded in ("allowClear", "isUnique", "uniqueMessage", "format", "formatMessage", "formatValidation", "name", "maxLength", "pattern", "functionFormula", "monitoredFields"):
            self.assertNotIn(excluded, expected)

    def test_excluded_panel_entries_cannot_be_reopened_by_host_authorization(self):
        for prop, value in (("showLimitHint", True), ("textMaxLength", 80), ("relatedField", {}),
                            ("计数器开关", True), ("计数器长度上限", 80), ("选择关联表单字段", {})):
            with self.subTest(prop=prop):
                context = leaf_catalog_host()
                context["capabilities"]["components"]["Input.TextArea"]["properties"]["relatedField"] = {
                    "operations": ["set", "clear", "reset", "unset", "copy", "query"],
                    "valueSchema": {"type": "object"}, "handlerId": "related-field.v1",
                    "remoteMetadataAvailable": True, "allowUnset": True,
                }
                before = deepcopy(context)
                self.rejected(compile_changes([change("行数", 5), change(prop, value)], context), "UNSUPPORTED_PROPERTY")
                self.assertEqual(context, before)
        for prop in ("name", "数据库字段名称"):
            context = actual_catalog_host()
            context["capabilities"]["components"]["Input.TextArea"]["properties"]["name"] = {
                "operations": ["set"], "valueSchema": {"type": "string"}, "handlerId": "scalar.v1",
            }
            self.rejected(compile_changes([change("行数", 5), change(prop, "notes_new")], context), "FORBIDDEN_PROPERTY")

    def test_text_labels_and_internal_keys_compile_to_same_semantics(self):
        for prop, (label, value) in SOURCE_TEXT_LABELS.items():
            for name in (prop, label):
                with self.subTest(prop=prop, name=name):
                    context = leaf_catalog_host()
                    before = deepcopy(context)
                    result = compile_changes([change(name, value)], context)
                    self.assertEqual(result["status"], "ready", result)
                    self.assertEqual(result["actions"][0]["payload"]["property"], prop)
                    self.assertEqual(context, before)
        result = compile_changes([change("禁止自撑高", True)])
        self.assertEqual(result["actions"][0]["payload"]["property"], "disableAutoHeight")

    def test_complete_remarks_batch_binds_original_node_and_preserves_multiline_text(self):
        context = actual_catalog_host()
        node = context["currentSchema"]["fields"][0]
        node["props"].update(label="备注", enableCustomTitle=False, customTitle="", readOnlyDisplay=False)
        values = [
            ("label", "详细备注"), ("enableCustomTitle", True), ("customTitle", "详细备注（测试）"),
            ("placeholder", "请填写详细情况"), ("description", "用于测试多行文本组件的属性配置"),
            ("descriptionDisplay", "text"), ("required", True), ("requiredMessage", "请填写详细备注"),
            ("rows", 5), ("disableAutoHeight", True), ("showEmptyLines", True), ("textLengthLimit", 200),
            ("defaultValue", {"mode": "custom", "value": "第一段测试内容\n\n第二段测试内容"}),
            ("enableQuickCopy", True), ("enableLinkParser", True), ("size", "large"),
            ("titlePosition", "top"), ("titleAlign", "right"), ("readOnlyDisplay", True),
        ]
        items = [{"capability": "form.property.change", "slots": {
            "node_label": "备注", "property": prop, "operation": "set", "value": value,
        }} for prop, value in values]
        before = deepcopy(context)
        result = compile_changes(items, context, "form_changes")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["kind"], "shared.form-change-confirm")
        self.assertEqual(len(result["actions"]), 19)
        self.assertEqual([action["payload"]["property"] for action in result["actions"]], [prop for prop, _ in values])
        self.assertEqual({action["payload"]["nodeId"] for action in result["actions"]}, {"a"})
        for dependent, prerequisite in ((2, 1), (7, 6), (12, 11)):
            self.assertIn(result["actions"][prerequisite]["actionId"], result["actions"][dependent]["dependsOn"])
        self.assertEqual(result["actions"][12]["payload"]["value"]["value"], "第一段测试内容\n\n第二段测试内容")
        self.assertEqual(context, before)
        context["currentSchema"]["fields"].append({"id": "b", "componentName": "Input.TextArea", "props": {"label": "备注"}})
        ambiguous = compile_changes(items, context, "form_changes")
        self.assertEqual(ambiguous["status"], "needs_clarification", ambiguous)
        assert_non_executable(self, ambiguous)

    def test_shared_title_operations_and_readonly_display_preserve_access(self):
        context = actual_catalog_host()
        context["currentSchema"]["fields"][0]["props"].update(enableCustomTitle=True, customTitle="原自定义标题", readOnlyDisplay=True)
        for prop, expected in (("enableCustomTitle", False), ("customTitle", ""), ("readOnlyDisplay", False)):
            result = compile_changes([change(prop, operation="reset")], context)
            self.assertEqual(result["status"], "ready", result)
            props = self.apply(context, result["actions"][0])
            self.assertEqual(props, {**context["currentSchema"]["fields"][0]["props"], prop: expected})
        for value in (False, True):
            context["currentSchema"]["fields"][0]["props"].pop("readOnlyDisplay", None)
            result = compile_changes([change("只读显示", value)], context)
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(self.apply(context, result["actions"][0]), {**context["currentSchema"]["fields"][0]["props"], "readOnlyDisplay": value})
        self.rejected(compile_changes([change("只读显示", "显示文本")], context), "INVALID_VALUE")

    def test_rows_is_integer_three_through_ten_even_with_loose_host_schema(self):
        context = actual_catalog_host()
        context["capabilities"]["components"]["Input.TextArea"]["properties"]["rows"]["valueSchema"] = {"type": "number"}
        for value in (2, 11, 3.5, 9.99, True, "5", None):
            with self.subTest(value=value):
                self.rejected(compile_changes([change("行数", value)], context), "INVALID_VALUE")
        for value in (float("inf"), float("nan")):
            self.rejected(compile_changes([change("行数", value)], context), "INVALID_INPUT")
        for value in (3, 10, 5.0):
            self.assertIn(compile_changes([change("行数", value)], context)["status"], ("ready", "no_change"))
        context["nodePolicies"]["a"].update(saved=True, disabledName=True)
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-textarea"
        for prop, value in (("rows", 5), ("disableAutoHeight", True), ("showEmptyLines", True)):
            self.assertEqual(compile_changes([change(prop, value)], context)["status"], "ready")

    def test_rows_reset_clear_and_scalar_booleans_follow_real_operations(self):
        context = actual_catalog_host()
        context["currentSchema"]["fields"][0]["props"].update(rows=8, disableAutoHeight=True, showEmptyLines=True)
        for prop, expected in (("rows", 3), ("disableAutoHeight", False), ("showEmptyLines", False)):
            result = compile_changes([change(prop, operation="reset")], context)
            self.assertEqual(result["status"], "ready", result)
            action = result["actions"][0]
            self.assertNotIn("value", action["payload"])
            self.assertEqual(self.apply(context, action)[prop], expected)
            self.rejected(compile_changes([change(prop, operation="clear")], context))
        for prop in ("disableAutoHeight", "showEmptyLines"):
            for value in (1, "false", None):
                self.rejected(compile_changes([change(prop, value)]), "INVALID_VALUE")
            enabled = compile_changes([change(prop, True)])
            self.assertEqual(enabled["actions"][0]["preconditions"]["before"], {"exists": True, "value": False})
            missing = actual_catalog_host()
            del missing["currentSchema"]["fields"][0]["props"][prop]
            result = compile_changes([change(prop, False)], missing)
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["actions"][0]["preconditions"]["before"], {"exists": False})
            # Explicit local test authorization, unlike the genuine set/reset-only catalog.
            definition = context["capabilities"]["components"]["Input.TextArea"]["properties"][prop]
            definition["operations"].append("clear")
            cleared = compile_changes([change(prop, operation="clear")], context)
            self.assertEqual(self.apply(context, cleared["actions"][0])[prop], False)
        # Local rows reset works without a catalog-provided default.
        del context["capabilities"]["components"]["Input.TextArea"]["properties"]["rows"]["default"]
        self.assertEqual(self.apply(context, compile_changes([change("rows", operation="reset")], context)["actions"][0])["rows"], 3)

    def test_counter_is_grouped_clear_preserves_and_reset_restores_threshold(self):
        context = actual_catalog_host()
        context["currentSchema"]["fields"][0]["props"].update(showLimitHint=True, textMaxLength=44)
        for operation, expected in (("clear", 44), ("reset", 200)):
            result = compile_changes([change("显示计数器", operation=operation)], context)
            self.assertEqual(result["status"], "ready", result)
            action = result["actions"][0]
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": {"enabled": True, "maxLength": 44}})
            self.assertNotIn("value", action["payload"])
            props = self.apply(context, action)
            self.assertIs(props["showLimitHint"], False)
            self.assertEqual(props["textMaxLength"], expected)
        for value in (True, 1.5, {"enabled": False}, 0):
            self.rejected(compile_changes([change("显示计数器", value)], context))
        self.rejected(compile_changes([change("textMaxLength", 80)], context))
        self.rejected(compile_changes([change("showLimitHint", True)], context))

    def test_final_default_limit_validation_covers_composite_and_leaves_for_both_text_components(self):
        for component in ("Input.TextArea", "Input"):
            entries = (("textLengthLimit", 2),) if component == "Input.TextArea" else (("textLengthLimit", 2), ("textMaxLength", 2), ("showLimitHint", True))
            for prop, value in entries:
                with self.subTest(component=component, prop=prop):
                    context = leaf_catalog_host(component)
                    context["currentSchema"]["fields"][0]["props"].update(defaultValueConfig="custom", defaultValue="abcd", showLimitHint=prop != "showLimitHint", textMaxLength=2)
                    self.rejected(compile_changes([change(prop, value)], context), "INVALID_DEFAULT_RANGE")
            context = leaf_catalog_host(component)
            context["currentSchema"]["fields"][0]["props"].update(showLimitHint=True, textMaxLength=1)
            self.rejected(compile_changes([change("defaultValue", {"mode": "custom", "value": "😀"})], context), "INVALID_DEFAULT_RANGE")
            context["currentSchema"]["fields"][0]["props"]["textMaxLength"] = 2
            self.assertEqual(compile_changes([change("defaultValue", {"mode": "custom", "value": "😀"})], context)["status"], "ready")

    def test_legacy_static_default_without_mode_is_checked_like_host(self):
        context = actual_catalog_host()
        props = context["currentSchema"]["fields"][0]["props"]
        props.pop("defaultValueConfig")
        props["defaultValue"] = "long"
        self.rejected(compile_changes([change("textLengthLimit", 2)], context), "INVALID_DEFAULT_RANGE")

    def test_defaults_and_limits_use_final_state_with_dependency_selection(self):
        context = actual_catalog_host()
        context["currentSchema"]["fields"][0]["props"].update(showLimitHint=True, textMaxLength=1)
        result = compile_changes([change("defaultValue", {"mode": "custom", "value": "abcd"}), change("显示计数器", 4)], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["dependsOn"], [result["actions"][1]["actionId"]])
        self.rejected(compile_changes([change("defaultValue", {"mode": "custom", "value": "abcd"}), change("显示计数器", 4, selected=False)], context), "SELECTION_DEPENDENCY")
        self.rejected(compile_changes([change("defaultValue", {"mode": "custom", "value": "abcde"}), change("显示计数器", 4)], context), "INVALID_DEFAULT_RANGE")
        result = compile_changes([change("defaultValue", {"mode": "custom", "value": "long text"}), change("显示计数器", operation="clear")], context)
        self.assertEqual(result["status"], "ready", result)

    def test_default_pair_clear_reset_and_formula_rejection(self):
        context = actual_catalog_host()
        context["currentSchema"]["fields"][0]["props"].update(defaultValueConfig="custom", defaultValue="a\nb")
        for operation in ("clear", "reset"):
            result = compile_changes([change("默认值", operation=operation)], context)
            self.assertEqual(result["status"], "ready", result)
            props = self.apply(context, result["actions"][0])
            self.assertEqual(props["defaultValueConfig"], "undefined")
            self.assertNotIn("defaultValue", props)
        for value in ({"mode": "formula", "value": {"formulaContent": "1+1"}}, {"mode": "custom", "value": 1}, {"mode": "custom", "value": True}):
            self.rejected(compile_changes([change("默认值", value)], context))

    def test_source_inventory_knowledge_has_names_constraints_and_no_read_permission_dependency(self):
        context = actual_catalog_host()
        context["nodePolicies"]["a"]["canRead"] = False
        context["currentSchema"]["fields"][0]["props"]["placeholder"] = "private-value"
        result = describe(context)
        self.assertEqual(result["status"], "no_change", result)
        assert_non_executable(self, result)
        for prop in set(SOURCE_PANEL_MAPPING.values()) - {None, "showLimitHint", "textMaxLength", "relatedField"} | {"textLengthLimit"}:
            self.assertIn(f"`{prop}`", result["summary"])
        for term in ("行数", "integer", "禁止高度自撑", "显示空行", "UTF-16", "200", "公式编辑器", "暂不支持", "数据库字段名称"):
            self.assertIn(term, result["summary"])
        self.assertNotIn("private-value", result["summary"])
        for prop, (label, _) in SOURCE_TEXT_LABELS.items():
            self.assertIn(f"`{prop}`", describe(property=label)["summary"])
        self.assertNotIn("`allowClear`", result["summary"])
        self.assertNotIn("`formatValidation`", result["summary"])

    def test_model_context_enriches_present_catalog_only_without_expanding_permissions(self):
        context = actual_catalog_host()
        before = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["Input.TextArea"]["properties"]
        for prop in ("rows", "disableAutoHeight", "showEmptyLines", "textLengthLimit", "enableQuickCopy", "enableLinkParser"):
            self.assertEqual(visible[prop]["label"], SOURCE_TEXT_LABELS[prop][0])
            self.assertEqual(visible[prop]["operations"], before["capabilities"]["components"]["Input.TextArea"]["properties"][prop]["operations"])
        self.assertEqual(visible["rows"]["valueSchema"], {"type": "integer", "minimum": 3, "maximum": 10})
        self.assertEqual(visible["enableCustomTitle"]["label"], "自定义标题")
        self.assertEqual(visible["customTitle"]["label"], "自定义标题文字")
        self.assertEqual(visible["readOnlyDisplay"]["options"], [
            {"value": False, "label": "显示输入框"}, {"value": True, "label": "显示文本"},
        ])
        for missing in ("showLimitHint", "textMaxLength", "relatedField"):
            self.assertNotIn(missing, visible)
        self.assertEqual(context, before)

    def test_local_registration_does_not_authorize_actual_catalog_gaps_or_single_line_properties(self):
        for prop, value in (("relatedField", {}), ("清除按钮", True), ("不允许重复值", True), ("format", "email")):
            self.rejected(compile_changes([change("行数", 5), change(prop, value)]))
        for prop, value in (("customTitle", "title"), ("enableCustomTitle", True), ("readOnlyDisplay", True)):
            for restriction in ("missing", "node-policy"):
                context = actual_catalog_host()
                if restriction == "missing":
                    del context["capabilities"]["components"]["Input.TextArea"]["properties"][prop]
                else:
                    context["nodePolicies"]["a"]["allowedProperties"] = [name for name in COMPONENTS.property_names("Input.TextArea") if name != prop]
                self.rejected(compile_changes([change("行数", 5), change(prop, value)], context))
        for prop in ("rows", "disableAutoHeight", "showEmptyLines"):
            context = actual_catalog_host()
            context["capabilities"]["components"]["Input.TextArea"]["properties"][prop]["supported"] = False
            self.rejected(compile_changes([change(prop, 5 if prop == "rows" else True)], context))
        context = actual_catalog_host()
        context["nodePolicies"]["a"]["writable"] = False
        self.rejected(compile_changes([change("行数", 5)], context))

    def test_query_copy_no_change_and_conflicting_aliases_keep_real_identity(self):
        context = actual_catalog_host()
        self.rejected(compile_changes([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "行数"}}], context, "property_query"), "QUERY_UNSUPPORTED")
        context = leaf_catalog_host()
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "行数"}}
        result = compile_changes([query], context, "property_query")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["items"][0]["property"], "rows")
        self.assertNotIn("actions", result)
        context["currentSchema"]["fields"].append({"id": "b", "componentName": "Input.TextArea", "props": {"rows": 7}})
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        result = compile_changes([change("行数", operation="copy", source_node_id="b", source_property="行数")], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["value"], 7)
        self.assertEqual(result["actions"][0]["payload"]["sourceNodeId"], "b")
        self.assertEqual(compile_changes([change("行数", 3)], context)["status"], "no_change")
        self.rejected(compile_changes([change("行数", 5), change("rows", 6)], context), "PROPERTY_CONFLICT")

    def test_modes_knowledge_and_existing_operations_are_independent(self):
        for device in ("pc", "mobile"):
            for layout in ("flow", "grid"):
                context = actual_catalog_host()
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                result = compile_changes([change("行数", 5)], context)
                self.assertEqual(result["status"], "ready" if (device, layout) == ("pc", "flow") else "unsupported", result)
                self.assertEqual(describe(context, property="行数")["status"], "no_change")

    def test_raw_host_props_cannot_bypass_textarea_panel_scope(self):
        for creation in (False, True):
            for prop, value in (("style", {"height": 20}), ("height", 20), ("relatedField", {}), ("showLimitHint", True), ("textMaxLength", 80), ("rows", 5)):
                with self.subTest(creation=creation, prop=prop):
                    context = actual_catalog_host()
                    context["capabilities"]["actions"] = ["form.add_component", "form.update_component"]
                    metadata = context["capabilities"]["components"]["Input.TextArea"]
                    metadata["writableProps"].append(prop)
                    metadata["create"]["writableProps"].append(prop)
                    action = "form.add_component" if creation else "form.update_component"
                    payload = {"clientRef": "notes", "componentName": "Input.TextArea", "props": {"label": "备注", "name": "notes", prop: value}, "target": {"kind": "root"}} if creation else {"nodeId": "a", "changes": {prop: value}}
                    self.rejected(compile_changes([{"capability": action, "slots": {"payload": payload}}], context, "form_actions"), "UNSUPPORTED_PROPERTY")
        context = leaf_catalog_host()
        metadata = context["capabilities"]["components"]["Input.TextArea"]
        metadata["writableProps"].extend(["style", "rows", "showLimitHint", "textMaxLength", "relatedField"])
        metadata["create"]["writableProps"].extend(["style", "rows", "relatedField"])
        before = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["Input.TextArea"]
        self.assertEqual(visible["writableProps"], ["label", "required", "placeholder"])
        self.assertEqual(visible["create"]["writableProps"], ["label", "name", "required", "placeholder"])
        self.assertNotIn("showLimitHint", visible["properties"])
        self.assertNotIn("textMaxLength", visible["properties"])
        self.assertEqual(context, before)
        context["capabilities"]["actions"] = ["form.update_component"]
        result = compile_changes([{"capability": "form.update_component", "slots": {"payload": {"nodeId": "a", "changes": {"placeholder": "新提示"}}}}], context, "form_actions")
        self.assertEqual(result["status"], "ready", result)

    def test_new_field_ir_and_raw_actions_cannot_grant_extra_configuration(self):
        field = {"client_ref": "notes", "component_name": "Input.TextArea", "label": "备注", "name": "notes", "placeholder": "请输入备注"}
        for device in ("pc", "mobile"):
            context = blank_context()
            context["canvas"]["deviceMode"] = device
            self.assertEqual(compile_fields([field], context)["status"], "ready")
            for prop in ("rows", "showEmptyLines", "disableAutoHeight", "textMaxLength"):
                self.rejected(compile_fields([{**field, prop: 5}], context))
        context = actual_catalog_host()
        context["capabilities"]["actions"] = ["form.add_component", "form.update_component"]
        for action, payload in (("form.add_component", {"clientRef": "notes", "componentName": "Input.TextArea", "props": {"label": "备注", "rows": 5}, "target": {"kind": "root"}}),
                                ("form.update_component", {"nodeId": "a", "changes": {"rows": 5}})):
            self.rejected(compile_changes([{"capability": action, "slots": {"payload": payload}}], context, "form_actions"))


if __name__ == "__main__":
    unittest.main()
