"""Four registered stages keep real checkpoints without reserved empty slots."""
from copy import deepcopy
import json

from workflow_fixtures import WorkflowTestCase, creation, item, plan, workflow


class PipelineIdleBudgetTests(WorkflowTestCase):
    def test_registered_timeouts_and_visibility_are_unchanged(self):
        run = self.runner(plan(item()), [creation(required=False)])
        steps = list(run.registrations.values())
        self.assertEqual(len(steps), 4)
        self.assertEqual([step["timeout_ms"] for step in steps], [120000, 0, 0, 120000])
        self.assertEqual([step["output_visibility"] for step in steps], ["internal"] * 3 + ["final_artifact"])
        self.assertTrue(all(step["reasoning_visibility"] == "trace_only" for step in steps))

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
