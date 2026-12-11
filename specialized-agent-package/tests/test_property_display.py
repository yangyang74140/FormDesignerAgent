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

    def test_date_compound_metadata_preserves_executable_values_and_dependencies(self):
        from test_date_conversion import compile_changes
        values = {
            "format": "YYYY-MM-DD HH:mm",
            "defaultValue": {"mode": "custom", "value": "2026-12-09 09:30"},
            "disabledDays": {"enabled": True, "days": ["1", "2", "3", "4", "5"]},
            "minTimeCondition": {"enabled": True, "source": "fixed", "fixedValue": "2026-12-01 00:00"},
            "maxTimeCondition": {"enabled": True, "source": "fixed", "fixedValue": "2026-12-31 23:59"},
        }
        result = compile_changes([change(prop, value) for prop, value in values.items()])
        self.assertEqual(result["status"], "ready", result)
        actions = {action["payload"]["property"]: action for action in result["actions"]}
        for prop, kind in (("defaultValue", "modeled-default"), ("disabledDays", "weekdays"),
                           ("minTimeCondition", "temporal-bound"), ("maxTimeCondition", "temporal-bound")):
            action = actions[prop]
            descriptor = action["display"]["property"]["valueFormat"]
            self.assertEqual(descriptor["kind"], kind)
            self.assertEqual(action["payload"]["value"], values[prop])
            self.assertIn(actions["format"]["actionId"], action["dependsOn"])
            self.assertNotIn("after", action["display"]["property"])
        default = actions["defaultValue"]["display"]["property"]["valueFormat"]
        self.assertEqual(default["valueType"], "date")
        self.assertIn({"value": "systemDate", "label": "系统日期"}, default["modes"])
        bound = actions["minTimeCondition"]["display"]["property"]["valueFormat"]
        self.assertEqual(bound["valueType"], "date")
        self.assertEqual(len(bound["anchors"]), 6)
        self.assertEqual(len(bound["units"]), 5)
        weekdays = actions["disabledDays"]["display"]["property"]["valueFormat"]
        self.assertEqual(weekdays["options"][0], {"value": "1", "label": "周一"})
        self.assertEqual(weekdays["options"][-1], {"value": "0", "label": "周日"})
        self.assertNotIn("valueFormat", COMPONENTS.get_component_rules("TimePicker").display_metadata("format"))

    def test_cascader_display_uses_chinese_labels_without_copying_execution_values(self):
        from test_capability_profile import host as profile_host, policy, property_ir, change as property_change, compile_proposal

        context = profile_host()
        tree = [{"label": "浙江", "value": "zhejiang", "children": [
            {"label": "杭州", "value": "hangzhou", "children": [{"label": "西湖", "value": 10, "code": 752100}]},
        ]}]
        context["currentSchema"]["fields"][0].update(componentName="CascaderSelect", props={
            "label": "测试级联选择", "name": "cascade_test", "options": {"dataSource": tree},
            "multiple": False, "defaultValue": [], "changeOnSelect": False,
        })
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        wanted = deepcopy(tree)
        wanted[0]["children"][0]["children"][0]["label"] = "西湖区"
        result = compile_proposal(context, property_ir(
            property_change("changeOnSelect", True), property_change("options", {"dataSource": wanted}),
            property_change("defaultValue", ["zhejiang", "hangzhou", 10]),
        ))
        self.assertEqual(result["status"], "ready", result)
        actions = {action["payload"]["property"]: action for action in result["actions"]}
        self.assertEqual(actions["changeOnSelect"]["display"]["property"]["label"], "允许选择中间节点")
        for prop, kind in (("options", "tree-options"), ("defaultValue", "tree-default")):
            self.assertEqual(actions[prop]["display"]["property"]["valueFormat"]["kind"], kind)
            self.assertNotIn("dataSource", json.dumps(actions[prop]["display"]["property"], ensure_ascii=False))
        self.assertEqual(actions["defaultValue"]["payload"]["value"], ["zhejiang", "hangzhou", 10])
        self.assertIn(actions["options"]["actionId"], actions["defaultValue"]["dependsOn"])
        self.assertEqual(actions["options"]["preconditions"]["before"]["value"]["dataSource"], tree)

    def test_paragraph_themes_use_chinese_display_labels_with_original_enum_values(self):
        from test_capability_profile import host as profile_host, policy, property_ir, change as property_change, compile_proposal

        labels = {"blue": "蓝色", "green": "绿色", "red": "红色", "orange": "橙色", "darkBlue": "深蓝色", "grey": "灰色"}
        rules = COMPONENTS.get_component_rules("CustomParagraph")
        self.assertEqual(rules.property_metadata("paragraphType")["options"],
                         [{"value": value, "label": value} for value in labels])
        for value in labels:
            with self.subTest(value=value):
                context = profile_host()
                previous = "green" if value == "blue" else "blue"
                context["currentSchema"]["fields"][0].update(componentName="CustomParagraph", componentCategory="helper", props={
                    "label": "测试描述文字", "paragraphType": previous,
                    "backgroundColor": "#111111", "fontColor": "#222222", "borderColor": "#333333",
                })
                context["nodePolicies"]["existing"] = policy("CustomParagraph")
                original = deepcopy(context)
                result = compile_proposal(context, property_ir(
                    property_change("paragraphType", value), property_change("fontColor", "#166534")))
                self.assertEqual(result["status"], "ready", result)
                theme, color = result["actions"]
                self.assertEqual(theme["display"]["property"], {
                    "version": "1.0", "label": "段落样式",
                    "options": [{"value": key, "label": label} for key, label in labels.items()],
                })
                self.assertEqual(theme["payload"]["value"], value)
                self.assertEqual(theme["preconditions"]["before"], {"exists": True, "value": previous})
                self.assertEqual(color["dependsOn"], [theme["actionId"]])
                self.assertEqual(context, original)

    def test_creation_emits_the_same_rule_metadata_for_flat_semantic_props(self):
        from test_field_creation_properties import context, field, items
        from test_form_proposal import compile_items
        from test_change_contract import compile_work

        host_context = context()
        value = field("DatePicker", format="YYYY")
        result = compile_items(items(value), host_context)
        self.assertEqual(result["status"], "ready", result)
        action = result["actions"][0]
        self.assertEqual(action["display"]["properties"]["format"],
                         COMPONENTS.get_component_rules("DatePicker").display_metadata("format"))
        raw = compile_work([{"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "raw_date", "componentName": "DatePicker", "target": {"kind": "root"},
            "props": {"label": "日期", "name": "raw_date", "format": "YYYY"},
        }}}], host_context.context)
        self.assertEqual(raw["status"], "ready", raw)
        self.assertEqual(raw["actions"][0]["display"]["properties"]["format"],
                         action["display"]["properties"]["format"])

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
