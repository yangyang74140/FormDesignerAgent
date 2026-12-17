"""Independent CascaderSelect expectations from designer meta/setters/runtime.

The host below is synthetic test authorization. The real designer's seven-component
property catalog has no CascaderSelect entry or dedicated tree/default handlers.
"""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
DEFINITION = load_compiler_module("components.definitions.CascaderSelect")
REGISTRY = load_compiler_module("components.registry")
RULES = REGISTRY._compose(DEFINITION)

# Independent source inventory: sharedProperties.ts + cascader-select.meta.ts,
# hidden changeOnSelect from defaultProps/renderers, functionFormula from runtime.
SOURCE_SEMANTICS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
    "relatedField": "选择关联表单字段", "placeholder": "占位提示", "showSearch": "显示搜索",
    "allowClear": "清除按钮", "multiple": "开启单选", "options": "数据源", "defaultValue": "默认值",
    "changeOnSelect": "允许选择中间节点", "functionFormula": "functionFormula", "multipleContentDisplay": "multipleContentDisplay",
}


def tree():
    return [{"label": "华东", "value": "east", "code": 1, "children": [
        {"label": "杭州", "value": 10}, {"label": "南京", "value": "nanjing"}]}]


def host():
    # Test-only bounded contracts. Never a claim that designer handlers exist.
    definitions = {name: {"operations": ["set", "reset", "clear", "copy", "query", "unset"]} for name in SOURCE_SEMANTICS}
    definitions["relatedField"]["allowUnset"] = True
    definitions["options"].update(handlerId="test.cascader-tree.v1", valueSchema={
        "type": "object", "properties": {"dataSource": {"type": "array", "maxItems": 1000,
            "items": {"type": "object", "properties": {
                "label": {"type": "string"}, "value": DEFINITION.SEGMENT_SCHEMA, "code": {"type": "number"},
                "children": {"type": "array", "maxItems": 1000, "items": {
                    "type": "object", "properties": {"label": {"type": "string"}, "value": DEFINITION.SEGMENT_SCHEMA,
                        "disabled": {"type": "boolean"}}, "required": ["label", "value"], "additionalProperties": False}},
            }, "required": ["label", "value"], "additionalProperties": False}}}, "required": ["dataSource"], "additionalProperties": False})
    definitions["defaultValue"].update(handlerId="test.cascader-default.v1", valueSchema=deepcopy(DEFINITION.DEFAULT_SCHEMA))
    definitions["relatedField"].update(handlerId="test.related.v1", remoteMetadataAvailable=True,
        valueSchema={"type": "object", "properties": {"fieldId": {"type": "string"}}, "additionalProperties": False})
    definitions["functionFormula"].update(handlerId="test.formula.v1", valueSchema={"type": "string"})
    return {
        "target": {"schemaId": "cascader-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": "CascaderSelect", "props": {
            "label": "级联选择", "name": "region", "multiple": True, "defaultValue": [],
            "options": {"dataSource": tree(), "untouched": "metadata"},
            "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False},
        }}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "test-only.cascader.v1",
            "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"],
            "supportedActionVersions": ["form_change_actions.v1"],
            "components": {"CascaderSelect": {"properties": definitions}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context or host())


class CascaderModuleTests(unittest.TestCase):
    def test_flat_handlers_cannot_authorize_cascader_structures(self):
        for prop in ("options", "defaultValue"):
            for handler in ("option-patches.v1", "select-default.v1", "scalar.v1"):
                with self.subTest(prop=prop, handler=handler), self.assertRaises(DEFINITION.Rejected):
                    DEFINITION.validate_handler(prop, {"handlerId": handler})
        DEFINITION.validate_handler("options", {"handlerId": "test.cascader-tree.v1"})

    def test_source_inventory_metadata_without_flat_choice_identity(self):
        self.assertEqual(set(RULES.properties), set(SOURCE_SEMANTICS))
        for prop, label in SOURCE_SEMANTICS.items():
            self.assertEqual(RULES.property_metadata(prop)["label"], label)
            self.assertEqual(RULES.canonical_property(label), prop)
        self.assertEqual(RULES.property_metadata("multiple")["options"], [
            {"value": False, "label": "开启单选"}, {"value": True, "label": "关闭单选（多选）"}])
        for prop in ("enableColor", "relatedParentField", "selectAll", "layout", "singleSelect"):
            self.assertNotIn(prop, RULES.properties)

    def test_tree_bounds_empty_sources_and_fallback_storage_are_explicit(self):
        base = host()["currentSchema"]["fields"][0]
        node = deepcopy(base)
        node["props"].pop("options")
        node["props"]["customOption"] = tree()
        self.assertEqual(RULES.snapshot(node, "options"), {"exists": False})
        DEFINITION._validate_paths(node, [["east", 10]])
        node["props"]["options"] = {"dataSource": []}
        with self.assertRaises(DEFINITION.Rejected):
            DEFINITION._validate_paths(node, [["east", 10]])
        for count in (16, 17):
            data = [{"label": "leaf", "value": "leaf"}]
            for index in range(count - 1):
                data = [{"label": str(index), "value": str(index), "children": data}]
            if count == 16:
                DEFINITION._new_options({"dataSource": data})
            else:
                with self.assertRaises(DEFINITION.Rejected):
                    DEFINITION._new_options({"dataSource": data})
        data = [{"label": str(index), "value": index} for index in range(1001)]
        with self.assertRaises(DEFINITION.Rejected):
            DEFINITION._new_options({"dataSource": data})
        for raw in (float("inf"), float("nan"), True, ""):
            with self.assertRaises(DEFINITION.Rejected):
                DEFINITION._new_options({"dataSource": [{"label": "bad", "value": raw}]})
        data = [{"label": branch, "value": branch, "children": [{"label": "same", "value": 1}]} for branch in ("left", "right")]
        node["props"]["options"] = {"dataSource": data}
        DEFINITION._validate_paths(node, [["left", 1], ["right", 1]])

    def test_tree_validation_and_unknown_metadata_preservation(self):
        node = host()["currentSchema"]["fields"][0]
        original = deepcopy(node)
        proposed = {"dataSource": tree()}
        proposed["dataSource"][0]["children"][0]["label"] = "杭州市"
        proposed["dataSource"][0]["children"].append({"label": "上海", "value": "shanghai"})
        after = RULES.after(node, "options", "set", {"value": proposed}, {})
        RULES.simulate(node, "options", after)
        RULES.validate_compound(node, "options", after["value"], {}, [original], [node])
        RULES.validate_candidate(node, "options")
        self.assertNotIn("code", after["value"]["dataSource"][0])
        self.assertEqual(node["props"]["options"]["dataSource"][0]["code"], 1)
        self.assertEqual(node["props"]["options"]["untouched"], "metadata")
        self.assertEqual(original["props"]["options"]["dataSource"], tree())
        self.assertTrue(RULES.matches("options", RULES.snapshot(node, "options"), after))
        for value in ([{"primaryKey": "x", "label": "bad"}], {"dataSource": [{"label": "bad"}]},
                      {"dataSource": [{"label": "A", "value": 1}, {"label": "B", "value": "1"}]},
                      {"dataSource": [{"label": "A", "value": 1.0}, {"label": "B", "value": 1}]},
                      {"dataSource": [{"label": "bad", "value": True}]},
                      {"dataSource": tree(), "url": "remote"}):
            with self.subTest(value=value), self.assertRaises(DEFINITION.Rejected):
                RULES.simulate(deepcopy(original), "options", {"exists": True, "value": value})


class CascaderPublicConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_registered_inventory_and_explanation_without_query_permission(self):
        self.assertEqual(COMPONENTS.property_names("CascaderSelect"), set(SOURCE_SEMANTICS))
        context = host()
        context["nodePolicies"]["a"]["canRead"] = False
        context["currentSchema"]["fields"][0]["props"]["placeholder"] = "private-current-value"
        result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": "级联选择"}}], context, "component_description")
        self.assertEqual(result["status"], "no_change", result)
        assert_non_executable(self, result)
        for prop, label in SOURCE_SEMANTICS.items():
            self.assertIn(f"`{prop}`", result["summary"])
            self.assertIn(label, result["summary"])
        for term in ("multiple=false", "叶子", "primaryKey", "接口", "PC Flow"):
            self.assertIn(term, result["summary"])
        self.assertNotIn("private-current-value", result["summary"])
        items = [{"capability": "proposal.begin", "slots": {"result_kind": "component_description", "request_intent": "other"}},
                 {"capability": "form.component.describe", "slots": {"component_name": "CascaderSelect"}}]
        self.assertEqual(compile_items(items, {})["status"], "no_change")
        for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
            context["canvas"].update(deviceMode=device, layoutMode=layout)
            self.assertEqual(compile_changes([items[1]], context, "component_description")["status"], "no_change")

    def test_model_names_do_not_grant_missing_real_host_catalog(self):
        context = host()
        original = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["CascaderSelect"]["properties"]
        self.assertEqual(context, original)
        self.assertEqual(visible["multiple"]["label"], "开启单选")
        self.assertEqual(visible["showSearch"]["label"], "显示搜索")
        context["capabilities"]["components"].clear()
        self.rejected(compile_changes([change("显示搜索", True)], context))
        self.assertNotIn("CascaderSelect", MODEL.model_host_context(context)["capabilities"]["components"])

    def test_scalar_names_defaults_false_and_before(self):
        context = host()
        for prop, value in (("占位提示", "请选择区域"), ("显示搜索", True), ("清除按钮", False), ("changeOnSelect", True)):
            self.ready(compile_changes([change(prop, value)], context))
        action = self.ready(compile_changes([change("开启单选", False)], context))[0]
        self.assertEqual(action["payload"]["property"], "multiple")
        self.assertIs(action["payload"]["value"], False)
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": True})
        for value in (1, "false", None):
            self.rejected(compile_changes([change("multiple", value)]), "INVALID_VALUE")
        context["currentSchema"]["fields"][0]["props"].pop("multiple")
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "multiple"}}
        self.rejected(compile_changes([query], context, "property_query"), "MISSING_RESOLVED_PROPERTY")
        self.ready(compile_changes([change("multiple", operation="reset")], context))

    def test_default_paths_numeric_identity_leaf_only_and_dependencies(self):
        wanted = [["east", 10]]
        actions = self.ready(compile_changes([change("默认值", wanted)]))
        self.assertEqual(actions[0]["payload"]["value"], wanted)
        self.ready(compile_changes([change("默认值", [["east", 10.0]])]))
        for value in (["east", 10], [["east"]], [["east", "10"]], [["east", 10], ["east", 10]], {"mode": "formula", "value": "x"}, [[]]):
            self.rejected(compile_changes([change("默认值", value)]))
        context = host()
        context["currentSchema"]["fields"][0]["props"]["changeOnSelect"] = True
        self.rejected(compile_changes([change("默认值", [["east"]])], context), "INVALID_CASCADER_DEFAULT")
        items = [change("默认值", ["east", 10]), change("开启单选", False), change("数据源", {"dataSource": tree()})]
        actions = self.ready(compile_changes(items))
        self.assertEqual(actions[0]["dependsOn"], [actions[2]["actionId"], actions[1]["actionId"]])
        items[1]["slots"]["selected"] = False
        self.rejected(compile_changes(items), "SELECTION_DEPENDENCY")

    def test_clear_reset_query_copy_and_no_change(self):
        context = host()
        props = context["currentSchema"]["fields"][0]["props"]
        props["defaultValue"] = [["east", 10]]
        original = deepcopy(context)
        for op, expected in (("clear", None), ("reset", [])):
            action = self.ready(compile_changes([change("默认值", operation=op)], context))[0]
            self.assertNotIn("value", action["payload"])
            node = deepcopy(context["currentSchema"]["fields"][0])
            definition = context["capabilities"]["components"]["CascaderSelect"]["properties"]["defaultValue"]
            RULES.simulate(node, "defaultValue", RULES.after(node, "defaultValue", op, {}, definition))
            self.assertEqual(node["props"]["defaultValue"], expected)
        self.assertEqual(context, original)
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认值"}}
        row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
        self.assertEqual(row["resolvedValue"], [["east", 10]])
        self.assertEqual(compile_changes([change("默认值", [["east", 10]])], context)["status"], "no_change")
        source = deepcopy(context["currentSchema"]["fields"][0])
        source.update(id="b")
        source["props"].update(name="other", defaultValue=[["east", "nanjing"]])
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        self.ready(compile_changes([change("默认值", operation="copy", source_node_id="b")], context))
        self.rejected(compile_changes([change("数据源", operation="copy", source_node_id="b")], context), "CASCADER_COPY_UNSUPPORTED")
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(compile_changes([change("默认值", operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")

    def test_tree_edits_preserve_paths_metadata_and_existing_defaults(self):
        proposed = {"dataSource": tree()}
        proposed["dataSource"][0]["children"][0]["label"] = "杭州市"
        self.ready(compile_changes([change("数据源", proposed)]))
        structural = deepcopy(proposed)
        structural["dataSource"][0].pop("code")
        self.ready(compile_changes([change("数据源", structural)]))
        for mutate in (lambda data: data[0]["children"].pop(), lambda data: data[0].update(code=999),
                       lambda data: data[0]["children"][0].update(value="new-id")):
            data = tree()
            mutate(data)
            self.rejected(compile_changes([change("数据源", {"dataSource": data})]))
        context = host()
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = [["east", 10]]
        proposed["dataSource"][0]["children"][0]["disabled"] = True
        self.rejected(compile_changes([change("数据源", proposed)], context), "CASCADER_DEFAULT_CLEAR_REQUIRED")
        self.rejected(compile_changes([change("multiple", False), change("defaultValue", ["east", 10])], context), "CASCADER_DEFAULT_CLEAR_REQUIRED")
        self.rejected(compile_changes([change("options", operation="clear")]), "CLEAR_UNSUPPORTED")
        self.rejected(compile_changes([change("options", operation="unset")]), "UNSET_UNSUPPORTED")

    def test_interface_deferred_even_if_fixture_claims_authorization(self):
        for prop, value in (("选择关联表单字段", {"fieldId": "fake"}), ("functionFormula", "SUM(fake)")):
            self.rejected(compile_changes([change(prop, value)]), "INTERFACE_CONFIGURATION_DEFERRED")
        for op in ("clear", "reset", "unset"):
            self.rejected(compile_changes([change("relatedField", operation=op)]), "INTERFACE_CONFIGURATION_DEFERRED")
        context = host()
        context["currentSchema"]["fields"][0]["props"].update(defaultValueConfig="formula", defaultValue={"formulaContent": "fake"})
        self.rejected(compile_changes([change("defaultValue", operation="clear")], context), "INTERFACE_CONFIGURATION_DEFERRED")

    def test_generation_and_raw_actions_cannot_bypass_property_only_scope(self):
        self.assertNotIn("CascaderSelect", COMPONENTS.FLOW_COMPONENTS)
        self.assertNotIn("CascaderSelect", COMPONENTS.OPTION_COMPONENTS)
        context = host()
        entry = context["capabilities"]["components"]["CascaderSelect"]
        entry.update(writableProps=list(SOURCE_SEMANTICS), create={"writableProps": list(SOURCE_SEMANTICS)})
        context["capabilities"]["actions"] = ["form.add_component", "form.update_component", "form.update_component_options"]
        for action, payload in (
            ("form.add_component", {"clientRef": "region", "componentName": "CascaderSelect", "props": {"label": "地区"}, "target": {"kind": "root"}}),
            ("form.update_component", {"nodeId": "a", "changes": {"showSearch": True}}),
            ("form.update_component_options", {"nodeId": "a", "options": {"dataSource": tree()}}),
        ):
            self.rejected(compile_changes([{"capability": action, "slots": {"payload": payload}}], context, "form_actions"))
        field = {"client_ref": "new_region", "component_name": "CascaderSelect", "label": "地区", "name": "new_region", "required": False}
        result = compile_items([{"capability": "proposal.begin", "slots": {"result_kind": "form_fields", "mode": "append", "request_intent": "other"}},
                                {"capability": "form.field.define", "slots": field}], context)
        self.rejected(result)

    def test_authorization_handler_modes_identity_and_no_partial_results(self):
        context = host()
        for key in ("handlerId", "valueSchema"):
            modified = deepcopy(context)
            modified["capabilities"]["components"]["CascaderSelect"]["properties"]["defaultValue"].pop(key)
            self.rejected(compile_changes([change("defaultValue", [["east", 10]])], modified), "MISSING_COMPOUND_HANDLER")
        for operation in ("set", "clear", "reset"):
            modified = deepcopy(context)
            modified["capabilities"]["components"]["CascaderSelect"]["properties"]["defaultValue"]["handlerId"] = "select-default.v1"
            self.rejected(compile_changes([change("defaultValue", [["east", 10]], operation)], modified), "MISSING_COMPOUND_HANDLER")
        for device, layout in (("mobile", "flow"), ("pc", "grid"), ("mobile", "grid")):
            modified = deepcopy(context)
            modified["canvas"].update(deviceMode=device, layoutMode=layout)
            self.rejected(compile_changes([change("showSearch", True)], modified))
        context["nodePolicies"]["a"]["writable"] = False
        self.rejected(compile_changes([change("showSearch", True)], context), "NODE_READ_ONLY")
        self.rejected(compile_changes([change("multipleContentDisplay", "wrap")]), "PROPERTY_MODE_UNSUPPORTED")
        modified = host()
        modified["nodePolicies"]["a"]["saved"] = True
        modified["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-cascader"
        self.rejected(compile_changes([change("数据源", {"dataSource": tree()})], modified), "SAVED_PROPERTY_LOCKED")
        for prop in ("数据库字段名称", "primaryKey", "singleSelect", "enableColor", "foo.bar"):
            self.rejected(compile_changes([change("showSearch", True), change(prop, "x")]))
        modified = host()
        modified["capabilities"]["components"]["CascaderSelect"]["properties"]["showSearch"]["supported"] = False
        self.rejected(compile_changes([change("showSearch", True)], modified))


if __name__ == "__main__":
    unittest.main()
