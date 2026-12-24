"""Four registered stages keep real checkpoints without reserved empty slots."""
from copy import deepcopy
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from compiler_package import load_compiler_module
from test_capability_profile import host
from test_proposal_revision import generate
from workflow_fixtures import WorkflowTestCase, creation, item, plan, workflow


class PipelineIdleBudgetTests(WorkflowTestCase):
    def test_planning_has_no_step_timeout_and_final_delivery_remains_bounded(self):
        run = self.runner(plan(item()), [creation(required=False)])
        steps = list(run.registrations.values())
        self.assertEqual(len(steps), 4)
        self.assertEqual([step["timeout_ms"] for step in steps], [0, 0, 0, 120000])
        self.assertEqual([step["output_visibility"] for step in steps], ["internal"] * 3 + ["final_artifact"])
        self.assertEqual([step["reasoning_visibility"] for step in steps],
                         ["visible", "visible", "trace_only", "trace_only"])

    async def test_plan_checkpoint_precedes_component_model_and_final_delivery(self):
        run = self.runner(plan(item()), [creation(required=False)])
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(run.calls), 1)
        self.assertFalse(run.delivered)
        self.assertEqual(run.step.inputs, json.loads(json.dumps(run.step.inputs)))
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(run.calls), 2)
        self.assertFalse(run.delivered)
        for key in run.keys[2:]:
            result = await self.run_step(run, key)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.delivered), 1)

    async def test_changed_snapshot_or_policy_rejects_checkpoint_without_regeneration(self):
        for change in ("revision", "field", "policy"):
            with self.subTest(change=change):
                run = self.runner(plan(item()), [creation(required=False)])
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                if change == "revision":
                    run.step.context["target"]["revision"] = "new"
                elif change == "field":
                    run.step.context["currentSchema"]["fields"][0]["props"]["label"] = "新标题"
                else:
                    run.step.context["nodePolicies"]["existing"]["canModify"] = False
                result = await self.run_step(run, workflow.PROCESS_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(len(run.calls), 1)
                self.assertFalse(run.delivered)

    async def test_serial_failure_with_null_output_preserves_original_result(self):
        for stage in ("preflight", "replan", "work", "assemble"):
            with self.subTest(stage=stage):
                context = host()
                original = generate(context)
                context["proposalDraft"] = deepcopy(original)
                run = self.runner(plan(item(label="回访方式", component="SelectSingle"),
                    base_proposal_id=original["proposalId"]), [], context=context)
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                handlers = {
                    "preflight": "_preflight", "replan": "_replan",
                    "work": "_advance_work", "assemble": "_assemble",
                }
                failure = {"status": "failed", "output": None, "summary": "原始生成校验失败",
                           "error_code": "native_capability_validation_failed", "abort_run": True,
                           "diagnostics": [{"code": "original-diagnostic"}]}
                before = deepcopy(failure)
                checkpoints = load_compiler_module("work_checkpoint")

                async def restore(runtime):
                    runtime.state, runtime.stage = deepcopy(run.step.inputs), stage
                    return True

                with patch.object(checkpoints.WorkCheckpoint, "restore", restore), patch.object(
                        checkpoints.WorkCheckpoint, "save", new_callable=AsyncMock) as save, patch.object(
                        workflow, handlers[stage], return_value=failure):
                    result = await self.run_step(run, workflow.PROCESS_STEP)

                save.assert_not_awaited()
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], before["error_code"], result)
                self.assertEqual(result["summary"], before["summary"])
                self.assertIsNone(result["output"])
                self.assertTrue(result["abort_run"])
                self.assertIn(before["diagnostics"][0], result["diagnostics"])
                self.assertEqual(failure, before)
                self.assertEqual(len(run.calls), 1)
                self.assertFalse(run.delivered)
                run.step.event_publisher.assert_not_awaited()

    async def test_pending_append_native_failure_with_null_output_keeps_original_diagnostics(self):
        for object_result in (False, True):
            with self.subTest(object_result=object_result):
                context = host()
                context["currentSchema"]["fields"] = []
                context["canvas"]["isBlank"] = True
                context["selection"] = {}
                original = generate(context)
                self.assertEqual(original["status"], "ready", original)
                context["proposalDraft"] = deepcopy(original)
                before_context = deepcopy(context)
                run = self.runner(plan(item(label="回访方式", component="SelectSingle"),
                    base_proposal_id=original["proposalId"]), [], context=context)
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                failure = {"status": "failed", "output": None, "summary": "受控新增IR未通过校验",
                           "error_code": "native_capability_validation_failed",
                           "diagnostics": [{"code": "original-diagnostic", "message": "保留失败原因"}]}
                before = deepcopy(failure)
                run.step.native_capability.generate.side_effect = None
                run.step.native_capability.generate.return_value = (
                    SimpleNamespace(**failure) if object_result else failure)

                result = await self.run_step(run, workflow.PROCESS_STEP)

                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], failure["error_code"])
                self.assertEqual(result["summary"], failure["summary"])
                self.assertTrue(result["abort_run"])
                self.assertIn(failure["diagnostics"][0], result["diagnostics"])
                traces = [entry for entry in result["diagnostics"] if entry.get("code") == "FORM_GENERATION_TRACE"]
                self.assertEqual(traces[-1]["resultStatus"], "failed")
                self.assertEqual(traces[-1]["nativeCalls"], 1)
                self.assertEqual(traces[-1]["compilerCalls"], 0)
                self.assertEqual(run.step.context, before_context)
                self.assertEqual(failure, before)
                self.assertEqual(run.step.native_capability.generate.await_count, 2)
                self.assertFalse(run.delivered)
                run.step.event_publisher.assert_not_awaited()

    async def test_serial_completed_result_requires_a_checkpoint_object(self):
        for output in (None, {}, [], "", 0):
            with self.subTest(output=output):
                run = self.runner(plan(item()), [])
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                with patch.object(workflow, "_preflight", return_value={"status": "completed", "output": output}):
                    result = await self.run_step(run, workflow.PROCESS_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "component_serial_work_invalid")
                self.assertTrue(result["abort_run"])
                self.assertFalse(run.delivered)
                run.step.event_publisher.assert_not_awaited()

    async def test_planning_failure_keeps_original_diagnostic_and_stops(self):
        run = self.runner(plan(item()), [])
        failure = {"status": "failed", "error_code": "native_capability_json_parse_failed",
                   "diagnostics": [{"code": "original-diagnostic"}]}
        before = deepcopy(failure)
        run.step.native_capability.generate.side_effect = None
        run.step.native_capability.generate.return_value = failure
        result = await self.finish(run)
        self.assertEqual(result["error_code"], before["error_code"], result)
        self.assertIn(before["diagnostics"][0], result["diagnostics"])
        self.assertEqual(failure, before)
        run.step.native_capability.generate.assert_awaited_once()
        self.assertFalse(run.delivered)
