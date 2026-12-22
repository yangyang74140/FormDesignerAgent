"""Source-derived conversion tests; catalog grants are test-only, not real host support."""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change

COMPONENTS = load_compiler_module("components")
REGISTRY = load_compiler_module("components.registry")
MODEL = load_compiler_module("model_context")
VALIDATION = load_compiler_module("components.validation")
DEFINITIONS = {name: load_compiler_module("components.definitions." + name) for name in (
    "CustomDatasourceCascader", "RepeatCycle", "MessageRemind")}
LABELS = {"CustomDatasourceCascader": "数据级联", "RepeatCycle": "重复周期", "MessageRemind": "消息提醒"}
# Independent source: sharedProperties.ts composition; no relatedField is composed.
COMMON_LABELS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
}
SOURCE_LABELS = {
    "CustomDatasourceCascader": {**COMMON_LABELS, "associateForm": "关联表单", "parentId": "父级ID",
        "selectLabel": "数据标题（label）", "selectValue": "数据内容（value）", "isCustom": "自定义标识",
        "condition": "条件配置", "customOption": "数据源", "enableAdd": "开启新增",
        "showSearch": "显示搜索", "hasClear": "清除按钮", "placeholder": "占位提示",
        "defaultValue": "默认值", "functionFormula": "functionFormula"},
    "RepeatCycle": {**COMMON_LABELS, "defaultValue": "默认值", "functionFormula": "functionFormula"},
    "MessageRemind": {**COMMON_LABELS, "defaultValue": "默认值", "functionFormula": "functionFormula"},
}


def tree():
    return [{"label": "总部", "value": "head", "children": [{"label": "财务", "value": 1}]}]


def weekly():
    return {"type": "weekly", "interval": 2, "weekdays": [1, 5], "endType": "count", "count": 10}


def reminder():
    return {"enabled": True, "roles": ["creator", "participant"],
        "beforeStart": {"mode": "preset", "minutes": 10}, "beforeEnd": {"mode": "custom", "minutes": 122}}


def host(component="RepeatCycle"):
    module = DEFINITIONS[component]
    definitions = {prop: {"operations": ["set", "clear", "reset", "unset", "copy", "query"]}
        for prop in SOURCE_LABELS[component]}
    for prop, rule in module.PROPERTIES.items():
        if rule.handler_required:
            definitions[prop].update(handlerId="test." + component + "." + prop + ".v1",
                valueSchema=deepcopy(module._tree_schema(3) if prop == "customOption" else rule.schema or {"type": "string"}))
            if prop == "customOption":
                definitions[prop]["valueSchema"] = {"type": "object", "properties": {"dataSource": module._tree_schema(3)}, "required": ["dataSource"], "additionalProperties": False}
    props = {"label": LABELS[component], "name": "test_field", "keep": {"opaque": True},
        "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False}}
    if component == "CustomDatasourceCascader":
        props.update(customOption={"dataSource": tree(), "dataSourceOrigin": "manual", "keep": "container"},
            defaultValue={"value": [], "valueSeq": {"head": 7}}, hasClear=False)
    else:
        props["defaultValue"] = deepcopy(module.DEFAULT)
    return {
        "target": {"schemaId": "static-test-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": component, "props": props}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "test-only.static.v1",
            "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"],
            "supportedActionVersions": ["form_change_actions.v1"],
            "components": {component: {"properties": definitions}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    begin = {"result_kind": kind, "request_intent": "other"}
    if kind in {"form_fields", "form_actions"}:
        begin["mode"] = "append"
    return compile_items([{"capability": "proposal.begin", "slots": begin}, *items], context or host())


class CascadeCycleReminderRuleTests(unittest.TestCase):
    def test_source_inventory_all_labels_and_aliases(self):
        for name, labels in SOURCE_LABELS.items():
            rules = REGISTRY._compose(DEFINITIONS[name])
            self.assertEqual(set(rules.properties), set(labels))
            for prop, label in labels.items():
                with self.subTest(component=name, prop=prop):
                    self.assertEqual(rules.property_metadata(prop)["label"], label)
                    self.assertEqual(rules.canonical_property(label), prop)
                    for alias in rules.properties[prop].aliases:
                        self.assertEqual(rules.canonical_property(alias), prop)
            for prop in ("relatedField", "monitoredFields", "monitoredType", "disabled", "valueSeq", "value"):
                self.assertNotIn(prop, rules.properties)

    def test_repeat_bounded_rule_union_and_real_dates(self):
        module = DEFINITIONS["RepeatCycle"]
        values = [module.DEFAULT, weekly(),
            {"type": "daily", "interval": 99, "endType": "until", "until": "2028-02-29"},
            {"type": "monthly", "interval": 1, "monthDay": 31, "endType": "count", "count": 999},
            {"type": "yearly", "interval": 1, "month": 2, "monthDay": 29, "endType": "count", "count": 1},
            {"type": "weekdays", "endType": "count", "count": 10}]
        for value in values:
            self.assertTrue(module.validate({}, "defaultValue", value))
        invalid = [None, "weekly", {"type": "none", "count": 10},
            {**weekly(), "weekdays": []}, {**weekly(), "weekdays": [1, 1]},
            {**weekly(), "weekdays": [True]}, {**weekly(), "weekdays": [7]},
            {**weekly(), "interval": 0}, {**weekly(), "interval": 100}, {**weekly(), "count": 1000},
            {**weekly(), "count": 1.5}, {**weekly(), "formula": "x"},
            {"type": "yearly", "interval": 1, "month": 4, "monthDay": 31, "endType": "count", "count": 1},
            {"type": "daily", "interval": 1, "endType": "until", "until": "2027-02-29"}]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(VALIDATION.Rejected):
                module.validate({}, "defaultValue", value)

    def test_reminder_roles_are_static_not_remote_people(self):
        module = DEFINITIONS["MessageRemind"]
        for value in (module.DEFAULT, reminder(), {**reminder(), "beforeStart": {"mode": "custom", "minutes": 59999}},
                {**reminder(), "beforeStart": {"mode": "none", "minutes": 0}, "beforeEnd": {"mode": "none", "minutes": 0}}):
            self.assertTrue(module.validate({}, "defaultValue", value))
        invalid = [True, {**reminder(), "enabled": "true"}, {**reminder(), "roles": []},
            {**reminder(), "roles": ["user-id"]}, {**reminder(), "roles": ["creator", "creator"]},
            {**reminder(), "roles": [{"id": "fake"}]}, {**reminder(), "enabled": False},
            {**reminder(), "channel": "sms"}]
        for minutes in (0, -1, 60000, True, "10", float("inf"), 1.5):
            invalid.append({**reminder(), "beforeStart": {"mode": "custom", "minutes": minutes}})
        invalid.extend([{**reminder(), "beforeStart": {"mode": "preset", "minutes": 7}},
            {**reminder(), "beforeStart": {"mode": "none", "minutes": 5}},
            {**reminder(), "beforeStart": {"mode": "custom", "minutes": 2, "hours": 1}}])
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(VALIDATION.Rejected):
                module.validate({}, "defaultValue", value)

    def test_deferred_hooks_reject_every_write_even_if_host_grants(self):
        for name, module in DEFINITIONS.items():
            props = module.DEFERRED_LABELS if name == "CustomDatasourceCascader" else ["functionFormula"]
            rules = REGISTRY._compose(module)
            for prop in props:
                for op in ("set", "clear", "unset", "reset", "copy"):
                    with self.subTest(component=name, prop=prop, operation=op), self.assertRaises(VALIDATION.Rejected) as caught:
                        rules.validate_handler(prop, {"handlerId": "test.remote.v1", "valueSchema": {"type": "string"}})
                    self.assertEqual(caught.exception.code, "INTERFACE_CONFIGURATION_DEFERRED")

    def test_defaults_and_clear_are_atomic_and_detached(self):
        for name in ("RepeatCycle", "MessageRemind"):
            module = DEFINITIONS[name]
            rules = REGISTRY._compose(module)
            node = host(name)["currentSchema"]["fields"][0]
            original = deepcopy(node)
            for op in ("clear", "reset"):
                candidate = deepcopy(node)
                after = rules.after(node, "defaultValue", op, {}, {})
                rules.simulate(candidate, "defaultValue", after)
                rules.validate_candidate(candidate, "defaultValue")
                self.assertEqual(candidate["props"]["defaultValue"], module.DEFAULT)
                candidate["props"]["defaultValue"]["mutated"] = True
                self.assertNotIn("mutated", module.DEFAULT)
            self.assertEqual(node, original)
            self.assertEqual(rules.default("readOnlyDisplay"), (True, True))

    def test_datasource_manual_marker_bounds_identity_and_metadata(self):
        module = DEFINITIONS["CustomDatasourceCascader"]
        rules = REGISTRY._compose(module)
        node = host("CustomDatasourceCascader")["currentSchema"]["fields"][0]
        node["props"]["customOption"]["dataSource"][0]["serverMeta"] = {"keep": True}
        original = deepcopy(node)
        proposed = {"dataSource": tree()}
        proposed["dataSource"][0]["label"] = "集团总部"
        rules.simulate(node, "customOption", {"exists": True, "value": proposed})
        self.assertEqual(node["props"]["customOption"]["dataSourceOrigin"], "manual")
        self.assertEqual(node["props"]["customOption"]["keep"], "container")
        self.assertEqual(node["props"]["customOption"]["dataSource"][0]["serverMeta"], {"keep": True})
        self.assertTrue(rules.matches("customOption", rules.snapshot(node, "customOption"), {"exists": True, "value": proposed}))
        for value in ({"dataSource": []}, {"dataSource": [{"label": "new", "value": "new"}]},
                {"dataSource": tree(), "dataSourceOrigin": "remote"},
                {"dataSource": [{"label": "new", "value": "new", "formId": "fake"}]},
                {"dataSource": [{"label": "a", "value": 1}, {"label": "b", "value": "1"}]}):
            with self.subTest(value=value), self.assertRaises(VALIDATION.Rejected):
                rules.simulate(deepcopy(original), "customOption", {"exists": True, "value": value})
        for count in (16, 17):
            nested = [{"label": "leaf", "value": "leaf"}]
            for index in range(count - 1):
                nested = [{"label": str(index), "value": str(index), "children": nested}]
            if count == 16:
                module._new_tree({"dataSource": nested})
            else:
                with self.assertRaises(VALIDATION.Rejected):
                    module._new_tree({"dataSource": nested})
        with self.assertRaises(VALIDATION.Rejected):
            module._new_tree({"dataSource": [{"label": str(i), "value": i} for i in range(1001)]})


class CascadeCycleReminderPublicTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_registered_public_inventory_and_knowledge_without_read_grant(self):
        for name, labels in SOURCE_LABELS.items():
            self.assertEqual(COMPONENTS.property_names(name), set(labels))
            context = host(name)
            context["nodePolicies"]["a"]["canRead"] = False
            context["currentSchema"]["fields"][0]["props"]["label"] = "private-current-label"
            result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": LABELS[name]}}], context, "component_description")
            self.assertEqual(result["status"], "no_change", result)
            for prop, label in labels.items():
                self.assertIn("`" + prop + "`", result["summary"])
                self.assertIn(label, result["summary"])
            self.assertNotIn("private-current-label", result["summary"])
            self.assertIn("PC Flow", result["summary"])

    def test_model_metadata_labels_options_do_not_mutate_or_grant(self):
        for name, labels in SOURCE_LABELS.items():
            context = host(name)
            before = deepcopy(context)
            visible = MODEL.model_host_context(context)["capabilities"]["components"][name]["properties"]
            self.assertEqual(context, before)
            for prop, label in labels.items():
                self.assertEqual(visible[prop]["label"], label)
            context["capabilities"]["components"].clear()
            self.rejected(compile_changes([change("字段标题", "new")], context))

    def test_legal_defaults_static_without_runtime_service(self):
        for name, value in (("RepeatCycle", weekly()), ("MessageRemind", reminder()),
                ("CustomDatasourceCascader", {"value": ["head", 1]})):
            context = host(name)
            before = deepcopy(context)
            action = self.ready(compile_changes([change("默认值", value)], context))[0]
            self.assertEqual(action["payload"]["value"], value)
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": before["currentSchema"]["fields"][0]["props"]["defaultValue"]})
            self.assertNotIn("after", action)
            self.assertEqual(context, before)
            self.assertEqual(action["dependsOn"], [])

    def test_scalar_false_required_dependency_and_saved_behavior(self):
        for name in LABELS:
            context = host(name)
            context["nodePolicies"]["a"]["saved"] = True
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-component"
            self.ready(compile_changes([change("自定义标题", True), change("自定义标题文字", "new")], context))
            result = compile_changes([change("提示内容", "必填提示"), change("必填", True)], context)
            actions = self.ready(result)
            self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
            self.rejected(compile_changes([change("提示内容", "x"), change("必填", True, selected=False)], context), "SELECTION_DEPENDENCY")
            self.ready(compile_changes([change("只读显示", False)], context))
        context = host("CustomDatasourceCascader")
        self.ready(compile_changes([change("显示搜索", False), change("开启新增", True), change("清除按钮", True)], context))
        context["currentSchema"]["fields"][0]["props"]["allowClear"] = True
        self.rejected(compile_changes([change("清除按钮", False)], context), "DATASOURCE_CLEAR_SHADOWED")

    def test_composite_handler_and_schema_permissions_required_for_all_operations(self):
        for name in LABELS:
            for operation in ("set", "clear", "reset", "copy"):
                context = host(name)
                source = deepcopy(context["currentSchema"]["fields"][0])
                source["id"] = "b"
                context["currentSchema"]["fields"].append(source)
                context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
                item = change("默认值", weekly() if name == "RepeatCycle" else reminder() if name == "MessageRemind" else {"value": []}, operation,
                    **({"source_node_id": "b"} if operation == "copy" else {}))
                for handler in (None, "scalar.v1", "modeled-default.v1", "option-patches.v1"):
                    context["capabilities"]["components"][name]["properties"]["defaultValue"]["handlerId"] = handler
                    self.rejected(compile_changes([item], context), "MISSING_COMPOUND_HANDLER")

    def test_deferred_properties_all_operations_public_path(self):
        for name, module in DEFINITIONS.items():
            for prop in (module.DEFERRED_LABELS if name == "CustomDatasourceCascader" else ["functionFormula"]):
                for op in ("set", "clear", "unset", "reset", "copy"):
                    with self.subTest(component=name, prop=prop, operation=op):
                        self.rejected(compile_changes([change(prop, "fake", op, **({"source_node_id": "a"} if op == "copy" else {}))], host(name)), "INTERFACE_CONFIGURATION_DEFERRED")

    def test_clear_reset_query_copy_no_change_and_before_absence(self):
        for name, value in (("RepeatCycle", weekly()), ("MessageRemind", reminder())):
            context = host(name)
            context["currentSchema"]["fields"][0]["props"]["defaultValue"] = value
            for operation in ("clear", "reset"):
                action = self.ready(compile_changes([change("默认值", operation=operation)], context))[0]
                self.assertNotIn("value", action["payload"])
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认值"}}
            result = compile_changes([query], context, "property_query")
            self.assertEqual(result["presentation"]["items"][0]["resolvedValue"], value)
            self.assertEqual(compile_changes([change("默认值", value)], context)["status"], "no_change")
            source = deepcopy(context["currentSchema"]["fields"][0])
            source["id"] = "b"
            source["props"]["defaultValue"] = deepcopy(DEFINITIONS[name].DEFAULT)
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            action = self.ready(compile_changes([change("默认值", operation="copy", source_node_id="b")], context))[0]
            self.assertEqual(action["payload"]["value"], DEFINITIONS[name].DEFAULT)
            self.assertEqual(action["payload"]["sourceSnapshot"]["stored"], {"exists": True, "value": DEFINITIONS[name].DEFAULT})
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(compile_changes([change("默认值", operation="copy", source_node_id="b")], context))
            context["currentSchema"]["fields"][0]["props"].pop("defaultValue")
            action = self.ready(compile_changes([change("默认值", value)], context))[0]
            self.assertEqual(action["preconditions"]["before"], {"exists": False})

    def test_tree_default_dependency_final_candidate_metadata_and_copy(self):
        context = host("CustomDatasourceCascader")
        desired = {"dataSource": tree()}
        desired["dataSource"][0]["children"].append({"label": "研发", "value": 2})
        items = [change("默认值", {"value": ["head", 2]}), change("数据源", desired)]
        actions = self.ready(compile_changes(items, context))
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        items[1]["slots"]["selected"] = False
        self.rejected(compile_changes(items, context), "SELECTION_DEPENDENCY")
        for value in ({"value": ["head"]}, {"value": ["head", "1"]}, {"value": ["head", 99]},
                {"value": ["head", 1], "valueSeq": {}}, ["head", 1], {"value": [True]}):
            self.rejected(compile_changes([change("默认值", value)], context))
        node = deepcopy(context["currentSchema"]["fields"][0])
        module = DEFINITIONS["CustomDatasourceCascader"]
        rules = REGISTRY._compose(module)
        after = rules.after(node, "defaultValue", "set", {"value": {"value": ["head", 1]}}, {})
        rules.simulate(node, "defaultValue", after)
        rules.validate_compound(node, "defaultValue", after["value"], {}, [deepcopy(node)], [node])
        self.assertEqual(node["props"]["defaultValue"]["valueSeq"], {"head": 7})
        self.assertEqual(node["props"]["defaultValue"]["dataSource"], tree())
        self.assertEqual(module.normalize_copy("defaultValue", node["props"]["defaultValue"]), {"value": ["head", 1]})
        self.rejected(compile_changes([change("数据源", operation="copy", source_node_id="a")], context), "DATASOURCE_COPY_UNSUPPORTED")
        context["currentSchema"]["fields"][0]["props"]["defaultValue"]["value"] = ["head", 1]
        disabled = {"dataSource": tree()}
        disabled["dataSource"][0]["children"][0]["disabled"] = True
        self.rejected(compile_changes([change("默认值", {"value": []}), change("数据源", disabled)], context), "DATASOURCE_DEFAULT_CLEAR_REQUIRED")

    def test_public_invalid_composites_and_no_partial_batch(self):
        for name, value in (("RepeatCycle", {**weekly(), "weekdays": [1, 1.0]}),
                ("MessageRemind", {**reminder(), "roles": ["person-id"]}),
                ("CustomDatasourceCascader", {"value": ["head", "1"]})):
            context = host(name)
            original = deepcopy(context)
            result = compile_changes([change("字段标题", "valid-title"), change("默认值", value)], context)
            self.rejected(result)
            self.assertEqual(context, original)
            context["capabilities"]["components"][name]["properties"]["defaultValue"].pop("valueSchema")
            self.rejected(compile_changes([change("默认值", value)], context), "MISSING_COMPOUND_HANDLER")

    def test_manual_tree_empty_reset_legacy_source_and_default_clear(self):
        name = "CustomDatasourceCascader"
        context = host(name)
        props = context["currentSchema"]["fields"][0]["props"]
        props["customOption"].pop("dataSourceOrigin")
        self.ready(compile_changes([change("默认值", {"value": ["head", 1]})], context))
        props["customOption"]["dataSourceOrigin"] = "remote"
        self.rejected(compile_changes([change("默认值", {"value": ["head", 1]})], context), "INTERFACE_CONFIGURATION_DEFERRED")
        props["customOption"]["dataSourceOrigin"] = "manual"
        props["defaultValue"].update(value=["head", 1], dataSource=tree())
        for operation in ("clear", "reset"):
            action = self.ready(compile_changes([change("默认值", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
            self.rejected(compile_changes([change("数据源", operation=operation)], context), "DATASOURCE_REFERENCE_CHECK_REQUIRED")
        context = host(name)
        context["currentSchema"]["fields"][0]["props"]["customOption"] = {"dataSource": []}
        for operation in ("clear", "reset"):
            self.ready(compile_changes([change("数据源", operation=operation)], context))
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "数据源"}}
        result = compile_changes([query], context, "property_query")
        self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": True, "value": {"dataSource": []}})

    def test_formula_history_cannot_be_overwritten_by_defaults_or_manual_tree(self):
        for name in LABELS:
            context = host(name)
            context["currentSchema"]["fields"][0]["props"]["defaultValueConfig"] = "formula"
            for op in ("set", "clear", "reset"):
                value = weekly() if name == "RepeatCycle" else reminder() if name == "MessageRemind" else {"value": []}
                self.rejected(compile_changes([change("默认值", value, op)], context), "INTERFACE_CONFIGURATION_DEFERRED")
            if name == "CustomDatasourceCascader":
                self.rejected(compile_changes([change("数据源", {"dataSource": tree()})], context), "INTERFACE_CONFIGURATION_DEFERRED")

    def test_modes_permissions_and_unknown_properties(self):
        for name in LABELS:
            for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context = host(name)
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                self.rejected(compile_changes([change("字段标题", "new")], context))
                result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": name}}], context, "component_description")
                self.assertEqual(result["status"], "no_change", result)
            for prop in ("relatedField", "valueSeq", "monitoredFields", "disabled", "数据库字段名称", "beforeStart"):
                self.rejected(compile_changes([change(prop, "fake")], host(name)))
            context = host(name)
            context["nodePolicies"]["a"]["writable"] = False
            self.rejected(compile_changes([change("字段标题", "new")], context), "NODE_READ_ONLY")

    def test_generic_extensions_cannot_bypass_interface_deferral_by_target_alias(self):
        selectors = ({"nodeId": "a"}, {"fieldId": "a"}, {"useSelection": True},
            {"targetFieldId": "a"}, {"fieldRef": "a"})
        for name in LABELS:
            for action in ("form.set_formula", "form.upsert_linkage", "form.set_validation"):
                for selector in selectors:
                    with self.subTest(component=name, action=action, selector=selector):
                        context = host(name)
                        context["capabilities"]["actions"] = [action]
                        context["capabilities"]["dataSources"] = [{"id": "registered-source"}]
                        payload = {**selector, **({"formula": {"formulaContent": "manual-formula"}}
                            if action == "form.set_formula" else {"dataSourceId": "registered-source"})}
                        item = {"capability": action, "slots": {"payload": payload}}
                        self.rejected(compile_changes([item], context, "form_actions"), "UNSUPPORTED_CAPABILITY")

    def test_raw_actions_and_generation_cannot_bypass_property_conversion(self):
        for name in LABELS:
            context = host(name)
            context["capabilities"]["actions"] = ["form.add_component", "form.update_component"]
            catalog = context["capabilities"]["components"][name]
            catalog["writableProps"] = ["label", "name", "defaultValue", "associateForm"]
            item = {"capability": "form.update_component", "slots": {"payload": {"nodeId": "a", "changes": {"defaultValue": {"fake": True}}}}}
            self.rejected(compile_changes([item], context, "form_actions"))
            item = {"capability": "form.add_component", "slots": {"payload": {"clientRef": "new-static", "componentName": name, "props": {"label": "new", "name": "new_static", "defaultValue": {"fake": True}}}}}
            self.rejected(compile_changes([item], context, "form_actions"))
            item = {"capability": "form.field.define", "slots": {"client_ref": "new-static", "component_name": name, "label": "new", "name": "new_static", "required": False}}
            self.rejected(compile_changes([item], context, "form_fields"))


if __name__ == "__main__":
    unittest.main()
