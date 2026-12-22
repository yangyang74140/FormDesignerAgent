"""JSON source helpers and component-workflow attachment regressions."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from compiler_package import load_compiler_module
from test_capability_profile import host
from test_component_workflow import item as plan_item

json_source = load_compiler_module("json_requirements")
source_workflow = load_compiler_module("component_json_source")
workflow = load_compiler_module("component_workflow")


def source(document, **changes):
    value = {"status": "ready", "request_intent": "form_creation", "file_name": "字段.json",
             "complete": True, "content": json.dumps(document, ensure_ascii=False)}
    value.update(changes)
    return value


def nested_document():
    return {"fields": [{"componentName": "SectionGroup", "componentCategory": "container",
                        "children": [{"componentName": "Input", "props": {
                            "label": "联系人", "name": "contact", "required": True}}]}]}


class JsonSourceHelperTests(unittest.TestCase):
    def test_freezes_complete_field_names_required_and_options_without_rewriting(self):
        raw = source({"fields": [
            {"componentName": "Input", "props": {"label": "姓名", "name": "person_name", "required": True}},
            {"componentName": "Radio.Group", "props": {"label": "状态", "name": "status", "required": True,
                "options": [{"label": "在职", "value": "0"}, {"label": "离职", "value": "1"}]}}
        ]})
        frozen = source_workflow.freeze_attachment_source("json", raw, host(), original_input={"json_source": raw})
        requirements, seeds = frozen["requirements"], frozen["seeds"]
        self.assertEqual(requirements["status"], "ready")
        self.assertEqual(seeds[0]["name"], "person_name")
        self.assertTrue(seeds[0]["required"])
        self.assertEqual(seeds[1]["name"], "status")
        self.assertTrue(seeds[1]["required"])
        self.assertEqual(seeds[1]["options"], [
            {"label": "在职", "value": "0"}, {"label": "离职", "value": "1"}])
        self.assertEqual(requirements["source"], raw)

    def test_unavailable_or_incomplete_source_has_no_seed_and_only_unsupported_ir(self):
        for raw in (
            source({"fields": [{"componentName": "Input", "props": {"label": "姓名"}}]}, complete=False),
            {"status": "unavailable", "request_intent": "form_creation", "question": "平台未提供完整JSON。"},
            {"status": "unsupported", "request_intent": "form_creation", "question": "JSON含有不支持配置。"},
        ):
            with self.subTest(status=raw["status"], complete=raw.get("complete")):
                frozen = source_workflow.freeze_attachment_source("json", raw, host(), original_input={"json_source": raw})
                self.assertIn(frozen["requirements"]["status"], {"unavailable", "unsupported"})
                self.assertEqual(frozen["seeds"], [])
                self.assertEqual(frozen["ir"]["plan_items"][0]["capability"], "proposal.unsupported")
                self.assertNotIn("form.field.define", [entry["capability"] for entry in frozen["ir"]["plan_items"]])

    def test_nested_source_only_becomes_ready_after_explicit_flatten_confirmation(self):
        original = source(nested_document())
        self.assertEqual(json_source.extract_json_requirements(original)["status"], "needs_clarification")
        updated = deepcopy(original)
        updated["flatten_nested"] = True
        requirements = source_workflow.validate_json_scope_answer(original, updated, "同意，仅把字段提取为平级组件")
        self.assertEqual(requirements["status"], "ready")
        self.assertEqual(requirements["fields"][0]["label"], "联系人")
        self.assertEqual(requirements["fields"][0]["required"], True)
        self.assertEqual(requirements["source"]["content"], original["content"])
        for answer in ("不接受平级提取", "请保留嵌套结构"):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                source_workflow.validate_json_scope_answer(original, updated, answer)
        rewritten = deepcopy(updated)
        rewritten["content"] = json.dumps({"fields": []})
        with self.assertRaisesRegex(ValueError, "更换或改写"):
            source_workflow.validate_json_scope_answer(original, rewritten, "同意平级提取")

    def test_frozen_json_source_cannot_be_omitted_or_rewritten(self):
        raw = source({"fields": [{"componentName": "Input", "props": {"label": "姓名"}}]})
        original = {"original_request": "根据附件新增字段", "json_source": raw}
        self.assertEqual(source_workflow.frozen_json_source(original), raw)
        with self.assertRaisesRegex(ValueError, "缺少 JSON 来源材料"):
            source_workflow.freeze_attachment_source("json", None, host(), original_input=original)
        changed = deepcopy(raw)
        changed["content"] = json.dumps({"fields": []})
        with self.assertRaisesRegex(ValueError, "不能更换或改写来源材料"):
            source_workflow.freeze_attachment_source("json", changed, host(), original_input=original)
        frozen = source_workflow.freeze_attachment_source("json", deepcopy(raw), host(), original_input=original)
        self.assertEqual(frozen["requirements"]["source"], raw)

    def test_json_source_transition_requires_real_user_confirmation(self):
        original = source(nested_document(), target={"kind": "root", "index": 2})
        updated = deepcopy(original)
        updated["flatten_nested"] = True
        frozen_envelope = {"json_source": original}
        self.assertEqual(source_workflow.validate_planned_json_source(
            updated, frozen_envelope, previous_source=original,
            clarification_answer="同意，仅平级提取")["status"], "ready")
        frozen_envelope = {"json_source": original}
        for answer in ("展平吧", "是否可以平级提取？", "请保留原结构"):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                source_workflow.validate_planned_json_source(updated, frozen_envelope,
                    previous_source=original, clarification_answer=answer)
        for changed_key, changed_value in (("content", json.dumps({"fields": []})),
                                          ("file_name", "其他.json"), ("complete", False),
                                          ("target", {"kind": "root", "index": 3})):
            rewritten = deepcopy(updated)
            rewritten[changed_key] = changed_value
            with self.subTest(changed_key=changed_key), self.assertRaises(ValueError):
                source_workflow.validate_planned_json_source(
                    rewritten, frozen_envelope, previous_source=original, clarification_answer="同意，仅平级提取")
        with self.assertRaises(ValueError):
            source_workflow.validate_planned_json_source(None, frozen_envelope,
                previous_source=original, clarification_answer="同意，仅平级提取")


@unittest.skipUnless("json_source" in workflow._PLAN_SCHEMA["properties"],
                     "Component workflow JSON-source wiring is pending parent integration")
class JsonComponentWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def runner(self, plan_ir, responses, *, answers=()):
        from test_component_workflow import ComponentWorkflowTests
        return ComponentWorkflowTests().runner(plan_ir, responses, answers=answers)

    async def run_workflow(self, run):
        test_helpers = __import__("test_component_workflow").ComponentWorkflowTests()
        for key in run.keys:
            result = await test_helpers.run_step(run, key)
            if result.get("status") != "completed":
                return result
        return result

    async def test_valid_json_seed_uses_no_component_material_model_call(self):
        raw = source({"fields": [{"componentName": "Input", "props": {
            "label": "姓名", "name": "person_name", "required": True}}]})
        plan_ir = {"capability": "form.work.plan", "slots": {"summary": "根据JSON整理字段。",
            "request_intent": "form_creation", "mode": "append", "clarification_required": False,
            "items": [plan_item()], "json_source": raw}}
        run = self.runner(plan_ir, [])
        run.step.inputs = {"original_request": "根据JSON整理字段。", "json_source": raw}
        with patch.object(source_workflow, "extract_json_requirements", wraps=source_workflow.extract_json_requirements) as extract:
            result = await self.run_workflow(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["name"], "person_name")
        self.assertTrue(proposal["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(extract.call_count, 1)

    async def test_json_more_than_twenty_fields_preserves_order_and_single_proposal(self):
        raw = source({"fields": [{"componentName": "Input", "props": {
            "label": f"字段{index}", "name": f"field_{index}", "required": True}} for index in range(25)]})
        plan_ir = {"capability": "form.work.plan", "slots": {"summary": "根据JSON整理全部字段。",
            "request_intent": "form_creation", "mode": "append", "clarification_required": False,
            "items": [plan_item()], "json_source": raw}}
        run = self.runner(plan_ir, [])
        run.step.inputs = {"original_request": "根据JSON整理全部字段。", "json_source": raw}
        result = await self.run_workflow(run)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["name"] for action in proposal["actions"]],
                         [f"field_{index}" for index in range(25)])
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(len(run.delivered), 1)
        self.assertEqual(len(run.keys), 4)

    async def test_incomplete_json_returns_nonexecuting_unsupported_without_clarification(self):
        raw = source({"fields": [{"componentName": "Input", "props": {"label": "姓名"}}]}, complete=False)
        plan_ir = {"capability": "form.work.plan", "slots": {"summary": "根据JSON整理字段。",
            "request_intent": "form_creation", "mode": "append", "clarification_required": False,
            "items": [plan_item()], "json_source": raw}}
        run = self.runner(plan_ir, [])
        run.step.inputs = {"original_request": "根据JSON整理字段。", "json_source": raw}
        result = await self.run_workflow(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(len(run.calls), 1)
        self.assertFalse(run.step.clarification.request.await_count)

    async def test_nested_source_requires_explicit_flattening_before_seed_generation(self):
        raw = source(nested_document())
        flattened = deepcopy(raw)
        flattened["flatten_nested"] = True
        plan_ir = {"capability": "form.work.plan", "slots": {"summary": "根据JSON整理字段。",
            "request_intent": "form_creation", "mode": "append", "clarification_required": False,
            "items": [plan_item()], "json_source": raw}}
        answered_plan = deepcopy(plan_ir)
        answered_plan["slots"]["json_source"] = flattened
        run = self.runner(plan_ir, [answered_plan], answers=[{"kind": "text", "text": "同意，仅提取为平级字段"}])
        run.step.inputs = {"original_request": "根据JSON整理字段。", "json_source": raw}
        with patch.object(workflow, "freeze_attachment_source", wraps=workflow.freeze_attachment_source) as freeze:
            result = await self.run_workflow(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "联系人")
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(run.step.clarification.request.await_count, 1)
        self.assertEqual(freeze.call_count, 2)
        self.assertEqual(freeze.call_args.kwargs["previous_source"], raw)
        self.assertEqual(freeze.call_args.kwargs["clarification_answer"], "同意，仅提取为平级字段")

    async def test_historical_flatten_agreement_cannot_authorize_current_vague_answer(self):
        raw = source(nested_document())
        plan_ir = {"capability": "form.work.plan", "slots": {"summary": "根据JSON整理字段。",
            "request_intent": "form_creation", "mode": "append", "clarification_required": False,
            "items": [plan_item()], "json_source": raw}}
        answered_plan = deepcopy(plan_ir)
        answered_plan["slots"]["json_source"]["flatten_nested"] = True
        run = self.runner(plan_ir, [answered_plan], answers=[{"kind": "text", "text": "继续"}])
        run.step.inputs = {"original_request": "根据JSON整理字段。", "json_source": raw,
                           "clarification_answer": {"text": "同意，仅提取为平级字段"}}
        original = deepcopy(run.step.inputs)
        result = await self.run_workflow(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)
        self.assertEqual(raw, original["json_source"])
        self.assertEqual(len(run.calls), 2)

    async def test_refusing_nested_flattening_stops_without_replanning_or_actions(self):
        raw = source(nested_document())
        original = deepcopy(raw)
        plan_ir = {"capability": "form.work.plan", "slots": {"summary": "根据JSON整理字段。",
            "request_intent": "form_creation", "mode": "append", "clarification_required": False,
            "items": [plan_item()], "json_source": raw}}
        for answer in ("不", "请保留嵌套结构", "no"):
            with self.subTest(answer=answer):
                run = self.runner(plan_ir, [], answers=[{"kind": "text", "text": answer}])
                run.step.inputs = {"original_request": "根据JSON整理字段。", "json_source": raw}
                result = await self.run_workflow(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)
                self.assertIn("未确认", proposal["summary"])
                self.assertEqual(len(run.calls), 1)
                self.assertEqual(run.step.clarification.request.await_count, 1)
                self.assertEqual(raw, original)

    async def test_frozen_json_material_cannot_be_omitted_or_changed_in_initial_plan(self):
        raw = source({"fields": [{"componentName": "Input", "props": {"label": "姓名"}}]})
        original_request = {"original_request": "根据已提供的JSON添加字段", "json_source": raw}
        for planned in (None, {**deepcopy(raw), "content": json.dumps({"fields": []})}):
            with self.subTest(planned=planned is not None):
                plan_ir = {"capability": "form.work.plan", "slots": {"summary": "根据JSON整理字段。",
                            "request_intent": "form_creation", "mode": "append", "clarification_required": False,
                            "items": [plan_item()]}}
                if planned is not None:
                    plan_ir["slots"]["json_source"] = planned
                run = self.runner(plan_ir, [])
                run.step.inputs = original_request
                result = await self.run_workflow(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(len(run.calls), 1)
                self.assertFalse(run.delivered)
