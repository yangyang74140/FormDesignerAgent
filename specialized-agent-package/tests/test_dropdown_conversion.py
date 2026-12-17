"""Dropdown conversion facts transcribed from designer meta/setter/catalog, 2026-11-30.

Fixture authorizations cover local rules absent from the real host catalog; they
are deliberately separate from deployment evidence. Expected source inventories
are handwritten from sharedProperties.ts and select-{single,multi}.meta.ts.
"""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_component_reference import describe
from test_form_field_list import assert_action_draft, assert_non_executable, blank_context, compile_fields
from test_properties import change, host, run

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
PROPOSAL = load_compiler_module("proposal")
SHARED_PANEL = {
    "label": "label", "enableCustomTitle": "enableCustomTitle", "customTitle": "customTitle",
    "name": None, "extra": "description", "extraType": "descriptionDisplay",
    "edit": "edit", "display": "display", "disableManualEdit": "disableManualEdit",
    "hideTitle": "titleHidden", "readOnlyDisplay": "readOnlyDisplay", "textAlign": "titleAlign",
    "labelPosition": "titlePosition", "size": "size", "required": "required", "requiredMessage": "requiredMessage",
}
SINGLE_PANEL = {"placeholder": "placeholder", "allowClear": "allowClear", "popupMatchSelectWidth": "popupMatchSelectWidth", "showSearch": "showSearch", "options": "options", "relatedField": "relatedField"}
MULTI_PANEL = {"placeholder": "placeholder", "popupMatchSelectWidth": "popupMatchSelectWidth", "selectAll": "selectAll", "showSearch": "showSearch", "supportReverseSelect": "supportReverseSelect", "options": "options", "relatedField": "relatedField", "maxCountEnable": "maxCountEnable", "maxTagCount": "maxTagCount", "maxCountMessage": "maxCountMessage"}
LIMIT_SCHEMA = {"type": "object", "properties": {"count": {"type": "integer", "minimum": 1, "maximum": 1000}, "message": {"type": "string", "maxLength": 200}}, "required": ["count"], "additionalProperties": False}
PATCH_SCHEMA = {"type": "array", "minItems": 1, "maxItems": 1000, "items": {"type": "object", "properties": {"primaryKey": {"type": "string", "minLength": 1}, "label": {"type": "string", "minLength": 1, "maxLength": 200}, "disabled": {"type": "boolean"}, "color": {"type": "string", "maxLength": 50}}, "required": ["primaryKey"], "additionalProperties": False}}
LABELS = {"placeholder": "占位提示", "allowClear": "清除按钮", "popupMatchSelectWidth": "下拉菜单宽度限制", "showSearch": "可搜索", "defaultValue": "默认值", "selectAll": "全选功能", "supportReverseSelect": "支持反选", "selectionLimit": "最多选择数", "maxCountEnable": "最多选择数开关", "maxTagCount": "最多选择数数值", "maxCountMessage": "提示内容（最多选择数）"}


def dropdown_host(component="SelectSingle", real_catalog=False, raw_array=False):
    context = host(component)
    expected = {value for value in {**SHARED_PANEL, **(SINGLE_PANEL if component == "SelectSingle" else MULTI_PANEL)}.values() if value}
    expected |= {"defaultValue", "enableColor"}
    if component == "SelectMulti":
        expected.add("selectionLimit")
    definitions = {prop: {"operations": ["set", "clear", "unset", "reset", "copy", "query"]} for prop in expected}
    definitions["options"].update(handlerId="option-patches.v1", valueSchema=deepcopy(PATCH_SCHEMA), operations=["set", "query"])
    definitions["enableColor"].update(handlerId="option-color.v1", valueSchema={"type": "boolean"})
    definitions["defaultValue"].update(handlerId="select-default.v1", valueSchema={"type": "string", "maxLength": 100} if component == "SelectSingle" else {"type": "array", "items": {"type": "string", "maxLength": 100}, "maxItems": 1000, "uniqueItems": True})
    if component == "SelectMulti":
        definitions["selectionLimit"].update(handlerId="selection-limit.v1", valueSchema=deepcopy(LIMIT_SCHEMA), default=None)
    if real_catalog:
        for prop in ("enableCustomTitle", "customTitle", "readOnlyDisplay", "relatedField", "enableColor", "maxCountEnable", "maxTagCount", "maxCountMessage"):
            definitions.pop(prop, None)
        for prop, definition in definitions.items():
            definition["operations"] = ["set", "clear", "reset"] if prop in {"placeholder", "description", "requiredMessage", "defaultValue", "selectionLimit"} else ["set", "reset"]
        definitions["options"]["operations"] = ["set"]
        for prop in ("titleAlign", "titlePosition"):
            definitions[prop]["operations"] = ["set", "unset", "reset"]
    context["capabilities"]["components"][component]["properties"] = definitions
    items = [
        {"primaryKey": "pk-a", "value": "business-a", "label": "甲", "activeKey": False, "disabled": False, "color": "#112233", "associateDirectory": "preserve-directory", "opaque": {"preserve": True}},
        {"primaryKey": "pk-b", "value": "business-b", "label": "乙", "activeKey": False, "disabled": True, "color": "#445566"},
    ]
    props = context["currentSchema"]["fields"][0]["props"]
    props.update(defaultValue="" if component == "SelectSingle" else [], options=items if raw_array else {"dataSource": items, "isColor": False, "nextValueSeed": 17, "relatedParentField": {"parentFieldName": "parent", "relations": []}, "opaque": {"keep": True}})
    return context


class DropdownConversionTests(unittest.TestCase):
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
        rules = COMPONENTS.get_component_rules(node["componentName"])
        definitions = context["capabilities"]["components"][node["componentName"]]["properties"]
        for action in self.ready(result):
            payload = action["payload"]
            prop, op = payload["property"], payload["operation"]
            self.assertEqual(action["preconditions"]["before"], rules.snapshot(context["currentSchema"]["fields"][0], prop))
            after = {"exists": True, "value": deepcopy(payload["value"])} if op in ("set", "copy") else rules.after(node, prop, op, {}, definitions[prop])
            rules.simulate(node, prop, after)
        return node["props"]

    def test_saved_single_dropdown_options_and_colors_remain_editable(self):
        for prop, value in (("options", [{"primaryKey": "pk-a", "label": "新选项", "color": "#abcdef"}]),
                            ("enableColor", True)):
            with self.subTest(property=prop):
                context = dropdown_host()
                context["nodePolicies"]["a"]["saved"] = True
                context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-choice"
                before = deepcopy(context)
                result = PROPOSAL.compile_form_proposal({"plan_items": [
                    {"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}},
                    change(prop, value),
                ]}, context)["output"]["form_proposal"]
                applied = self.applied(context, result)
                if prop == "options":
                    self.assertEqual(applied["options"]["dataSource"][0]["label"], "新选项")
                    self.assertEqual(applied["options"]["dataSource"][0]["color"], "#abcdef")
                else:
                    self.assertTrue(applied["options"]["isColor"])
                    self.assertTrue(applied["enableColor"])
                self.assertEqual(context, before)

    def test_independent_panel_inventory_and_registered_semantics(self):
        self.assertEqual(len(SHARED_PANEL), 16)
        for component, panel, count in (("SelectSingle", SINGLE_PANEL, 22), ("SelectMulti", MULTI_PANEL, 26)):
            with self.subTest(component=component):
                self.assertEqual(len({**SHARED_PANEL, **panel}), count)
                mapped = {value for value in {**SHARED_PANEL, **panel}.values() if value}
                self.assertTrue(mapped <= COMPONENTS.property_names(component))
                for prop in ("name", "id", "value", "functionFormula", "monitoredFields", "allowClear" if component == "SelectMulti" else "selectionLimit"):
                    self.assertNotIn(prop, COMPONENTS.property_names(component))
                for prop in mapped:
                    self.assertTrue(COMPONENTS.get_component_rules(component).property_metadata(prop).get("label"), prop)

    def test_source_labels_and_duplicate_parent_names_are_unambiguous(self):
        for component in ("SelectSingle", "SelectMulti"):
            rules = COMPONENTS.get_component_rules(component)
            for prop, label in LABELS.items():
                if prop not in COMPONENTS.property_names(component):
                    continue
                self.assertEqual(rules.property_metadata(prop)["label"], label)
                self.assertEqual(rules.canonical_property(label), prop)
            if component == "SelectMulti":
                self.assertEqual(rules.canonical_property("最多选择数"), "selectionLimit")
                self.assertNotEqual(rules.canonical_property("最多选择数"), "maxTagCount")
            self.assertEqual(rules.property_metadata("size")["options"], [{"value": "medium", "label": "默认"}, {"value": "large", "label": "大"}, {"value": "small", "label": "小"}])
        context = dropdown_host("SelectMulti")
        self.rejected(run([change("全选功能", True), change("全选", False)], context), "PROPERTY_CONFLICT")

    def test_public_compilation_and_model_metadata_use_real_catalog_only(self):
        for component in ("SelectSingle", "SelectMulti"):
            context = dropdown_host(component, real_catalog=True)
            before = deepcopy(context)
            model = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            definitions = context["capabilities"]["components"][component]["properties"]
            self.assertEqual(set(model), set(definitions))
            for prop in ("placeholder", "showSearch", "popupMatchSelectWidth"):
                self.assertEqual(model[prop]["label"], LABELS[prop])
            result = PROPOSAL.compile_form_proposal({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}}, change("可搜索", True)]}, context)["output"]["form_proposal"]
            self.assertEqual(self.ready(result)[0]["payload"]["property"], "showSearch")
            for prop in ("readOnlyDisplay", "enableColor"):
                self.rejected(run([change(prop, True)], context))
            self.assertEqual(context, before)

    def test_rule_explanations_do_not_require_current_value_reads(self):
        for component in ("SelectSingle", "SelectMulti"):
            context = dropdown_host(component)
            context["nodePolicies"]["a"]["canRead"] = False
            result = PROPOSAL.compile_form_proposal(describe(component_name=component), context)["output"]["form_proposal"]
            self.assertEqual(result["status"], "no_change", result)
            for prop in {value for value in {**SHARED_PANEL, **(SINGLE_PANEL if component == "SelectSingle" else MULTI_PANEL)}.values() if value}:
                self.assertIn(f"`{prop}`", result["summary"])
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "可搜索"}}
            self.rejected(run([query], context, "property_query"))

    def test_default_empty_clear_reset_and_missing_null_false_remain_distinct(self):
        for component, empty, selected in (("SelectSingle", "", "business-a"), ("SelectMulti", [], ["business-a"])):
            context = dropdown_host(component)
            node = context["currentSchema"]["fields"][0]
            node["props"]["defaultValue"] = selected
            node["props"]["options"]["dataSource"][0]["activeKey"] = True
            for operation in ("clear", "reset"):
                result = run([change("默认值", operation=operation)], context)
                action = self.ready(result)[0]
                self.assertNotIn("value", action["payload"])
                applied = self.applied(context, result)
                self.assertEqual(applied["defaultValue"], empty)
                self.assertFalse(any(item["activeKey"] for item in applied["options"]["dataSource"]))
                self.assertEqual(applied["defaultValueConfig"], "undefined")
            self.rejected(run([change("defaultValue", operation="unset")], context), "UNSET_UNSUPPORTED")
            rules = COMPONENTS.get_component_rules(component)
            for value in (None, False, empty):
                node["props"]["defaultValue"] = value
                self.assertEqual(rules.snapshot(node, "defaultValue"), {"exists": True, "value": value})
            del node["props"]["defaultValue"]
            self.assertEqual(rules.snapshot(node, "defaultValue"), {"exists": False})
            self.rejected(run([change("defaultValue", None)], context))
            self.rejected(run([change("defaultValue", False)], context))

    def test_default_enables_real_option_and_preserves_array_or_object_identity(self):
        for component, value in (("SelectSingle", "business-b"), ("SelectMulti", ["business-b"])):
            for raw_array in (False, True):
                context = dropdown_host(component, raw_array=raw_array)
                before = deepcopy(context)
                result = run([change("默认选项", value)], context)
                applied = self.applied(context, result)
                options = applied["options"] if raw_array else applied["options"]["dataSource"]
                self.assertTrue(options[1]["activeKey"])
                self.assertFalse(options[1]["disabled"])
                self.assertEqual(options[0]["opaque"], {"preserve": True})
                self.assertEqual(options[0]["associateDirectory"], "preserve-directory")
                self.assertEqual(applied["defaultValueConfig"], "custom")
                self.assertEqual(context, before)
                self.rejected(run([change("defaultValue", "乙" if component == "SelectSingle" else ["乙"])], context), "INVALID_DEFAULT_OPTION")

    def test_real_option_patch_array_preserves_relationships_and_locks(self):
        for component in ("SelectSingle", "SelectMulti"):
            context = dropdown_host(component, real_catalog=True)
            before = deepcopy(context)
            patch = [{"primaryKey": "pk-a", "label": "修改名称"}]
            result = run([change("options", patch)], context)
            applied = self.applied(context, result)
            expected = deepcopy(before["currentSchema"]["fields"][0]["props"]["options"])
            expected["dataSource"][0]["label"] = "修改名称"
            self.assertEqual(applied["options"], expected)
            self.assertEqual(context, before)
            for patch in ([{"primaryKey": "pk-a", "value": "changed"}], [{"primaryKey": "new", "label": "新增"}], [{"primaryKey": "pk-a"}], [{"primaryKey": "pk-a", "label": "  "}], [{"primaryKey": "pk-a", "disabled": True}]):
                self.rejected(run([change("options", patch)], context))
            context["nodePolicies"]["a"]["saved"] = True
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-choice"
            result = run([change("options", [{"primaryKey": "pk-a", "label": "修改"}])], context)
            self.ready(result)
            self.assertEqual(run([change("可搜索", True)], context)["status"], "ready")

    def test_selection_limit_group_and_final_default_dependencies(self):
        context = dropdown_host("SelectMulti")
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(maxCountEnable=True, maxTagCount=1, maxCountMessage="最多一项")
        wanted = ["business-a", "business-b"]
        result = run([change("defaultValue", wanted), change("最多选择数", {"count": 2, "message": "最多两项"})], context)
        actions = self.ready(result)
        self.assertIn(actions[1]["actionId"], actions[0]["dependsOn"])
        self.assertEqual(self.applied(context, result)["maxTagCount"], 2)
        self.rejected(run([change("defaultValue", wanted)], context), "INVALID_DEFAULT_RANGE")
        self.rejected(run([change("defaultValue", wanted), change("selectionLimit", {"count": 2}, selected=False)], context), "SELECTION_DEPENDENCY")
        for value in ({"count": 0}, {"count": 1.5}, {"count": 1001}, {"count": True}, {"count": 1, "message": "x" * 201}, {"count": 1, "unknown": 1}):
            self.rejected(run([change("selectionLimit", value)], context))
        for operation in ("clear", "reset"):
            applied = self.applied(context, run([change("selectionLimit", operation=operation)], context))
            self.assertFalse(applied["maxCountEnable"])
            self.assertNotIn("maxTagCount", applied)
            self.assertNotIn("maxCountMessage", applied)

    def test_count_leaf_snapshot_limits_and_active_defaults(self):
        context = dropdown_host("SelectMulti")
        props = context["currentSchema"]["fields"][0]["props"]
        rules = COMPONENTS.get_component_rules("SelectMulti")
        props["maxCountMessage"] = "orphan"
        self.assertEqual(rules.snapshot(context["currentSchema"]["fields"][0], "selectionLimit"), {"exists": False})
        self.rejected(run([change("maxCountEnable", True)], context), "PROPERTY_CONDITION_UNMET")
        self.ready(run([change("maxCountEnable", True), change("maxTagCount", 1.5)], context))
        props.update(maxCountEnable=True, maxTagCount=1)
        for option in props["options"]["dataSource"]:
            option.update(activeKey=True, disabled=False)
        self.rejected(run([change("selectionLimit", {"count": 1})], context), "INVALID_DEFAULT_RANGE")

    def test_color_snapshot_prefers_option_container_and_preserves_explicit_false(self):
        for component in ("SelectSingle", "SelectMulti"):
            context = dropdown_host(component)
            node = context["currentSchema"]["fields"][0]
            rules = COMPONENTS.get_component_rules(component)
            node["props"]["enableColor"] = True
            self.assertEqual(rules.snapshot(node, "enableColor"), {"exists": True, "value": False})
            del node["props"]["options"]["isColor"]
            node["props"]["enableColor"] = False
            self.assertEqual(rules.snapshot(node, "enableColor"), {"exists": True, "value": False})
            del node["props"]["enableColor"]
            self.assertEqual(rules.snapshot(node, "enableColor"), {"exists": False})
            node["props"]["options"]["isColor"] = True
            result = run([change("enableColor", False)], context)
            action = self.ready(result)[0]
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": True})
            applied = self.applied(context, result)
            self.assertFalse(applied["enableColor"])
            self.assertFalse(applied["options"]["isColor"])
            self.assertTrue(all(item["color"] is None for item in applied["options"]["dataSource"]))

    def test_boolean_defaults_and_query_copy_keep_real_source_permissions(self):
        for component in ("SelectSingle", "SelectMulti"):
            context = dropdown_host(component)
            for prop, expected in (("showSearch", False), ("popupMatchSelectWidth", False), ("allowClear", True)) if component == "SelectSingle" else (("showSearch", False), ("popupMatchSelectWidth", False), ("selectAll", False), ("supportReverseSelect", True)):
                context["currentSchema"]["fields"][0]["props"][prop] = not expected
                applied = self.applied(context, run([change(prop, operation="reset")], context))
                self.assertIs(applied[prop], expected)
                self.rejected(run([change(prop, None)], context))
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认选项"}}
            result = run([query], context, "property_query")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": True, "value": "" if component == "SelectSingle" else []})
            source = deepcopy(context["currentSchema"]["fields"][0])
            source.update(id="source")
            source["props"].update(name="source", defaultValue="business-b" if component == "SelectSingle" else ["business-b"])
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["source"] = deepcopy(context["nodePolicies"]["a"])
            result = run([change("默认值", operation="copy", source_node_id="source", source_property="默认选项")], context)
            payload = self.ready(result)[0]["payload"]
            self.assertEqual(payload["value"], source["props"]["defaultValue"])
            self.assertEqual(payload["sourceProperty"], "defaultValue")
            self.assertTrue(payload["sourceSnapshot"]["stored"]["exists"])
            context["nodePolicies"]["source"]["canRead"] = False
            self.rejected(run([change("defaultValue", operation="copy", source_node_id="source")], context))

    def test_scope_and_new_field_ir_remain_bounded(self):
        for component in ("SelectSingle", "SelectMulti"):
            for device in ("pc", "mobile"):
                for layout in ("flow", "grid"):
                    context = dropdown_host(component)
                    context["canvas"].update(deviceMode=device, layoutMode=layout)
                    result = run([change("可搜索", True)], context)
                    self.assertEqual(result["status"], "ready" if (device, layout) == ("pc", "flow") else "unsupported", result)
            field = {"client_ref": "new_choice", "component_name": component, "label": "选择", "name": "new_choice", "options": [{"label": "甲", "value": "business-a"}], "showSearch": True}
            result = compile_fields([field], deepcopy(blank_context()))
            self.assertEqual(result["status"], "unsupported", result)
            assert_non_executable(self, result)


if __name__ == "__main__":
    unittest.main()
