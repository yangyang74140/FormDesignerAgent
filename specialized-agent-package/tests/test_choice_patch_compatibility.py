"""Existing option identity and patch behavior from the designer property engine.

The explicit catalog below mirrors option-patches.v1/select-default.v1 value
shapes, not the local registry. Test-only query/copy authorization is deliberate;
the current real host exposes set/reset for defaults and set for option patches.
"""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_properties import change, run, host

CHOICE = load_compiler_module("components.definitions._shared.choice")
COMPONENTS = load_compiler_module("components")


def option_context(component="SelectSingle", array=False):
    context = host(component)
    props = context["currentSchema"]["fields"][0]["props"]
    items = [
        {"primaryKey": "pk-a", "value": "a", "label": "甲", "activeKey": False,
         "disabled": False, "associateDirectory": "directory", "extra": {"keep": True}},
        {"primaryKey": "pk-b", "value": "b", "label": "乙", "activeKey": False, "disabled": True},
    ]
    props["options"] = items if array else {"dataSource": items, "isColor": True,
        "relatedParentField": {"parentFieldName": "parent"}, "nextValueSeed": 8, "unknown": {"keep": True}}
    context["capabilities"]["components"][component]["properties"] = {
        "options": {"operations": ["set"], "handlerId": "option-patches.v1",
                    "valueSchema": deepcopy(CHOICE.PATCH_SCHEMA)},
        "defaultValue": {"operations": ["set", "clear", "reset", "copy", "query"],
                         "handlerId": "select-default.v1", "valueSchema": {"type": "string"} if component == "SelectSingle" else {"type": "array", "items": {"type": "string"}, "uniqueItems": True}},
    }
    return context


class ChoicePatchCompatibilityTests(unittest.TestCase):
    def test_numeric_patches_migrate_whole_field_and_defaults_without_mutating_input(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            with self.subTest(component=component):
                context = option_context("SelectSingle")
                node = context["currentSchema"]["fields"][0]
                node["componentName"] = component
                options = node["props"]["options"]
                options.pop("relatedParentField")
                options["dataSource"][0].update(value="唱歌", activeKey=True)
                options["dataSource"][1].update(value="2", disabled=False)
                node["props"]["defaultValue"] = ["唱歌"] if component in ("SelectMulti", "CheckboxGroup") else "唱歌"
                definition = context["capabilities"]["components"].pop("SelectSingle")
                definition["properties"]["options"].update(
                    handlerId="option-patches.v2", valueSchema=deepcopy(CHOICE.NUMERIC_PATCH_SCHEMA))
                context["capabilities"]["components"][component] = definition
                before = deepcopy(context)
                result = run([change("options", [{"primaryKey": "pk-a", "label": "歌唱"}])], context)
                self.assertEqual(result["status"], "ready", result)
                patches = result["actions"][0]["payload"]["value"]
                self.assertEqual(patches, [{"primaryKey": "pk-a", "label": "歌唱", "value": "8"}])
                updated = self.apply(context, result)
                self.assertEqual(updated["props"]["defaultValue"],
                                 ["8"] if component in ("SelectMulti", "CheckboxGroup") else "8")
                self.assertEqual(updated["props"]["options"]["nextValueSeed"], 9)
                self.assertEqual([item["value"] for item in updated["props"]["options"]["dataSource"]], ["8", "2"])
                self.assertEqual(context, before)

    def test_numeric_allocator_preserves_digit_codes_and_rejects_ambiguous_or_unsafe_values(self):
        items = [{"value": value, "label": value} for value in ("中文", "0", "02", "其它")]
        result, mapping, seed = CHOICE.numeric_option_values(items, 8)
        self.assertEqual([item["value"] for item in result], ["8", "0", "02", "9"])
        self.assertEqual(mapping, {"中文": "8", "其它": "9"})
        self.assertEqual(seed, 10)
        for values in (["重复", "重复"], ["9007199254740991"]):
            with self.assertRaises(Exception) as raised:
                CHOICE.numeric_option_values([{"value": value} for value in values])
            self.assertEqual(raised.exception.code, "INVALID_OPTIONS")

    def test_numeric_migration_rejects_persisted_formula_and_arbitrary_recode(self):
        for case in ("persisted", "formula", "wrong-code", "partial"):
            with self.subTest(case=case):
                context = option_context(array=True)
                definition = context["capabilities"]["components"]["SelectSingle"]["properties"]["options"]
                definition.update(handlerId="option-patches.v2", valueSchema=deepcopy(CHOICE.NUMERIC_PATCH_SCHEMA))
                node = context["currentSchema"]["fields"][0]
                patch = [{"primaryKey": "pk-a", "label": "新甲"}]
                if case == "persisted":
                    node["props"]["sourceFieldId"] = "stored-choice"
                elif case == "formula":
                    node["props"]["defaultValueConfig"] = "formula"
                elif case == "wrong-code":
                    patch[0]["value"] = "99"
                else:
                    node["props"]["options"][1]["value"] = "a"
                result = run([change("options", patch)], context)
                self.assertEqual(result["status"], "unsupported", result)
                self.assertNotIn("actions", result)

    def apply(self, context, result):
        self.assertEqual(result["status"], "ready", result)
        node = deepcopy(context["currentSchema"]["fields"][0])
        rules = COMPONENTS.get_component_rules(node["componentName"])
        for action in result["actions"]:
            payload = action["payload"]
            prop = payload["property"]
            definition = context["capabilities"]["components"][node["componentName"]]["properties"][prop]
            after = {"exists": True, "value": payload["value"]} if payload["operation"] in {"set", "copy"} else rules.after(node, prop, payload["operation"], {}, definition)
            rules.simulate(node, prop, after)
        return node

    def test_patches_preserve_snapshot_shape_unknown_metadata_and_identity(self):
        for array in (False, True):
            context = option_context(array=array)
            before = deepcopy(context)
            patch = [{"primaryKey": "pk-a", "label": "新甲", "color": "#123456"}]
            result = run([change("options", patch)], context)
            node = self.apply(context, result)
            expected = deepcopy(before["currentSchema"]["fields"][0]["props"]["options"])
            (expected if array else expected["dataSource"])[0].update(label="新甲", color="#123456")
            self.assertEqual(node["props"]["options"], expected)
            self.assertEqual(result["actions"][0]["preconditions"]["before"]["value"], before["currentSchema"]["fields"][0]["props"]["options"])
            self.assertEqual(result["actions"][0]["payload"]["value"], patch)
            self.assertEqual(context, before)

    def test_component_clarification_requires_specific_single_or_multi_type(self):
        clarification = load_compiler_module("field_clarification")
        components = ["Radio.Group", "CheckboxGroup", "SelectSingle", "SelectMulti"]
        for ambiguous in ("单选", "多选"):
            with self.assertRaises(ValueError):
                clarification._parse("component_name", ambiguous, components)
        for label, component in (("单选框", "Radio.Group"), ("复选框", "CheckboxGroup"),
                                 ("下拉单选", "SelectSingle"), ("下拉复选", "SelectMulti"),
                                 ("下拉多选", "SelectMulti"), ("复选框组", "CheckboxGroup")):
            self.assertEqual(clarification._parse("component_name", label, components), component)

    def test_patch_matching_stored_label_is_no_change_without_action(self):
        result = run([change("options", [{"primaryKey": "pk-a", "label": "甲"}])], option_context())
        self.assertEqual(result["status"], "no_change", result)
        self.assertNotIn("actions", result)

    def test_patch_rejects_invalid_identity_duplicate_empty_and_forbidden_keys(self):
        for patches in ([], [{"primaryKey": "missing", "label": "甲"}],
                        [{"primaryKey": "pk-a"}], [{"primaryKey": "pk-a", "label": " "}],
                        [{"primaryKey": "pk-a", "value": "changed"}],
                        [{"primaryKey": "pk-a", "associateDirectory": "changed"}],
                        [{"primaryKey": "pk-a", "activeKey": True}],
                        [{"primaryKey": "pk-a", "disabled": False}] * 2):
            with self.subTest(patches=patches):
                result = run([change("options", patches)], option_context())
                self.assertEqual(result["status"], "unsupported", result)
                self.assertNotIn("actions", result)

    def test_patch_handler_and_schema_are_not_implied_by_catalog_key(self):
        for broken in ("handler", "schema", "missing"):
            context = option_context()
            definition = context["capabilities"]["components"]["SelectSingle"]["properties"]["options"]
            if broken == "missing":
                context["capabilities"]["components"]["SelectSingle"]["properties"].pop("options")
            else:
                definition.pop("handlerId" if broken == "handler" else "valueSchema")
            self.assertEqual(run([change("options", [{"primaryKey": "pk-a", "label": "新"}])], context)["status"], "unsupported")

    def test_defaults_enable_selected_and_sync_mode_without_losing_metadata(self):
        for component, value in (("SelectSingle", "b"), ("SelectMulti", ["a", "b"])):
            for array in (False, True):
                context = option_context(component, array)
                result = run([change("defaultValue", value)], context)
                node = self.apply(context, result)
                self.assertEqual(node["props"]["defaultValue"], value)
                self.assertEqual(node["props"]["defaultValueConfig"], "custom")
                _, items = CHOICE.read_options(node)
                self.assertFalse(items[1]["disabled"])
                self.assertTrue(items[1]["activeKey"])
                self.assertEqual(items[0]["extra"], {"keep": True})

    def test_empty_single_default_is_valid_and_clears_active_flags(self):
        context = option_context()
        context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"][0]["activeKey"] = True
        node = self.apply(context, run([change("defaultValue", "")], context))
        self.assertEqual(node["props"]["defaultValue"], "")
        self.assertEqual(node["props"]["defaultValueConfig"], "undefined")
        self.assertFalse(any(item["activeKey"] for item in node["props"]["options"]["dataSource"]))

    def test_patch_cannot_disable_default_or_last_available_option(self):
        for default in (None, "a"):
            context = option_context()
            if default:
                context["currentSchema"]["fields"][0]["props"]["defaultValue"] = default
            result = run([change("options", [{"primaryKey": "pk-a", "disabled": True}])], context)
            self.assertEqual(result["status"], "unsupported", result)

    def test_explicit_disable_conflicts_with_auto_enabled_default_in_both_orders(self):
        for reverse in (False, True):
            items = [change("options", [{"primaryKey": "pk-b", "disabled": True}]), change("defaultValue", "b")]
            result = run(list(reversed(items)) if reverse else items, option_context())
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)

    def test_defaults_depend_on_option_patches_and_selection_is_not_auto_repaired(self):
        context = option_context()
        items = [change("options", [{"primaryKey": "pk-a", "label": "新甲"}]), change("defaultValue", "a")]
        result = run(items, context)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][1]["dependsOn"], [result["actions"][0]["actionId"]])
        items[0]["slots"]["selected"] = False
        result = run(items, context)
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertNotIn("actions", result)

    def test_ambiguous_stored_identity_is_not_repaired(self):
        for key in ("primaryKey", "value"):
            context = option_context()
            items = context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"]
            items[1][key] = items[0][key]
            self.assertEqual(run([change("defaultValue", "a")], context)["status"], "unsupported")

    def test_color_toggle_is_atomic_and_does_not_invent_missing_colors(self):
        context = option_context()
        definitions = context["capabilities"]["components"]["SelectSingle"]["properties"]
        definitions["enableColor"] = {"operations": ["set", "reset"], "handlerId": "test.choice-colors.v1", "valueSchema": {"type": "boolean"}}
        props = context["currentSchema"]["fields"][0]["props"]
        props["enableColor"] = True
        for item in props["options"]["dataSource"]:
            item["color"] = "#123456"
        props["options"]["dataSource"][0]["activeKey"] = True
        result = run([change("enableColor", False)], context)
        node = self.apply(context, result)
        self.assertFalse(node["props"]["options"]["isColor"])
        self.assertFalse(node["props"]["enableColor"])
        self.assertEqual(node["props"]["defaultValue"], "a")
        self.assertEqual(node["props"]["defaultValueConfig"], "custom")
        self.assertTrue(all(item["color"] is None for item in node["props"]["options"]["dataSource"]))
        props["options"]["dataSource"][1]["color"] = None
        result = run([change("enableColor", True)], context)
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertEqual(result["diagnostics"][0]["code"], "OPTION_COLORS_REQUIRED")
        patches = [{"primaryKey": "pk-b", "color": "#abcdef"}]
        result = run([change("options", patches), change("enableColor", True)], context)
        node = self.apply(context, result)
        self.assertTrue(node["props"]["options"]["isColor"])
        self.assertEqual(result["actions"][1]["dependsOn"], [result["actions"][0]["actionId"]])

    def test_query_and_copy_use_explicit_read_authority(self):
        context = option_context()
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = "a"
        source = deepcopy(context["currentSchema"]["fields"][0])
        source["id"] = "b"
        source["props"]["defaultValue"] = "b"
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认值"}}
        result = run([query], context, "property_query")
        self.assertEqual(result["presentation"]["items"][0]["resolvedValue"], "a")
        self.assertNotIn("actions", result)
        result = run([change("defaultValue", operation="copy", source_node_id="b")], context)
        self.assertEqual(self.apply(context, result)["props"]["defaultValue"], "b")
        context["nodePolicies"]["b"]["canRead"] = False
        self.assertEqual(run([change("defaultValue", operation="copy", source_node_id="b")], context)["status"], "unsupported")


if __name__ == "__main__":
    unittest.main()
