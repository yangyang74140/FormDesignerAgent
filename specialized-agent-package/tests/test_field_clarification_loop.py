"""Current field parsing and native sequential questions never invent missing values."""
from copy import deepcopy
import unittest

from compiler_package import load_compiler_module
from workflow_fixtures import WorkflowTestCase, creation, item, plan

metadata = load_compiler_module("field_clarification")


class FieldParsingTests(unittest.TestCase):
    def test_option_labels_get_numeric_strings_and_explicit_codes_are_preserved(self):
        self.assertEqual(metadata._parse("options", "在职、离职", []),
                         [{"label": "在职", "value": "1"}, {"label": "离职", "value": "2"}])
        self.assertEqual(metadata._parse("options", "男=01\n女=0", []),
                         [{"label": "男", "value": "01"}, {"label": "女", "value": "0"}])
        for value in ("不确定", "男、男", "男=1\n女=1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                metadata._parse("options", value, [])

    def test_ambiguous_or_unauthorized_component_does_not_fall_back_to_input(self):
        for value in ("单选", "多选", "普通的", "不支持的类型", "日期时间"):
            with self.subTest(value=value), self.assertRaises(Exception):
                metadata._parse("component_name", value, ["Input"])
        self.assertEqual(metadata._parse("component_name", "单行文本", ["Input"]), "Input")

    def test_partial_field_schema_rejects_unknown_or_invalid_values(self):
        for field in ({"disabled": True}, {"required": "是"}, {"options": [{"label": "甲", "value": 1}]}):
            with self.subTest(field=field), self.assertRaises(Exception):
                metadata.validate_fields([field])


class CurrentFieldLoopTests(WorkflowTestCase):
    async def test_only_missing_type_is_asked_without_optional_false_defaults(self):
        from unittest.mock import AsyncMock
        run = self.runner(plan(item(label="姓名", component=None)), [creation("姓名")])
        run.step.clarification.request_group = AsyncMock(return_value={"kind": "group", "answers": {
            "component_01:identity:control": {"kind": "selected", "selected_option_id": "component:Input"}}})
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        props = proposal["actions"][0]["payload"]["props"]
        self.assertNotIn("required", props)
        self.assertNotIn("placeholder", props)
        self.assertEqual(len(run.calls), 2)
        run.step.clarification.request_group.assert_awaited_once()
        run.step.clarification.request.assert_not_awaited()

    async def test_real_options_are_collected_only_for_current_component(self):
        result, run = await self.run_workflow(plan(item(label="姓名"), item(label="状态", component="SelectSingle")),
            [creation("姓名", required=True), creation("状态", "SelectSingle", required=False)],
            answers=[{"kind": "text", "text": "在职、离职"}])
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]], ["姓名", "状态"])
        self.assertTrue(proposal["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(proposal["actions"][1]["payload"]["props"]["options"],
                         [{"label": "在职", "value": "1"}, {"label": "离职", "value": "2"}])
        self.assertIn("状态", run.step.clarification.request.await_args.kwargs["question"])
        run.step.clarification.request.assert_awaited_once()

    async def test_cancel_or_exhaustion_never_publishes_partial_ready(self):
        for answer in ({"kind": "cancelled"}, {"kind": "exhausted"}):
            with self.subTest(answer=answer):
                result, _ = await self.run_workflow(plan(item(label="状态", component="SelectSingle")),
                    [creation("状态", "SelectSingle")], answers=[answer])
                proposal = result["output"]["form_proposal"]
                self.assertIn(proposal["status"], {"no_change", "needs_clarification"}, result)
                self.assertNotIn("actions", proposal)
