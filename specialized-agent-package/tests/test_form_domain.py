"""Verify exclusive form routing and business clarification at SDK boundaries."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from test_form_field_list import blank_context
import test_output_preview


class FormDomainTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    def test_registration_replaces_public_intents_with_form_pipeline(self):
        builder = MagicMock()
        for method in ("use_replace_intent", "use_plan", "output_structured", "pipeline_step", "output_pipeline"):
            getattr(builder, method).return_value = builder
        with patch.object(self.agent, "create_external_agent", return_value=builder):
            self.agent.register_agent(SimpleNamespace())
        builder.use_replace_intent.assert_called_once_with(families=[builder.intent_family.return_value])
        builder.use_plan.assert_called_once_with(
            plan_template_key="standard_generation", strategy="intent_family", enabled=False)
        builder.use_append_intent.assert_not_called()
        builder.use_generic_intent.assert_not_called()
        family = builder.intent_family.call_args.kwargs
        intent = builder.intent.call_args.kwargs
        self.assertEqual(family["fallback_intent"], intent["key"])
        self.assertEqual(family["intents"], [builder.intent.return_value])
        self.assertEqual(intent["output_policy"], self.agent.FORM_PROPOSAL_PIPELINE)
        self.assertIn(self.agent.FORM_DOMAIN_RULE, family["boundary"])
        self.assertIn(self.agent.FORM_DOMAIN_RULE, intent["description"])
        self.assertIn(self.agent.FORM_DOMAIN_RULE, builder.planner_hint.call_args.kwargs["success_criteria"])
        self.assertIn(self.agent.CONVERSATION_CONTEXT_RULE, builder.planner_hint.call_args.kwargs["success_criteria"])
        self.assertIn("是哪一项无法完整表达", intent["examples"])
        for verb in ("生成", "创建", "新增"):
            self.assertIn(verb + "一个学生表", intent["examples"])
            self.assertIn(verb + "一个字段", intent["examples"])
            self.assertIn(verb, family["trigger_keywords"])
        self.assertNotIn("default_output_policy", family)
        self.assertNotIn("output_policy", family)
        self.assertNotIn("base_family", family)

    async def test_form_examples_reach_native_question_and_preserve_answer(self):
        for verb in ("生成", "创建", "新增"):
            with self.subTest(verb=verb):
                original = verb + "一个学生表，先确认需要哪些字段"
                host = blank_context()
                before = deepcopy(host)
                context = SimpleNamespace(
                    inputs=original, context=host,
                    native_capability=SimpleNamespace(generate=AsyncMock()),
                    clarification=SimpleNamespace(request=AsyncMock(return_value={"kind": "text", "text": "只要学号文本框"})),
                    event_publisher=AsyncMock(),
                )
                async def generate(**kwargs):
                    self.assertIn(self.agent.FORM_DOMAIN_RULE, kwargs["task"])
                    self.assertIn(self.agent.FORM_DOMAIN_RULE, kwargs["prompt_rules"])
                    if isinstance(kwargs["input_data"]["user_input"], str):
                        example = next(item for item in kwargs["examples"] if item["input"] == original)
                        return kwargs["compiler"](example["output"], None)
                    answered = kwargs["input_data"]["user_input"]
                    self.assertEqual(answered["original_request"], original)
                    self.assertEqual(answered["clarification_answer"]["text"], "只要学号文本框")
                    return kwargs["compiler"]({"plan_items": [
                        {"capability": "proposal.begin", "slots": {
                            "request_intent": "form_creation", "summary": "生成仅含学号的表单。",
                            "result_kind": "form_fields", "mode": "replace_empty_form",
                        }},
                        {"capability": "form.field.define", "slots": {
                            "client_ref": "student_no", "name": "student_no", "label": "学号", "component_name": "Input",
                        }},
                    ]}, None)
                context.native_capability.generate.side_effect = generate
                prepared = await self.agent.prepare_form_requirement(context)
                self.assertEqual(prepared["status"], "completed", prepared)
                self.assertNotIn("actions", prepared["output"]["proposal"])
                context.inputs = prepared["output"]
                confirmed = await self.agent.collect_guidance(context)
                question = context.clarification.request.await_args.kwargs
                self.assertIn("表单需要包含哪些字段", question["question"])
                self.assertIsNone(question["options"])
                for unrelated in ("MySQL", "SQL", "Markdown", "Excel", "CSV"):
                    self.assertNotIn(unrelated, question["question"])
                context.inputs = confirmed["output"]
                result = await self.agent.generate_confirmed_proposal(context)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready")
                self.assertEqual(len(proposal["actions"]), 1)
                self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "学号")
                self.assertEqual(context.context, before)
                self.assertEqual(context.native_capability.generate.await_count, 2)
                context.clarification.request.assert_awaited_once()
                context.event_publisher.assert_awaited_once()
