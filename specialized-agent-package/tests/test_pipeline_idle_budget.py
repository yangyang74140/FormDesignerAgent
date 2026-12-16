"""Verify finite-step registration and pure generation-helper checkpoint boundaries."""
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import test_compact_context as fixtures
from test_compact_context import compact_host, property_ir


class IdleBudgetExceeded(RuntimeError):
    pass


class PipelineIdleBudgetTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.RealDemandPipelineTests.setUpClass.__func__(cls)

    def registered_steps(self):
        builder = MagicMock()
        for method in ("use_replace_intent", "use_plan", "output_structured", "pipeline_step", "output_pipeline"):
            getattr(builder, method).return_value = builder
        with patch.object(self.agent, "create_external_agent", return_value=builder):
            self.agent.register_agent(SimpleNamespace())
        return [call.kwargs for call in builder.pipeline_step.call_args_list]

    def test_diagnostics_do_not_change_registered_timeouts_or_visibility(self):
        steps = self.registered_steps()
        self.assertEqual(len(steps), 4)
        self.assertEqual(len({step["key"] for step in steps}), len(steps))
        self.assertEqual([step["timeout_ms"] for step in steps], [120000, 0, 0, 120000])
        self.assertEqual([step["output_visibility"] for step in steps],
                         ["internal"] * (len(steps) - 1) + ["final_artifact"])
        self.assertTrue(all(step["reasoning_visibility"] == "trace_only" for step in steps))

    async def test_analysis_and_compiler_helpers_can_return_separate_checkpoints(self):
        host = compact_host()
        original = deepcopy(host)
        clock, last_progress = 0, 0
        calls, per_step = [], []
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}

        async def generate(**kwargs):
            nonlocal clock
            internal = kwargs["output_type"] == "internal"
            clock += 28 if internal else 35
            calls.append(kwargs["output_type"])
            if clock - last_progress >= 60:
                raise IdleBudgetExceeded(f"idle_exceeded_60s: {clock - last_progress}s without a completed step")
            ir = {"capability": "form.requirements.analyze", "slots": scope} if internal else property_ir()
            return kwargs["compiler"](ir, None)

        context = SimpleNamespace(inputs={"user_input": "把姓名标题改为学生姓名", "intent_context": {}, "task_plan": {}},
            context=host, native_capability=SimpleNamespace(generate=generate), event_publisher=AsyncMock())
        for handler in (self.agent.analyze_form_requirement, self.agent.prepare_form_requirement,
                        self.agent.generate_confirmed_proposal):
            start = len(calls)
            result = await handler(context)
            self.assertEqual(result["status"], "completed", result)
            last_progress = clock
            per_step.append(len(calls) - start)
            context.inputs = json.loads(json.dumps(result["output"], ensure_ascii=False))
        self.assertEqual(calls, ["internal", "json"])
        self.assertLessEqual(max(per_step), 1)
        self.assertEqual(context.inputs["form_proposal"]["status"], "ready")
        self.assertEqual(context.inputs["form_proposal"]["actions"][0]["payload"]["value"], "学生姓名")
        self.assertEqual(host, original)
        context.event_publisher.assert_awaited_once()

    def context(self, host=None):
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}

        async def generate(**kwargs):
            ir = {"capability": "form.requirements.analyze", "slots": scope} if kwargs["output_type"] == "internal" else property_ir()
            return kwargs["compiler"](ir, None)

        return SimpleNamespace(inputs="把姓名标题改为学生姓名", context=host or compact_host(),
            native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)), event_publisher=AsyncMock())

    async def test_checkpoint_is_internal_serializable_and_does_not_copy_host_or_credentials(self):
        context = self.context()
        context.context.update(request_token="private-request-token", service_config={"base_url": "private-service"})
        result = await self.agent.analyze_form_requirement(context)
        self.assertEqual(result["status"], "completed", result)
        checkpoint = result["output"]["requirement_analysis"]
        serialized = json.dumps(checkpoint, ensure_ascii=False)
        for excluded in ("private-request-token", "private-service", "currentSchema", "capabilities", "nodePolicies"):
            self.assertNotIn(excluded, serialized)
        self.assertEqual(checkpoint["original_input"], context.inputs)
        context.event_publisher.assert_not_awaited()
        context.inputs = json.loads(json.dumps(result["output"], ensure_ascii=False))
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["output"]["original_input"], "把姓名标题改为学生姓名")
        self.assertEqual(prepared["output"]["proposal"]["status"], "ready", prepared)
        self.assertEqual([call.kwargs["output_type"] for call in context.native_capability.generate.await_args_list],
                         ["internal", "json"])
        context.event_publisher.assert_not_awaited()

    async def test_changed_snapshot_or_node_policy_rejects_checkpoint_before_generation(self):
        for change in ("revision", "field", "policy", "scope"):
            with self.subTest(change=change):
                context = self.context()
                context.inputs = (await self.agent.analyze_form_requirement(context))["output"]
                if change == "revision":
                    context.context["target"]["revision"] = "new-revision"
                elif change == "field":
                    context.context["currentSchema"]["fields"][0]["props"]["label"] = "未保存的新标题"
                elif change == "policy":
                    context.context["nodePolicies"]["n1"]["canModify"] = False
                else:
                    context.inputs["requirement_analysis"]["requirement_scope"]["node_ids"] = ["nonexistent"]
                result = await self.agent.prepare_form_requirement(context)
                self.assertEqual(result["error_code"], "form_requirement_analysis_stale", result)
                self.assertTrue(result["abort_run"])
                context.native_capability.generate.assert_awaited_once()
                context.event_publisher.assert_not_awaited()

    async def test_confirmed_answer_analysis_is_checkpointed_without_reanalyzing_during_revalidation(self):
        context = self.context()
        context.inputs = {"original_input": "调整姓名", "answer": {"text": "标题改为学生姓名"},
                          "proposal": {"status": "needs_clarification"}}
        original = deepcopy(context.inputs)
        analyzed = await self.agent.analyze_confirmed_requirement(context)
        self.assertEqual(context.inputs, original)
        context.inputs = json.loads(json.dumps(analyzed["output"], ensure_ascii=False))
        validated = await self.agent.prepare_confirmed_requirement(context)
        self.assertEqual(validated["output"]["proposal"]["status"], "ready", validated)
        self.assertNotIn("answer", validated["output"])
        self.assertNotIn("confirmed_requirement_analysis", validated["output"])
        self.assertEqual([call.kwargs["output_type"] for call in context.native_capability.generate.await_args_list],
                         ["internal", "json"])
        for call in context.native_capability.generate.await_args_list:
            self.assertEqual(call.kwargs["input_data"]["user_input"], {
                "original_request": "调整姓名", "clarification_answer": {"text": "标题改为学生姓名"}})
        context.inputs = validated["output"]
        final = await self.agent.generate_confirmed_proposal(context)
        self.assertEqual(set(final["output"]), {"form_proposal"})
        context.event_publisher.assert_awaited_once()

    async def test_changed_clarification_answer_rejects_checkpoint_before_generation(self):
        context = self.context()
        context.inputs = {"original_input": "调整姓名", "answer": {"text": "标题改为学生姓名"},
                          "proposal": {"status": "needs_clarification"}}
        context.inputs = (await self.agent.analyze_confirmed_requirement(context))["output"]
        context.inputs["answer"]["text"] = "改为学号"
        result = await self.agent.prepare_confirmed_requirement(context)
        self.assertEqual(result["error_code"], "form_requirement_analysis_stale", result)
        context.native_capability.generate.assert_awaited_once()

    async def test_analysis_failure_stops_pipeline_without_second_model_call(self):
        context = self.context()
        failure = {"status": "failed", "error_code": "native_capability_json_parse_failed",
                   "diagnostics": [{"code": "original-diagnostic"}]}
        context.native_capability.generate.side_effect = None
        context.native_capability.generate.return_value = failure
        result = await self.agent.analyze_form_requirement(context)
        original_diagnostics = [item for item in result["diagnostics"] if item.get("code") != "FORM_GENERATION_TRACE"]
        self.assertEqual({**result, "diagnostics": original_diagnostics}, {**failure, "abort_run": True})
        self.assertEqual(failure["diagnostics"], [{"code": "original-diagnostic"}])
        context.native_capability.generate.assert_awaited_once()

    async def test_resume_and_already_frozen_results_bypass_analysis(self):
        context = self.context()
        context.inputs = {"resume_field_clarification": {"pendingId": "existing-pending"}}
        result = await self.agent.analyze_form_requirement(context)
        self.assertEqual(result["output"], context.inputs)
        for extra in ({}, {"formCreationConfirmation": {}}, {"fieldSelection": {}}):
            context.inputs = {"original_input": "新增字段", "proposal": {"status": "ready"}, **extra}
            if extra:
                context.inputs["answer"] = {"text": "不应再生成"}
            result = await self.agent.analyze_confirmed_requirement(context)
            self.assertEqual(result["output"], context.inputs)
        context.native_capability.generate.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
