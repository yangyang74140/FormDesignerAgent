"""An empty canvas is an existing form; confirmation follows business intent."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import blank_context, assert_non_executable
from test_existing_canvas import saved_context as existing_context
import test_output_preview

guidance = load_compiler_module("guidance")
compiler = load_compiler_module("proposal")


def field_request(intent="field_change", mode="append"):
    return {"plan_items": [
        {"capability": "proposal.begin", "slots": {
            "request_intent": intent, "summary": "新增监护人字段", "result_kind": "form_fields", "mode": mode,
        }},
        {"capability": "form.field.define", "slots": {
            "client_ref": "guardian", "component_name": "Input", "label": "监护人", "name": "guardian",
            "required": True, "placeholder": "请输入监护人姓名",
        }},
    ]}


class FormCreationGuidanceTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    def test_empty_canvas_requires_both_schema_and_canvas_signals(self):
        host = blank_context()
        host["target"]["formId"] = "existing-form"
        self.assertTrue(guidance.is_empty_canvas(host))
        existing = existing_context()
        existing["canvas"]["isBlank"] = True
        for value in (existing, {}, {"currentSchema": {"fields": []}}, {"canvas": {"isBlank": True}},
                      {**host, "currentSchema": None}, {**host, "canvas": None},
                      {**host, "canvas": {"isBlank": False}}, {**host, "canvas": {"isBlank": 1}}):
            self.assertFalse(guidance.is_empty_canvas(value))

    async def test_direct_additions_do_not_ask_to_prepare_a_form(self):
        for host, intent, mode, kind in (
            (blank_context(), "field_change", "append", "shared.form-change-confirm"),
            (existing_context(), "field_change", "append", "shared.form-change-confirm"),
            (blank_context(), "form_creation", "replace_empty_form", "shared.form-create-confirm"),
            (existing_context(), "form_creation", "append", "shared.form-create-confirm"),
        ):
            with self.subTest(intent=intent, blank=host["canvas"]["isBlank"]):
                before = deepcopy(host)
                request = "新建学生表，包含监护人字段" if intent == "form_creation" else "新增监护人字段"

                async def generate(**kwargs):
                    return kwargs["compiler"](field_request(intent, mode), None)

                context = SimpleNamespace(inputs=request, context=host, event_publisher=AsyncMock(),
                    native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)),
                    clarification=SimpleNamespace(request=AsyncMock()))
                prepared = await self.agent.prepare_form_requirement(context)
                self.assertEqual(prepared["status"], "completed", prepared)
                context.inputs = prepared["output"]
                context.inputs = (await self.agent.collect_guidance(context))["output"]
                result = await self.agent.generate_confirmed_proposal(context)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["mode"], mode)
                self.assertEqual(proposal["presentation"]["kind"], kind)
                self.assertEqual(proposal["actions"][0]["payload"]["props"], {
                    "label": "监护人", "name": "guardian", "required": True, "placeholder": "请输入监护人姓名"})
                context.clarification.request.assert_not_awaited()
                context.native_capability.generate.assert_awaited_once()
                context.event_publisher.assert_awaited_once()
                self.assertEqual(host, before)

    def test_omitted_intent_preserves_mode_based_card_selection(self):
        for mode, kind in (("append", "shared.form-change-confirm"), ("replace_empty_form", "shared.form-create-confirm")):
            ir = field_request(mode=mode)
            del ir["plan_items"][0]["slots"]["request_intent"]
            proposal = compiler.compile_form_proposal(ir, blank_context())["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "ready", proposal)
            self.assertEqual(proposal["presentation"]["kind"], kind)

    def test_empty_canvas_preserves_field_candidate_clarification(self):
        from test_field_guidance import field_ir
        item = field_ir()
        slots = item["slots"]
        slots["request_intent"] = "field_change"
        draft = slots["field_draft"]
        draft["prefill"] = "新增联系人及备注"
        del draft["begin"]["target"]
        proposal = compiler.compile_form_proposal({"plan_items": [item]}, blank_context())["output"]["form_proposal"]
        self.assertEqual(proposal["clarificationKind"], "field_addition", proposal)
        self.assertEqual(proposal["fieldGuidance"]["fields"], draft["fields"])
        assert_non_executable(self, proposal)
