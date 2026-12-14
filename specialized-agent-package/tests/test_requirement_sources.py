"""Keep natural-language requirements separate from optional XLSX materials."""

from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_compact_context as compact


class RequirementSourceTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        compact.RealDemandPipelineTests.setUpClass.__func__(cls)

    async def test_plain_examples_do_not_create_excel_requirements(self):
        host = compact.compact_host()
        seen = []

        async def generate(**kwargs):
            self.assertTrue(kwargs["include_conversation_context"])
            self.assertIn("普通自然语言需求无需文件", kwargs["task"])
            source_schema = kwargs["allowed_capabilities"][0]["slots_schema"]["properties"]["excel_source"]
            self.assertIn("没有附件不等于附件不可读", source_schema["description"])
            for example in kwargs["examples"]:
                if example["input"] not in (
                    "生成一个审批表", "新增上传附件字段，使用附件组件",
                ) and not (isinstance(example["input"], dict) and "clarification_answer" in example["input"]):
                    continue
                seen.append(example["input"])
                result = kwargs["compiler"](deepcopy(example["output"]), None)
                self.assertEqual(result["status"], "completed", result)
                self.assertNotIn("excel_requirements", result["output"])
                self.assertFalse(result["output"]["requirement_scope"]["knowledge_only"])
            return {"status": "completed", "output": {"requirement_scope": {
                "components": [], "properties": [], "node_ids": [],
            }}}

        context = SimpleNamespace(native_capability=SimpleNamespace(generate=generate))
        await self.agent.analyze_requirements(context, host, "生成一个审批表")
        self.assertEqual(len(seen), 3)

    async def test_plain_approval_request_reaches_business_scenarios(self):
        host = compact.compact_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}

        async def generate(**kwargs):
            if kwargs["output_type"] == "internal":
                example = next(e for e in kwargs["examples"] if e["input"] == "生成一个审批表")
            else:
                example = next(e for e in kwargs["examples"] if e["input"] == "生成一个审批表单")
            return kwargs["compiler"](deepcopy(example["output"]), None)

        context = SimpleNamespace(inputs="生成一个审批表", context=host,
                                  native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)))
        context.inputs = (await self.agent.analyze_form_requirement(context))["output"]
        prepared = await self.agent.prepare_form_requirement(context)
        proposal = prepared["output"]["proposal"]
        self.assertEqual(proposal["status"], "needs_clarification", prepared)
        self.assertIn("哪类审批表单", proposal["question"])
        self.assertEqual(len(proposal["clarificationOptions"]), 4)
        self.assertNotIn("excel_source", str(prepared))
        self.assertNotIn("工作表", str(proposal))
        self.assertNotIn("actions", proposal)
        context.inputs = prepared["output"]
        delivered = await self.agent.generate_confirmed_proposal(context)
        self.assertIn(proposal["summary"], delivered["display_summary"])
        self.assertIn(proposal["question"], delivered["display_summary"])

    async def test_all_answer_keeps_six_fields_through_checkpoints_and_final_delivery(self):
        fields = [
            ("审批事项", "Input"), ("申请部门", "DepartmentSelect"), ("申请人", "PersonSelect"),
            ("审批意见", "Input.TextArea"), ("审批日期", "DatePicker"), ("审批状态", "SelectSingle"),
        ]
        question = "审批事项、申请部门、申请人、审批意见、审批日期、审批状态，这六项需要保留哪些？"
        summary = "已生成包含六项审批字段的提案，请确认后应用。"
        host = compact.compact_host()
        before = deepcopy(host)
        original = "生成一个审批表"
        requests = []

        async def generate(**kwargs):
            requests.append(kwargs)
            user_input = kwargs["input_data"]["user_input"]
            if kwargs["output_type"] == "internal":
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                    "components": sorted({component for _, component in fields}),
                    "properties": [], "node_ids": [], "knowledge_only": False,
                }}, None)
            if isinstance(user_input, str):
                return kwargs["compiler"]({"plan_items": [{"capability": "proposal.needs_clarification", "slots": {
                    "request_intent": "form_creation", "clarification_kind": "other",
                    "summary": "需要确认审批表的字段范围。", "question": question,
                }}]}, None)
            self.assertEqual(user_input, {"original_request": original,
                "clarification_answer": {"question": question, "text": "全部"}})
            items = [{"capability": "proposal.begin", "slots": {
                "request_intent": "form_creation", "result_kind": "form_fields", "mode": "append", "summary": summary,
            }}]
            for index, (label, component) in enumerate(fields, 1):
                slots = {"client_ref": f"approval_{index}", "name": f"approval_{index}",
                         "component_name": component, "label": label}
                if component == "SelectSingle":
                    slots["options"] = [{"label": "待审批", "value": "1"}, {"label": "已审批", "value": "2"}]
                items.append({"capability": "form.field.define", "slots": slots})
            return kwargs["compiler"]({"plan_items": items}, None)

        context = SimpleNamespace(inputs=original, context=host, event_publisher=AsyncMock(),
            clarification=SimpleNamespace(request=AsyncMock(return_value={"kind": "text", "text": "全部"})),
            native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)))
        for handler in (self.agent.analyze_form_requirement, self.agent.prepare_form_requirement,
                        self.agent.collect_guidance, self.agent.analyze_confirmed_requirement,
                        self.agent.prepare_confirmed_requirement):
            result = await handler(context)
            self.assertEqual(result["status"], "completed", result)
            context.inputs = json.loads(json.dumps(result["output"], ensure_ascii=False))
            self.assertNotIn("excel_source", str(context.inputs))
            self.assertNotIn("excel_requirements", str(context.inputs))
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]], [f[0] for f in fields])
        self.assertEqual([a["payload"]["componentName"] for a in proposal["actions"]], [f[1] for f in fields])
        self.assertEqual(result["display_summary"], proposal["summary"])
        self.assertNotIn("Excel", result["display_summary"])
        self.assertEqual(set(result["output"]), {"form_proposal"})
        self.assertEqual(host, before)
        self.assertEqual([r["output_type"] for r in requests], ["internal", "json", "internal", "json"])
        context.clarification.request.assert_awaited_once()
        context.event_publisher.assert_awaited_once()

    async def test_explicit_missing_excel_still_reports_original_diagnostic(self):
        async def generate(**kwargs):
            return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                "components": [], "properties": [], "node_ids": [],
                "excel_source": {"status": "unavailable", "request_intent": "form_creation",
                                 "question": "当前未能读取所引用Excel的完整字段内容。"},
            }}, None)

        context = SimpleNamespace(inputs="根据上传的xlsx生成表单", context=compact.compact_host(),
            event_publisher=AsyncMock(), native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)))
        result = await self.agent.generate_form_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", result)
        self.assertIn("Excel", result["display_summary"])
        self.assertEqual(result["display_summary"], proposal["summary"])
        self.assertNotIn("actions", proposal)
        context.native_capability.generate.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
