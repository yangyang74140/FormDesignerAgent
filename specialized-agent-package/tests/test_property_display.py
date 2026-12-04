"""Agent-owned presentation metadata never changes executable property values."""
from copy import deepcopy
import json
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_properties import change, host, run

COMPONENTS = load_compiler_module("components")


class PropertyDisplayTests(unittest.TestCase):
    def test_all_applicable_common_properties_emit_one_rule_owned_description(self):
        values = {
            "descriptionDisplay": "text", "readOnlyDisplay": True,
            "titleAlign": "right", "titlePosition": "left", "size": "large",
        }
        checked = 0
        for component in sorted(COMPONENTS.PROPERTY_COMPONENTS):
            rules = COMPONENTS.get_component_rules(component)
            for prop, value in values.items():
                if prop not in rules.properties:
                    continue
                with self.subTest(component=component, prop=prop):
                    context = host(component)
                    original = deepcopy(context)
                    result = run([change(prop, value)], context)
                    self.assertEqual(result["status"], "ready", result)
                    action = result["actions"][0]
                    metadata = action["display"]["property"]
                    self.assertEqual(metadata, rules.display_metadata(prop))
                    self.assertEqual(metadata["version"], "1.0")
                    self.assertEqual(metadata["label"], rules.properties[prop].label)
                    self.assertEqual(action["payload"]["property"], prop)
                    self.assertEqual(action["payload"]["value"], value)
                    self.assertIs(type(action["payload"]["value"]), type(value))
                    self.assertNotIn("before", metadata)
                    self.assertNotIn("after", metadata)
                    self.assertNotIn("aliases", metadata)
                    self.assertEqual(context, original)
                    checked += 1
        self.assertGreater(checked, 100)

    def test_metadata_is_detached_complete_and_not_model_supplied(self):
        for component in sorted(COMPONENTS.PROPERTY_COMPONENTS):
            rules = COMPONENTS.get_component_rules(component)
            for prop, rule in rules.properties.items():
                metadata = rules.display_metadata(prop)
                self.assertEqual(metadata["label"], rule.label, (component, prop))
                json.dumps(metadata, allow_nan=False)
                for option in metadata.get("options", []):
                    self.assertTrue(option["label"].strip())
                metadata["label"] = "mutated"
                self.assertEqual(rules.display_metadata(prop)["label"], rule.label)
        self.assertEqual(COMPONENTS.get_component_rules("Input").display_metadata("invented"), {})

    def test_complex_format_descriptors_follow_component_and_family_rules(self):
        for component, prop, kind in (
            ("Input", "defaultValue", "modeled-default"),
            ("Input.TextArea", "textLengthLimit", "text-length"),
            ("Input", "formatValidation", "format-validation"),
            ("NumberPicker", "numericRange", "numeric-range"),
            ("TimePicker", "minTimeCondition", "temporal-bound"),
            ("Radio.Group", "options", "choice-options"),
            ("CheckboxGroup", "defaultValue", "choice-default"),
        ):
            with self.subTest(component=component, prop=prop):
                descriptor = COMPONENTS.get_component_rules(component).display_metadata(prop)["valueFormat"]
                self.assertEqual(descriptor["kind"], kind)
        for component in ("Radio.Group", "SelectSingle", "CheckboxGroup", "SelectMulti"):
            descriptor = COMPONENTS.get_component_rules(component).display_metadata("defaultValue")["valueFormat"]
            self.assertIs(descriptor["multiple"], component in {"CheckboxGroup", "SelectMulti"})

    def test_existing_field_actions_reuse_the_same_metadata_without_expanding_writes(self):
        from test_change_contract import compile_work, context

        ctx = context()
        original = deepcopy(ctx)
        payload = {"useSelection": True, "changes": {"label": "新标题", "placeholder": "新提示", "required": True}}
        item = {"capability": "form.update_component", "slots": {"payload": payload}}
        for kind in ("form_actions", "form_changes"):
            result = compile_work([item], ctx, kind=kind)
            self.assertEqual(result["status"], "ready", result)
            action = result["actions"][0]
            self.assertEqual(action["payload"], {"nodeId": "a", "changes": payload["changes"]})
            self.assertEqual(action["display"]["properties"], {
                key: COMPONENTS.get_component_rules("Input").display_metadata(key) for key in payload["changes"]
            })
            self.assertNotIn("property", action["display"])
        self.assertEqual(ctx, original)
        item["slots"]["payload"]["changes"] = {"name": "forbidden"}
        with self.assertRaisesRegex(ValueError, "现有字段 props.name 不可修改"):
            compile_work([item], ctx)
        self.assertEqual(COMPONENTS.get_component_rules("Input").display_metadata("textAlign"),
                         COMPONENTS.get_component_rules("Input").display_metadata("titleAlign"))

    def test_metadata_survives_mixed_compilation_without_extra_execution_values(self):
        compiler = load_compiler_module("proposal")
        context = host("CheckboxGroup")
        result = compiler.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": "form_changes"}},
            change("readOnlyDisplay", True), change("size", "large"),
        ]}, context)["output"]["form_proposal"]
        self.assertEqual(result["status"], "ready", result)
        for action in result["actions"]:
            self.assertIn("property", action["display"])
            self.assertEqual(set(action["preconditions"]), {"before"})
            self.assertNotIn("after", action)
        self.assertEqual(set(result["presentation"]), {"kind", "title"})


if __name__ == "__main__":
    unittest.main()
