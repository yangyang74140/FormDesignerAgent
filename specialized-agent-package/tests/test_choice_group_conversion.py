"""Source-led Radio.Group/CheckboxGroup conversion, not registry-derived coverage.

2026-11-30 sources: radio-group.meta.ts, checkbox-group.meta.ts,
sharedProperties.ts and CustomComplexOptionSetter. Both groups are absent from the
real AI creation/property catalogs. The fixture below explicitly grants local
rule-test authorization; it does not describe a deployed designer capability.
"""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_component_reference import describe
from test_form_field_list import assert_action_draft, assert_non_executable, blank_context, compile_fields
from test_properties import change

COMPONENTS = load_compiler_module("components")
PROPOSAL = load_compiler_module("proposal")
MODEL = load_compiler_module("model_context")
CHOICE = load_compiler_module("components.definitions._shared.choice")
GROUPS = {"Radio.Group": "单选框", "CheckboxGroup": "复选框"}
# Six BASE, eight LAYOUT and two applicable buildValidationFields entries.
SHARED_PANEL = {
    "label": "label", "enableCustomTitle": "enableCustomTitle", "customTitle": "customTitle",
    "name": None, "extra": "description", "extraType": "descriptionDisplay",
    "edit": "edit", "display": "display", "disableManualEdit": "disableManualEdit",
    "hideTitle": "titleHidden", "readOnlyDisplay": "readOnlyDisplay", "textAlign": "titleAlign",
    "labelPosition": "titlePosition", "size": "size", "required": "required", "requiredMessage": "requiredMessage",
}
SOURCE_PANEL = {
    "Radio.Group": {**SHARED_PANEL, "direction": "direction", "options": "options", "relatedField": "relatedField"},
    "CheckboxGroup": {**SHARED_PANEL, "options": "options", "direction": "direction", "supportReverseSelect": "supportReverseSelect", "relatedField": "relatedField"},
}
# Dynamic setter writes defaultValue and enableColor in addition to options.
EXPECTED = {component: frozenset(value for value in panel.values() if value) | {"defaultValue", "enableColor", "relatedParentField"}
            for component, panel in SOURCE_PANEL.items()}
LABELS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸", "required": "必填",
    "requiredMessage": "提示内容（必填）", "direction": "排列方向", "options": "自定义选项",
    "relatedField": "选择关联表单字段", "relatedParentField": "关联父字段", "defaultValue": "默认值", "enableColor": "颜色", "supportReverseSelect": "支持反选",
}
PATCH_SCHEMA = {
    "type": "array", "minItems": 1, "maxItems": 1000,
    "items": {"type": "object", "properties": {
        "primaryKey": {"type": "string", "minLength": 1, "maxLength": 100},
        "label": {"type": "string", "minLength": 1, "maxLength": 200},
        "disabled": {"type": "boolean"}, "color": {"type": "string", "maxLength": 50},
    }, "required": ["primaryKey"], "additionalProperties": False},
}


def group_host(component="Radio.Group", *, array=False, real_catalog=False):
    definitions = {prop: {"operations": ["set", "clear", "unset", "reset", "copy", "query"]}
                   for prop in EXPECTED[component]}
    definitions["options"].update(handlerId="option-patches.v1", valueSchema=deepcopy(PATCH_SCHEMA), operations=["set", "query", "copy"])
    definitions["enableColor"].update(handlerId="choice-color.v1", valueSchema={"type": "boolean"})
    options = [{"primaryKey": "pk-a", "value": "red", "label": "红色", "disabled": False,
                "activeKey": False, "color": "#FF0000", "persistedExtra": {"keep": True}},
               {"primaryKey": "pk-b", "value": "blue", "label": "蓝色", "disabled": False,
                "activeKey": False, "color": "#0000FF"}]
    props = {"label": GROUPS[component], "name": "choice", "identifiers": {"name": "choice"},
             "defaultValue": "" if component == "Radio.Group" else [], "direction": "horizontal",
             "enableColor": False, **({"supportReverseSelect": True} if component == "CheckboxGroup" else {}),
             "options": options if array else {"dataSource": options, "isColor": False, "nextValueSeed": 3,
                                                "relatedParentField": {"parentFieldName": "parent", "relations": []},
                                                "persistedContainerExtra": {"keep": True}},
             "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False}}
    context = {
        "target": {"schemaId": "form", "revision": "r1"}, "canvas": {"deviceMode": "pc", "layoutMode": "flow"},
        "currentSchema": {"fields": [{"id": "a", "componentName": component, "props": props}], "props": {}},
        "selection": {"nodeId": "a"}, "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
        "capabilities": {"catalogVersion": "local-choice-rules-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
                         "supportedPresentationKinds": ["shared.form-change-confirm"], "components": {component: {"properties": definitions}}},
        "supportedActionVersions": {"form_change_actions.v1": True},
    }
    if real_catalog:
        # Both groups are absent from createPropertyDefinitions()/VERIFIED_CREATION_COMPONENTS.
        context["capabilities"]["components"] = {}
    return context


def compile_changes(items, context, kind="property_changes"):
    return PROPOSAL.compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": {"result_kind": kind, "summary": "修改分组选项"}}, *items,
    ]}, context)["output"]["form_proposal"]


class ChoiceGroupConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def apply(self, context, result):
        node = deepcopy(context["currentSchema"]["fields"][0])
        rules = COMPONENTS.get_component_rules(node["componentName"])
        definitions = context["capabilities"]["components"][node["componentName"]]["properties"]
        for action in self.ready(result):
            payload = action["payload"]
            prop, op = payload["property"], payload["operation"]
            after = {"exists": True, "value": deepcopy(payload["value"])} if op in {"set", "copy"} else rules.after(node, prop, op, {}, definitions[prop])
            rules.simulate(node, prop, after)
        return node

    def test_complete_independent_panel_and_setter_inventory(self):
        self.assertEqual(len(SHARED_PANEL), 16)
        self.assertEqual({key: len(value) for key, value in SOURCE_PANEL.items()}, {"Radio.Group": 19, "CheckboxGroup": 20})
        self.assertEqual({key: len(value) for key, value in EXPECTED.items()}, {"Radio.Group": 21, "CheckboxGroup": 22})
        for component in GROUPS:
            self.assertEqual(COMPONENTS.property_names(component), EXPECTED[component])
            rules = COMPONENTS.get_component_rules(component)
            for prop in EXPECTED[component]:
                self.assertEqual(rules.property_metadata(prop)["label"], LABELS[prop], (component, prop))
                self.assertEqual(rules.canonical_property(LABELS[prop]), prop)
            for invented in ("placeholder", "allowClear", "showSearch", "popupMatchSelectWidth", "selectAll", "selectionLimit",
                             "maxCountEnable", "maxTagCount", "maxCountMessage", "cardStyle", "radioType", "isUnique"):
                self.assertNotIn(invented, EXPECTED[component])
                self.rejected(compile_changes([change(invented, True)], group_host(component)))
        self.rejected(compile_changes([change("支持反选", False)], group_host("Radio.Group")))

    def test_all_names_model_metadata_and_reference_are_visible_without_new_authority(self):
        for component, label in GROUPS.items():
            context = group_host(component)
            before = deepcopy(context)
            definitions = context["capabilities"]["components"][component]["properties"]
            model = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            self.assertEqual(set(model), set(definitions) - {"relatedField", "relatedParentField"})
            for prop in set(model):
                self.assertEqual(model[prop]["label"], LABELS[prop])
            self.assertEqual(model["direction"]["options"], [{"value": "horizontal", "label": "横向排列"}, {"value": "vertical", "label": "纵向排列"}])
            self.assertEqual(context, before)
            context["nodePolicies"]["a"]["canRead"] = False
            context["resolvedProperties"] = {"a": {"direction": {"resolvedValue": "PRIVATE_CURRENT_VALUE"}}}
            result = PROPOSAL.compile_form_proposal(describe(component_name=label), context)["output"]["form_proposal"]
            self.assertEqual(result["status"], "no_change", result)
            assert_non_executable(self, result)
            for prop in EXPECTED[component]:
                self.assertIn(f"`{prop}`", result["summary"])
            self.assertNotIn("PRIVATE_CURRENT_VALUE", result["summary"])
            single = PROPOSAL.compile_form_proposal(describe(component_name=component, property="排列方向"), {})["output"]["form_proposal"]
            self.assertEqual(single["status"], "no_change", single)
            self.assertIn("横向排列", single["summary"])

    def test_direction_and_reverse_values_operations_and_history_shadow(self):
        for component in GROUPS:
            context = group_host(component)
            rules = COMPONENTS.get_component_rules(component)
            self.assertEqual(rules.default("direction"), (True, "horizontal"))
            result = compile_changes([change("排列方向", "vertical")], context)
            self.assertEqual(self.apply(context, result)["props"]["direction"], "vertical")
            for invalid in ("ver", "card", "left", True, None, 1):
                self.rejected(compile_changes([change("direction", invalid)], context))
            context["currentSchema"]["fields"][0]["props"]["direction"] = "vertical"
            for op in ("reset", "copy"):
                if op == "copy":
                    source = deepcopy(context["currentSchema"]["fields"][0]); source["id"] = "b"
                    source["props"]["direction"] = "horizontal"
                    context["currentSchema"]["fields"].append(source)
                    context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
                    item = change("排列方向", operation="copy", source_node_id="b", source_property="排列方向")
                else:
                    item = change("排列方向", operation=op)
                self.assertEqual(self.apply(context, compile_changes([item], context))["props"]["direction"], "horizontal")
            for legacy in ("itemDirection", "radioGroupItemDirection" if component == "Radio.Group" else "checkboxGroupItemDirection"):
                context = group_host(component)
                context["currentSchema"]["fields"][0]["props"].update(direction="vertical", **{legacy: "ver"})
                self.rejected(compile_changes([change("direction", "horizontal")], context), "DIRECTION_SHADOWED")
                self.rejected(compile_changes([change("direction", operation="reset")], context), "DIRECTION_SHADOWED")
        context = group_host("CheckboxGroup")
        self.assertEqual(self.apply(context, compile_changes([change("支持反选", False)], context))["props"]["supportReverseSelect"], False)
        context["currentSchema"]["fields"][0]["props"]["supportReverseSelect"] = False
        self.assertTrue(self.apply(context, compile_changes([change("支持反选", operation="reset")], context))["props"]["supportReverseSelect"])
        for value in ("false", 0, None, []):
            self.rejected(compile_changes([change("supportReverseSelect", value)], context))

    def test_default_values_activate_enable_and_preserve_identity_for_both_snapshots(self):
        for component in GROUPS:
            for array in (False, True):
                with self.subTest(component=component, array=array):
                    context = group_host(component, array=array)
                    node = context["currentSchema"]["fields"][0]
                    _, items = CHOICE.read_options(node)
                    items[0]["disabled"] = True
                    node["props"]["defaultValueConfig"] = "undefined"
                    original = deepcopy(context)
                    value = "red" if component == "Radio.Group" else ["red", "blue"]
                    result = compile_changes([change("默认值", value)], context)
                    action = self.ready(result)[0]
                    self.assertEqual(action["payload"]["value"], value)
                    self.assertNotIn("after", action)
                    candidate = self.apply(context, result)
                    self.assertEqual(candidate["props"]["defaultValue"], value)
                    self.assertEqual(candidate["props"]["defaultValueConfig"], "custom")
                    _, selected = CHOICE.read_options(candidate)
                    self.assertFalse(selected[0]["disabled"])
                    self.assertTrue(selected[0]["activeKey"])
                    self.assertEqual(selected[0]["primaryKey"], "pk-a")
                    self.assertEqual(selected[0]["value"], "red")
                    self.assertEqual(selected[0]["persistedExtra"], {"keep": True})
                    self.assertEqual(context, original)
                    for invalid in (["red"] if component == "Radio.Group" else "red", "红色", {"mode": "formula", "value": "x"}, ["red", "red"], [1]):
                        self.rejected(compile_changes([change("defaultValue", invalid)], context))

    def test_clear_reset_unset_and_stored_before(self):
        for component in GROUPS:
            context = group_host(component)
            value = "red" if component == "Radio.Group" else ["red"]
            node = context["currentSchema"]["fields"][0]
            node["props"].update(defaultValue=value, defaultValueConfig="custom")
            CHOICE.read_options(node)[1][0]["activeKey"] = True
            for op in ("clear", "reset"):
                result = compile_changes([change("默认值", operation=op)], context)
                action = self.ready(result)[0]
                self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": value})
                self.assertNotIn("value", action["payload"])
                candidate = self.apply(context, result)
                if component == "Radio.Group":
                    self.assertNotIn("defaultValue", candidate["props"])
                else:
                    self.assertEqual(candidate["props"]["defaultValue"], [])
                self.assertEqual(candidate["props"]["defaultValueConfig"], "undefined")
                self.assertFalse(any(item["activeKey"] for item in CHOICE.read_options(candidate)[1]))
            self.rejected(compile_changes([change("defaultValue", operation="unset")], context), "UNSET_UNSUPPORTED")
            rules = COMPONENTS.get_component_rules(component)
            del node["props"]["defaultValue"]
            self.assertEqual(rules.snapshot(node, "defaultValue"), {"exists": False})

    def test_option_patch_retains_container_relations_and_unknown_fields(self):
        for component in GROUPS:
            for array in (False, True):
                context = group_host(component, array=array)
                original = deepcopy(context)
                patch = [{"primaryKey": "pk-a", "label": "新的红色", "color": "#AA0000"}]
                result = compile_changes([change("自定义选项", patch)], context)
                candidate = self.apply(context, result)
                raw, items = CHOICE.read_options(candidate)
                self.assertEqual(items[0]["label"], "新的红色")
                self.assertEqual(items[0]["value"], "red")
                self.assertEqual(items[0]["persistedExtra"], {"keep": True})
                self.assertEqual(isinstance(raw, list), array)
                if not array:
                    self.assertEqual(raw["relatedParentField"], {"parentFieldName": "parent", "relations": []})
                    self.assertEqual(raw["nextValueSeed"], 3)
                    self.assertEqual(raw["persistedContainerExtra"], {"keep": True})
                self.assertEqual(context, original)
                self.assertEqual(compile_changes([change("options", [{"primaryKey": "pk-a", "label": "红色"}])], context)["status"], "no_change")
                unchanged = compile_changes([change("排列方向", "horizontal")], context)
                self.assertEqual(unchanged["status"], "no_change", unchanged)
                assert_non_executable(self, unchanged)
                for invalid in ([{"primaryKey": "invented", "label": "x"}], [{"primaryKey": "pk-a", "value": "new-value"}],
                                [{"primaryKey": "pk-a", "label": "  "}], [{"primaryKey": "pk-a"}],
                                [{"primaryKey": "pk-a", "label": "x"}, {"primaryKey": "pk-a", "disabled": True}],
                                [{"primaryKey": "pk-a", "associateDirectory": "invented"}]):
                    self.rejected(compile_changes([change("options", invalid)], context))

    def test_explicit_full_option_object_authorization_preserves_identity_and_relations(self):
        marker = {"type": "object", "properties": {"keep": {"type": "boolean"}}, "required": ["keep"], "additionalProperties": False}
        item_schema = {"type": "object", "properties": {
            "primaryKey": {"type": "string"}, "value": {"type": "string"}, "label": {"type": "string"},
            "disabled": {"type": "boolean"}, "activeKey": {"type": "boolean"},
            "color": {"type": ["string", "null"]}, "persistedExtra": marker,
        }, "required": ["primaryKey", "value", "label", "disabled", "activeKey"], "additionalProperties": False}
        full_schema = {"type": "object", "properties": {
            "dataSource": {"type": "array", "minItems": 1, "items": item_schema},
            "isColor": {"type": "boolean"}, "nextValueSeed": {"type": "number"},
            "relatedParentField": {"type": "object", "properties": {
                "parentFieldName": {"type": "string"}, "relations": {"type": "array", "items": {"type": "string"}},
            }, "required": ["parentFieldName", "relations"], "additionalProperties": False},
            "persistedContainerExtra": marker,
        }, "required": ["dataSource", "isColor"], "additionalProperties": False}
        for component in GROUPS:
            context = group_host(component)
            context["capabilities"]["components"][component]["properties"]["options"]["valueSchema"] = full_schema
            value = deepcopy(context["currentSchema"]["fields"][0]["props"]["options"])
            value["dataSource"][0].update(label="新红色", activeKey=True)
            if component == "CheckboxGroup":
                value["dataSource"][1]["activeKey"] = True
            candidate = self.apply(context, compile_changes([change("自定义选项", value)], context))
            self.assertEqual(candidate["props"]["defaultValue"], "red" if component == "Radio.Group" else ["red", "blue"])
            for mutation, code in (("business_value", "OPTION_IDENTITY_CHANGED"), ("relation", "OPTION_RELATION_CHANGED"),
                                   ("unknown_preserved", "OPTION_RELATION_CHANGED"), ("delete", "OPTION_REFERENCE_CHECK_REQUIRED")):
                invalid = deepcopy(value)
                if mutation == "business_value":
                    invalid["dataSource"][0]["value"] = "changed"
                elif mutation == "relation":
                    invalid["relatedParentField"]["parentFieldName"] = "changed"
                elif mutation == "unknown_preserved":
                    invalid["dataSource"][0]["persistedExtra"]["keep"] = False
                else:
                    invalid["dataSource"].pop()
                self.rejected(compile_changes([change("options", invalid)], context), code)
            if component == "Radio.Group":
                value["dataSource"][1]["activeKey"] = True
                self.rejected(compile_changes([change("options", value)], context), "INVALID_DEFAULT_OPTION")

    def test_options_editable_after_save_but_handler_and_final_candidate_checks_remain(self):
        for component in GROUPS:
            patch = [{"primaryKey": "pk-a", "label": "new"}]
            for state in ("persisted", "unbound", "invalid"):
                context = group_host(component)
                context["nodePolicies"]["a"].update(saved=state != "persisted", disabledName=state != "persisted")
                if state != "unbound":
                    context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-choice" if state == "persisted" else []
                self.ready(compile_changes([change("options", patch)], context))
            context = group_host(component)
            context["capabilities"]["components"][component]["properties"]["options"].pop("handlerId")
            self.rejected(compile_changes([change("options", patch)], context), "MISSING_COMPOUND_HANDLER")
            context = group_host(component)
            self.rejected(compile_changes([change("options", [{"primaryKey": "pk-a", "disabled": True}, {"primaryKey": "pk-b", "disabled": True}])], context), "INVALID_OPTIONS")
            node = context["currentSchema"]["fields"][0]
            node["props"]["defaultValue"] = "red" if component == "Radio.Group" else ["red"]
            CHOICE.read_options(node)[1][0]["activeKey"] = True
            self.rejected(compile_changes([change("options", [{"primaryKey": "pk-a", "disabled": True}])], context), "INVALID_DEFAULT_OPTION")
            # Enabling default runs on the final candidate; the patch cannot disable it later.
            result = compile_changes([change("options", [{"primaryKey": "pk-b", "label": "new"}]),
                                      change("defaultValue", "blue" if component == "Radio.Group" else ["blue"])], context)
            actions = self.ready(result)
            self.assertIn(actions[0]["actionId"], actions[1]["dependsOn"])
            self.rejected(compile_changes([change("options", patch, selected=False), change("defaultValue", "blue" if component == "Radio.Group" else ["blue"])], context), "SELECTION_DEPENDENCY")

    def test_static_parent_relation_group_facade_public_compile_clear_and_authority(self):
        for component in GROUPS:
            context = group_host(component)
            definition = context["capabilities"]["components"][component]["properties"]["relatedParentField"]
            relation_schema = {
                "type": "object", "properties": {
                    "parentComponentId": {"type": "string"}, "parentFieldName": {"type": "string"},
                    "parentFieldLabel": {"type": "string"},
                    "relations": {"type": "array", "items": {"type": "object", "properties": {
                        "parentOptionValue": {"type": "string"}, "parentOptionLabel": {"type": "string"},
                        "childOptionValues": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
                    }, "required": ["parentOptionValue", "parentOptionLabel", "childOptionValues"], "additionalProperties": False}},
                }, "required": ["parentComponentId", "parentFieldName", "parentFieldLabel", "relations"], "additionalProperties": False,
            }
            definition.update(handlerId="choice-parent-relation.v1", valueSchema={"oneOf": [relation_schema, {"type": "null"}]},
                              default=None, operations=["set", "clear", "reset", "query", "copy"])
            context["currentSchema"]["fields"][0]["props"]["options"].pop("relatedParentField")
            parent = deepcopy(context["currentSchema"]["fields"][0]); parent["id"] = "parent"
            parent["props"].update(name="parent_choice", label="父选择", identifiers={"name": "parent_choice"})
            context["currentSchema"]["fields"].append(parent)
            context["nodePolicies"]["parent"] = deepcopy(context["nodePolicies"]["a"])
            relation = {"parentComponentId": "parent", "parentFieldName": "parent_choice", "parentFieldLabel": "父选择",
                        "relations": [{"parentOptionValue": "red", "parentOptionLabel": "红色", "childOptionValues": ["red"]}]}
            original = deepcopy(context)
            result = compile_changes([change("关联父字段", relation)], context)
            actions = self.ready(result)
            self.assertEqual(actions[0]["payload"]["property"], "relatedParentField")
            self.assertEqual(actions[0]["preconditions"]["before"], {"exists": False})
            candidate = self.apply(context, result)
            self.assertEqual(candidate["props"]["options"]["relatedParentField"], relation)
            self.assertEqual(context, original)
            for invalid, code in (({**relation, "parentComponentId": "missing"}, "RELATION_PARENT_NOT_FOUND"),
                                  ({**relation, "parentFieldName": "wrong"}, "RELATION_PARENT_MISMATCH"),
                                  ({**relation, "parentComponentId": "a", "parentFieldName": "choice"}, "RELATION_SELF_REFERENCE")):
                self.rejected(compile_changes([change("relatedParentField", invalid)], context), code)
            context["currentSchema"]["fields"][0] = candidate
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "关联父字段"}}
            queried = compile_changes([query], context, "property_query")
            self.assertEqual(queried["status"], "ready", queried)
            self.assertEqual(queried["presentation"]["items"][0]["resolvedValue"], relation)
            for operation in ("clear", "reset"):
                cleared = self.apply(context, compile_changes([change("关联父字段", operation=operation)], context))
                self.assertNotIn("relatedParentField", cleared["props"]["options"])
            cleared = self.apply(context, compile_changes([change("关联父字段", None)], context))
            self.assertNotIn("relatedParentField", cleared["props"]["options"])
            source = deepcopy(candidate); source["id"] = "source"
            source["props"].update(name="source_choice", identifiers={"name": "source_choice"})
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["source"] = deepcopy(context["nodePolicies"]["a"])
            context["currentSchema"]["fields"][0]["props"]["options"].pop("relatedParentField")
            copied = compile_changes([change("关联父字段", operation="copy", source_node_id="source")], context)
            self.assertEqual(self.ready(copied)[0]["payload"]["value"], relation)
            mixed = [change("自定义选项", [{"primaryKey": "pk-a", "label": "新红色"}]), change("关联父字段", relation)]
            actions = self.ready(compile_changes(mixed, context))
            self.assertIn(actions[0]["actionId"], actions[1]["dependsOn"])
            mixed[0]["slots"]["selected"] = False
            self.rejected(compile_changes(mixed, context), "SELECTION_DEPENDENCY")
            context["nodePolicies"]["a"]["saved"] = True
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-choice"
            self.ready(compile_changes([change("关联父字段", relation)], context))
            context["nodePolicies"]["a"]["saved"] = False
            context["currentSchema"]["fields"][0]["props"].pop("sourceFieldId")
            definition.pop("handlerId")
            self.rejected(compile_changes([change("关联父字段", relation)], context), "MISSING_COMPOUND_HANDLER")

    def test_color_snapshot_uses_real_option_switch_and_preserves_storage_presence(self):
        for component in GROUPS:
            rules = COMPONENTS.get_component_rules(component)
            for props, expected in (({}, {"exists": False}),
                                    ({"enableColor": False}, {"exists": True, "value": False}),
                                    ({"enableColor": True, "options": {"isColor": False}}, {"exists": True, "value": False}),
                                    ({"options": {"isColor": True}}, {"exists": True, "value": True})):
                self.assertEqual(rules.snapshot({"props": props}, "enableColor"), expected)
            context = group_host(component)
            context["currentSchema"]["fields"][0]["props"]["options"]["isColor"] = True
            result = compile_changes([change("颜色", False)], context)
            self.assertEqual(self.ready(result)[0]["preconditions"]["before"], {"exists": True, "value": True})

    def test_copy_default_uses_source_value_and_target_real_option_identity(self):
        for component in GROUPS:
            context = group_host(component)
            source = deepcopy(context["currentSchema"]["fields"][0]); source["id"] = "b"
            source["props"]["defaultValue"] = "red" if component == "Radio.Group" else ["red"]
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            request = change("默认值", operation="copy", source_node_id="b", source_property="默认值")
            result = compile_changes([request], context)
            action = self.ready(result)[0]
            self.assertEqual(action["payload"]["sourceNodeId"], "b")
            self.assertEqual(action["payload"]["value"], source["props"]["defaultValue"])
            self.assertTrue(CHOICE.read_options(self.apply(context, result))[1][0]["activeKey"])
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(compile_changes([request], context))
            context["nodePolicies"]["b"]["canRead"] = True
            source["props"]["defaultValue"] = "missing" if component == "Radio.Group" else ["missing"]
            self.rejected(compile_changes([request], context), "INVALID_DEFAULT_OPTION")

    def test_color_atomic_operations_missing_colors_dependencies_and_saved_editability(self):
        for component in GROUPS:
            context = group_host(component)
            result = compile_changes([change("颜色", True)], context)
            candidate = self.apply(context, result)
            self.assertTrue(candidate["props"]["enableColor"])
            self.assertTrue(candidate["props"]["options"]["isColor"])
            self.assertEqual(candidate["props"]["options"]["dataSource"][0]["color"], "#FF0000")
            context["currentSchema"]["fields"][0] = candidate
            for operation in ("clear", "reset"):
                cleared = self.apply(context, compile_changes([change("颜色", operation=operation)], context))
                self.assertFalse(cleared["props"]["enableColor"])
                self.assertFalse(cleared["props"]["options"]["isColor"])
                self.assertTrue(all(item["color"] is None for item in CHOICE.read_options(cleared)[1]))
            context = group_host(component)
            CHOICE.read_options(context["currentSchema"]["fields"][0])[1][0]["color"] = None
            self.rejected(compile_changes([change("颜色", True)], context), "OPTION_COLORS_REQUIRED")
            items = [change("自定义选项", [{"primaryKey": "pk-a", "color": "#FF0000"}]), change("颜色", True)]
            actions = self.ready(compile_changes(items, context))
            self.assertIn(actions[0]["actionId"], actions[1]["dependsOn"])
            items[0]["slots"]["selected"] = False
            self.rejected(compile_changes(items, context), "SELECTION_DEPENDENCY")
            context = group_host(component, array=True)
            self.rejected(compile_changes([change("颜色", True)], context))
            for state in ("persisted", "unbound", "invalid"):
                context = group_host(component)
                context["nodePolicies"]["a"].update(saved=state != "persisted", disabledName=state != "persisted")
                if state != "unbound":
                    context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-choice" if state == "persisted" else []
                self.ready(compile_changes([change("颜色", True)], context))
            context = group_host(component)
            context["capabilities"]["components"][component]["properties"]["enableColor"].pop("handlerId")
            self.rejected(compile_changes([change("颜色", True)], context), "MISSING_COMPOUND_HANDLER")

    def test_four_mode_gates_real_catalog_identity_and_read_permissions(self):
        for component in GROUPS:
            self.rejected(compile_changes([change("direction", "vertical")], group_host(component, real_catalog=True)))
            for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context = group_host(component); context["canvas"].update(deviceMode=device, layoutMode=layout)
                result = compile_changes([change("排列方向", "vertical")], context)
                if (device, layout) == ("pc", "flow"):
                    self.ready(result)
                else:
                    self.rejected(result)
            for identity in ("name", "数据库字段名称", "id", "identifiers", "options.dataSource", "__proto__"):
                self.rejected(compile_changes([change(identity, "different")], group_host(component)))
            context = group_host(component)
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "排列方向"}}
            result = compile_changes([query], context, "property_query")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["presentation"]["items"][0]["resolvedValue"], "horizontal")
            context["nodePolicies"]["a"]["canRead"] = False
            self.rejected(compile_changes([query], context, "property_query"))
            context = group_host(component)
            context["capabilities"]["components"][component]["properties"]["direction"]["supported"] = False
            self.rejected(compile_changes([change("direction", "vertical")], context))

    def test_deferred_related_formula_monitor_and_unsupported_batch_are_not_partial(self):
        for component in GROUPS:
            context = group_host(component)
            context["capabilities"]["components"][component]["properties"]["relatedField"].update(
                handlerId="local-test-related.v1", remoteMetadataAvailable=True,
                valueSchema={"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"], "additionalProperties": False})
            definition = context["capabilities"]["components"][component]["properties"]["relatedField"]
            definition.update(default={"source": "existing"}, clearValue={"source": ""}, allowUnset=True)
            self.rejected(compile_changes([change("relatedField", {"source": "fake"})], context), "RELATED_FIELD_DEFERRED")
            for operation in ("clear", "reset", "unset"):
                self.rejected(compile_changes([change("relatedField", operation=operation)], context), "RELATED_FIELD_DEFERRED")
            source = deepcopy(context["currentSchema"]["fields"][0]); source["id"] = "b"
            source["props"]["relatedField"] = {"source": "existing"}
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            self.rejected(compile_changes([change("选择关联表单字段", operation="copy", source_node_id="b")], context), "RELATED_FIELD_DEFERRED")
            # Existing unbounded metadata cannot bypass the component's early set refusal.
            definition["valueSchema"] = {"type": "object"}
            self.rejected(compile_changes([change("relatedField", {"source": "fake"})], context), "RELATED_FIELD_DEFERRED")
            for prop in ("functionFormula", "monitoredFields", "monitoredType", "remoteSource", "associateDirectory"):
                result = compile_changes([change("direction", "vertical"), change(prop, {})], context)
                self.rejected(result)

    def test_generated_group_fields_preserve_seven_slot_boundary(self):
        for component in GROUPS:
            context = deepcopy(blank_context())
            # Explicit local authorization: actual designer creation whitelist omits both groups.
            context["capabilities"]["components"][component] = {
                "componentLabel": GROUPS[component], "create": {"writableProps": ["label", "name", "required", "options"]}}
            field = {"client_ref": "choice", "component_name": component, "label": GROUPS[component], "name": "choice", "required": False,
                     "options": [{"label": "红色", "value": "red"}, {"label": "蓝色", "value": "blue"}]}
            result = compile_fields([field], context)
            self.assertEqual(result["status"], "ready", result)
            assert_action_draft(self, result)
            payload = result["actions"][0]["payload"]
            self.assertEqual(payload["componentName"], component)
            self.assertEqual(payload["props"]["options"], [
                {"label": "红色", "value": "1"}, {"label": "蓝色", "value": "2"}])
            self.assertNotIn("placeholder", payload["props"])
            for unknown in ("direction", "enableColor", "supportReverseSelect", "cardStyle", "selectionLimit"):
                self.rejected(compile_fields([{**field, unknown: True}], context))
            del context["capabilities"]["components"][component]
            self.rejected(compile_fields([field], context))


if __name__ == "__main__":
    unittest.main()
