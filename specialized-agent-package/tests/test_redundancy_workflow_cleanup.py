"""Regression coverage through the registered workflow after legacy-chain removal."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from compiler_package import load_compiler_module
from test_capability_profile import host
import test_component_workflow as harness
from test_component_workflow import fragment, item, plan, workflow

proposal = load_compiler_module("proposal")
property_generation = load_compiler_module("property_generation")


class WorkflowCleanupTests(unittest.IsolatedAsyncioTestCase):
    runner = harness.ComponentWorkflowTests.runner
    run_step = harness.ComponentWorkflowTests.run_step
    finish = harness.ComponentWorkflowTests.finish

    def test_clarification_menu_has_no_obsolete_field_draft(self):
        menu = proposal.proposal_capabilities(host())
        schema = next(entry["slots_schema"] for entry in menu
                      if entry["capability"] == "proposal.needs_clarification")
        self.assertFalse(schema["additionalProperties"])
        self.assertNotIn("field_draft", schema["properties"])
        self.assertIn("scenario_options", schema["properties"])
        self.assertIn("choices", schema["properties"])

    def test_compiler_rejects_removed_clarification_slots(self):
        for slot in ("field_draft", "field_requirements"):
            with self.subTest(slot=slot), self.assertRaisesRegex(ValueError, "未登记槽位"):
                proposal.compile_form_proposal({"capability": "proposal.needs_clarification", "slots": {
                    "summary": "请补充字段。", "question": "字段叫什么？", slot: {}}}, host())

    def test_unregistered_form_capabilities_are_explicitly_unsupported_without_actions(self):
        for capability in ("form.set_validation", "form.upsert_linkage", "form.set_formula"):
            with self.subTest(capability=capability):
                result = proposal.compile_form_proposal({"plan_items": [
                    {"capability": "proposal.begin", "slots": {"summary": "配置字段。", "result_kind": "form_actions"}},
                    {"capability": capability, "slots": {"payload": {"nodeId": "existing"}}},
                ]}, host())
                output = result["output"]["form_proposal"]
                self.assertEqual(output["status"], "unsupported")
                self.assertEqual(output["diagnostics"][0]["code"], "UNSUPPORTED_CAPABILITY")
                self.assertNotIn("actions", output)

    async def test_registered_property_group_uses_one_model_view_and_preserves_snapshot(self):
        context = host()
        before = deepcopy(context)
        run = self.runner(plan(item("property_changes", "已有字段", "Input", "existing", ["label"])),
            [fragment("form.property.change", node_id="existing", property="label", operation="set", value="新标题")],
            context=context)
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "completed", result)
        with patch.object(workflow, "model_host_context", wraps=workflow.model_host_context) as projection:
            result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(projection.call_count, 1)
        request = run.calls[-1]
        self.assertNotIn("examples", request)
        self.assertNotIn("proposal.begin", [entry["capability"] for entry in request["allowed_capabilities"]])
        self.assertIn("当前属性组", "\n".join(request["prompt_rules"]))
        for key in run.keys[-2:]:
            result = await self.run_step(run, key)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 1)
        self.assertEqual(run.step.context, before)
        self.assertEqual(len(run.delivered), 1)

    async def test_draft_discussion_clarification_only_offers_consumed_question_slots(self):
        context = host()
        draft = proposal.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {"summary": "新增电话字段。",
                "mode": "append", "request_intent": "field_change", "result_kind": "form_fields"}},
            {"capability": "form.field.define", "slots": {
                "client_ref": "phone", "label": "电话", "name": "phone", "component_name": "Input", "required": True}},
        ]}, context)["output"]["form_proposal"]
        self.assertEqual(draft["status"], "ready", draft)
        context["proposalDraft"] = deepcopy(draft)

        def clarify(request):
            schema = next(entry["slots_schema"] for entry in request["allowed_capabilities"]
                          if entry["capability"] == "proposal.needs_clarification")
            self.assertNotIn("scenario_options", schema["properties"])
            self.assertNotIn("field_draft", schema["properties"])
            self.assertIn("question", schema["properties"])
            self.assertIn("choices", schema["properties"])
            return fragment("proposal.needs_clarification", summary="请明确想了解的内容。",
                question="想了解哪个配置？", choices=["是否必填", "字段名称"], request_intent="other")

        run = self.runner(plan(item("no_change", None, None), intent="other",
            base_proposal_id=draft["proposalId"]), [clarify,
                fragment("proposal.no_change", summary="电话字段建议为必填。", request_intent="other")],
            context=context, answers=[{"kind": "selected", "selected_option_id": "choice-1"}])
        run.step.inputs = "解释这份待确认提案。"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        output = result["output"]["form_proposal"]
        self.assertEqual(output["status"], "no_change", output)
        self.assertNotIn("actions", output)
        self.assertNotIn("baseProposalId", output)
        run.step.clarification.request.assert_awaited_once()
        self.assertEqual(run.step.context, context)

    def test_lightweight_property_rules_retain_conditional_business_constraints(self):
        for prop, expected in (("descriptionDisplay", "不因全局extraType"),
                               ("options", "option-patches.v2"),
                               ("numericRange", "一条numericRange动作"),
                               ("selectionLimit", "count:整数"),
                               ("textLengthLimit", "真实正整数阈值"),
                               ("isUnique", "不以查重服务为前提")):
            with self.subTest(property=prop):
                scope = {"properties": [{"component_name": "Input", "property": prop}]}
                before = deepcopy(scope)
                rules = property_generation.property_group_rules(scope, "仅处理表单业务。")
                self.assertIn(expected, "\n".join(rules))
                self.assertEqual(scope, before)
                self.assertTrue(all(isinstance(rule, str) for rule in rules))


if __name__ == "__main__":
    unittest.main()
