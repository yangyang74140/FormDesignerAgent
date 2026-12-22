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
