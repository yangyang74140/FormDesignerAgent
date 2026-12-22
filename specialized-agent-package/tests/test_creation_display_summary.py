"""新增字段的展示摘要只含表格以外的业务配置。"""

from copy import deepcopy
import unittest

from form_generation.drafts import component_action_display


class CreationDisplaySummaryTests(unittest.TestCase):
    def test_basic_creation_has_no_repeated_configuration_metadata(self):
        for component, label, name in (("Input", "姓名", "xm_fxan"), ("NumberPicker", "年龄", "nl_2uyg")):
            with self.subTest(component=component):
                payload = {"componentName": component, "props": {"label": label, "name": name},
                           "target": {"kind": "root", "index": 0}}
                original = deepcopy(payload)
                self.assertEqual(component_action_display("form.add_component", payload, {}),
                                 {"selectedByDefault": True})
                self.assertEqual(payload, original)

    def test_required_and_options_stay_in_the_field_table(self):
        payload = {"componentName": "SelectSingle", "props": {"label": "性别", "name": "xb_1234",
                   "required": True, "options": [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}]}}
        self.assertEqual(component_action_display("form.add_component", payload, {}),
                         {"selectedByDefault": True})

    def test_extra_creation_configuration_keeps_local_display_metadata(self):
        display = component_action_display("form.add_component", {"componentName": "Input", "props": {
            "label": "姓名", "name": "xm_1234", "required": True, "placeholder": "请输入姓名"}}, {})
        self.assertEqual(set(display["properties"]), {"placeholder"})
        self.assertEqual(display["properties"]["placeholder"]["label"], "占位符")

    def test_existing_field_changes_keep_basic_property_metadata(self):
        display = component_action_display("form.update_component", {"changes": {
            "label": "学生姓名", "required": True}}, {"componentName": "Input"})
        self.assertEqual(set(display["properties"]), {"label", "required"})


if __name__ == "__main__":
    unittest.main()
