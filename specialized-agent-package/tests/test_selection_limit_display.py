"""Selection-limit presentation is separate from its single executable action."""
from copy import deepcopy
import unittest

from compiler_package import load_compiler_module
from test_capability_profile import change, compile_proposal, property_ir, restrict, saved_dropdown_context

COMPONENTS = load_compiler_module("components")
DESCRIPTOR = {
    "kind": "selection-limit",
    "labels": {
        "enabledField": "是否开启", "count": "最多选择数量", "message": "提示内容",
        "enabled": "开启", "disabled": "关闭",
    },
}


class SelectionLimitDisplayTests(unittest.TestCase):
    def test_rule_owns_three_row_labels_without_executable_values(self):
        rules = COMPONENTS.get_component_rules("SelectMulti")
        expected = {"version": "1.0", "label": "最多选择数", "valueFormat": DESCRIPTOR}
        self.assertEqual(rules.display_metadata("selectionLimit"), expected)
        metadata = rules.display_metadata("selectionLimit")
        metadata["valueFormat"]["labels"]["count"] = "mutated"
        self.assertEqual(rules.display_metadata("selectionLimit"), expected)
        self.assertEqual(rules.canonical_property("最多选择数"), "selectionLimit")

    def test_production_profile_emits_one_action_and_preserves_default_dependency(self):
        context = saved_dropdown_context("SelectMulti")
        node = context["currentSchema"]["fields"][0]
        node["props"].update(maxCountEnable=True, maxTagCount=1, maxCountMessage="最多一项")
        original = deepcopy(context)
        value = {"count": 2, "message": "最多只能选择2项采购物品类别"}
        proposal = compile_proposal(context, property_ir(
            change("defaultValue", ["a", "b"]), change("selectionLimit", value)))
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 2)
        default, action = proposal["actions"]
        self.assertEqual(action["payload"], {
            "nodeId": "existing", "componentName": "SelectMulti",
            "property": "selectionLimit", "operation": "set", "value": value,
        })
        self.assertEqual(action["display"]["property"]["valueFormat"], DESCRIPTOR)
        self.assertEqual(action["preconditions"]["before"], {
            "exists": True, "value": {"count": 1, "message": "最多一项"},
        })
        self.assertIn(action["actionId"], default["dependsOn"])
        self.assertEqual(action["dependsOn"], [])
        self.assertEqual(context, original)

    def test_clear_reset_keep_one_valueless_action_with_three_row_description(self):
        for operation in ("clear", "reset"):
            with self.subTest(operation=operation):
                context = saved_dropdown_context("SelectMulti")
                context["currentSchema"]["fields"][0]["props"].update(
                    maxCountEnable=True, maxTagCount=2, maxCountMessage="最多两项")
                original = deepcopy(context)
                proposal = compile_proposal(context, property_ir(change("selectionLimit", operation=operation)))
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(proposal["actions"]), 1)
                action = proposal["actions"][0]
                self.assertNotIn("value", action["payload"])
                self.assertEqual(action["display"]["property"]["valueFormat"], DESCRIPTOR)
                self.assertEqual(context, original)

    def test_missing_null_and_invalid_values_do_not_gain_authorization(self):
        rules = COMPONENTS.get_component_rules("SelectMulti")
        context = saved_dropdown_context("SelectMulti")
        node = context["currentSchema"]["fields"][0]
        self.assertEqual(rules.snapshot(node, "selectionLimit"), {"exists": False})
        node["props"]["maxCountEnable"] = False
        self.assertEqual(rules.snapshot(node, "selectionLimit"), {"exists": True, "value": None})
        for value in ({}, {"count": 0}, {"count": 1.5}, {"count": 1001},
                      {"count": True}, {"count": 2, "message": 1},
                      {"count": 2, "message": "x" * 201}, {"count": 2, "unknown": 1}):
            with self.subTest(value=value):
                proposal = compile_proposal(context, property_ir(change("selectionLimit", value)))
                self.assertNotEqual(proposal["status"], "ready", proposal)
                self.assertNotIn("actions", proposal)
        restrict(context, {"components": {"SelectMulti": {"properties": {"selectionLimit": None}}}})
        proposal = compile_proposal(context, property_ir(change("selectionLimit", {"count": 2})))
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)


if __name__ == "__main__":
    unittest.main()
