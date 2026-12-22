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


    def test_omitted_intent_preserves_mode_based_card_selection(self):
        for mode, kind in (("append", "shared.form-change-confirm"), ("replace_empty_form", "shared.form-create-confirm")):
            ir = field_request(mode=mode)
            del ir["plan_items"][0]["slots"]["request_intent"]
            proposal = compiler.compile_form_proposal(ir, blank_context())["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "ready", proposal)
            self.assertEqual(proposal["presentation"]["kind"], kind)

    def test_empty_canvas_preserves_incomplete_field_for_business_clarification(self):
        request = field_request()
        del request["plan_items"][1]["slots"]["component_name"]
        proposal = compiler.compile_form_proposal(request, blank_context())["output"]["form_proposal"]
        self.assertEqual(proposal["clarificationKind"], "form_completion", proposal)
        state = proposal["formCompletion"]
        self.assertEqual(state["slot"], "component_name")
        self.assertEqual(state["ir"], request)
        assert_non_executable(self, proposal)
