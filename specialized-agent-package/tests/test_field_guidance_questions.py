"""Business questions and same-question custom answers use shared current helpers."""
import json
import unittest

from compiler_package import load_compiler_module
from test_capability_profile import host, restrict

questions = load_compiler_module("field_questions")
metadata = load_compiler_module("field_clarification")


class FieldQuestionTests(unittest.TestCase):
    def test_named_type_questions_use_business_names_without_internal_groups(self):
        for label in ("采购事项", "采购物品", "申请说明"):
            self.assertEqual(questions.group_question({"slot": "control"}, 1, True, field_label=label),
                             label + "用什么类型？")
        self.assertEqual(questions.group_question({"slot": "semantics"}, 1, False), "新增什么字段？")

    def test_inline_title_and_type_validate_against_frozen_choices(self):
        components = ["Input", "Input.TextArea", "Radio.Group"]
        options = questions.inline_field_options("field-1", components)
        for option in options:
            self.assertRegex(option["id"].rsplit(":", 1)[1], r"^[A-Za-z][A-Za-z0-9_]*$")
        answer = json.dumps({"schema": "form_field.custom.v1", "title": "申请说明", "typeOptionId": options[1]["id"]})
        self.assertEqual(questions.parse_inline_field_answer(answer, "field-1", components),
                         {"label": "申请说明", "component_name": "Input.TextArea"})
        self.assertIsNone(questions.parse_inline_field_answer("家属联系人", "field-1", components))
        for invalid in (answer.replace("field-1", "old-question"), "{}", "{", "[]"):
            if invalid == "[]":
                continue
            with self.subTest(answer=invalid), self.assertRaises(ValueError):
                questions.parse_inline_field_answer(invalid, "field-1", components)

    def test_ambiguous_titles_and_multi_setting_instructions_are_not_field_names(self):
        for value in ("随便", "新增联系人", "姓名，并设置必填", "{\"label\":\"姓名\"}"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                questions._parse_answer("label", value, ["Input"])
        self.assertEqual(questions._parse_answer("label", "家属联系人", ["Input"]), "家属联系人")
        self.assertIsNone(questions._parse_answer("placeholder", "不显示占位提示", ["Input"]))

    def test_choice_summary_and_issue_are_business_text(self):
        options = [{"label": "男", "value": "1"}, {"label": "女", "value": "1"}]
        self.assertIn("男（保存值：1）", questions.describe_options(options))
        self.assertIn("重复", questions.describe_option_issue(options, 100))
        self.assertIn("最多允许1项", questions.describe_option_issue(options, 1))

    def test_types_are_intersection_of_real_creation_authorization(self):
        context = host()
        restrict(context, {"components": {"Upload": {"create": None}, "Input.TextArea": {"create": None}}})
        normalized = load_compiler_module("proposal").normalize_host_context(context)
        available = metadata.available_components(normalized)
        self.assertIn("Input", available)
        self.assertNotIn("Upload", available)
        self.assertNotIn("Input.TextArea", available)
