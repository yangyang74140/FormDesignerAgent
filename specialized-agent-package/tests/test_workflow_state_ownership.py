"""Task-local state avoids JSON shuttling without weakening persistent checkpoints."""
from collections import Counter
from copy import deepcopy
from unittest.mock import patch

from compiler_package import load_compiler_module
from test_capability_profile import field_ir
from workflow_fixtures import WorkflowTestCase, creation, item, plan, workflow

checkpoints = load_compiler_module("work_checkpoint")
proposal = load_compiler_module("proposal")


class WorkflowStateOwnershipTests(WorkflowTestCase):
    async def test_explicit_fields_share_one_host_and_state_per_task(self):
        labels = ["姓名", "部门", "工号"]
        run = self.runner(plan(*(item(label=label, properties=["required"], configuration_complete=True,
            confirmed=[{"property": "required", "value": True}]) for label in labels)), [])
        state_copies = 0

        def copy(value):
            nonlocal state_copies
            if isinstance(value, dict) and value.get("version") == workflow._VERSION:
                state_copies += 1
            return deepcopy(value)

        with patch.object(workflow, "normalize_host_context", wraps=workflow.normalize_host_context) as resolve, \
             patch.object(proposal, "normalize_host_context", wraps=proposal.normalize_host_context) as resolve_again, \
             patch.object(workflow, "deepcopy", copy), \
             patch.object(workflow, "_work_summary", wraps=workflow._work_summary) as summary, \
             patch.object(workflow, "compile_form_proposal", wraps=workflow.compile_form_proposal) as compile_ir, \
             patch.object(run.step.checkpoint_store, "save", wraps=run.step.checkpoint_store.save) as save:
            for key in run.keys:
                result = await self.run_step(run, key)
                self.assertEqual(result["status"], "completed", result)
                if key == workflow.PROCESS_STEP:
                    self.assertEqual(result["summary"], "已整理“工号”字段配置；尚未创建。")

        output = result["output"]["form_proposal"]
        self.assertEqual(output["status"], "ready", output)
        self.assertEqual([a["payload"]["props"]["label"] for a in output["actions"]], labels)
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(len(run.delivered), 1)
        # Preflight, generation and acceptance per field, then batch assembly. Planning also needs a host.
        tasks = 2 + 2 * len(labels)
        self.assertEqual(resolve.call_count + resolve_again.call_count, tasks + 1)
        self.assertEqual(state_copies, tasks)
        summary.assert_called_once()
        self.assertEqual(compile_ir.call_count, len(labels) + 1)
        self.assertEqual(save.await_count, tasks + 2)

    async def test_model_compiler_retries_do_not_share_pending_or_frozen_values(self):
        attempts = []

        def retry(request):
            first = request["compiler"](creation(required=True), None)
            self.assertEqual(first["status"], "completed", first)
            state = first["output"]
            state["items"][0]["label"] = "弃用的候选"
            attempts.append(state)
            return creation(required=False)

        result, run = await self.run_workflow(plan(item(properties=["required"])), [retry])
        self.assertEqual(result["status"], "completed", result)
        output = result["output"]["form_proposal"]
        self.assertEqual(output["status"], "ready", output)
        action, = output["actions"]
        self.assertEqual(action["payload"]["props"]["label"], "姓名")
        self.assertIs(action["payload"]["props"]["required"], False)
        self.assertIs(attempts[0]["pending"]["entries"][0]["slots"]["required"], True)
        self.assertEqual(len(run.delivered), 1)

    def test_model_views_menu_and_compilation_leave_task_host_unchanged(self):
        run = self.runner(plan(item()), [])
        original = deepcopy(run.step.context)
        host = workflow._task_host(run.step)
        before = deepcopy(host)
        with patch.object(proposal, "normalize_host_context", wraps=proposal.normalize_host_context) as normalize:
            planning = workflow.requirement_context(host)
            planning["supportedActions"].clear()
            planning["nodes"][0]["policy"].clear()
            visible = workflow.model_host_context(host, {"components": ["Input"], "node_ids": ["existing"]})
            visible["target"].clear()
            visible["currentSchema"]["fields"][0]["props"].clear()
            visible["capabilities"]["components"]["Input"]["create"]["writableProps"].clear()
            menu, _ = workflow._menu(item(), [], host, 0)
            field = next(entry for entry in menu if entry["capability"] == "form.field.define")
            field["slots_schema"]["properties"].clear()
            output = workflow.compile_form_proposal(field_ir(), host)["output"]["form_proposal"]
            self.assertEqual(output["status"], "ready", output)
            output["actions"][0]["payload"]["props"].clear()
            normalize.assert_not_called()
        self.assertEqual(host, before)
        self.assertEqual(run.step.context, original)

    async def test_ten_fields_only_serialize_full_state_at_pipeline_and_store_seams(self):
        run = self.runner(plan(*(item(label=f"字段{i}") for i in range(10))),
            [creation(label=f"字段{i}") for i in range(10)])
        counts = Counter()
        original_budget, original_json = workflow._budget, workflow._json

        def budget(value):
            if isinstance(value, dict):
                counts[value.get("version")] += 1
            return original_budget(value)

        def json_copy(value):
            self.assertFalse(isinstance(value, dict) and value.get("version") == "component-work.v3")
            return original_json(value)

        with patch.object(workflow, "_budget", budget), patch.object(workflow, "_json", json_copy), \
             patch.object(workflow, "compile_form_proposal", wraps=workflow.compile_form_proposal) as compile_ir, \
             patch.object(checkpoints, "deepcopy", wraps=deepcopy) as checkpoint_copy:
            result = await self.finish(run)

        output = result["output"]["form_proposal"]
        self.assertEqual(output["status"], "ready", result)
        self.assertEqual(len(output["actions"]), 10)
        self.assertEqual(len(run.calls), 11)
        self.assertEqual(compile_ir.call_count, 11)
        self.assertEqual(counts["component-work.v3"], 5)
        self.assertEqual(counts["serial-work.v1"], 24)
        checkpoint_copy.assert_not_called()
        self.assertEqual(len(run.delivered), 1)

    async def test_create_task_requests_partial_field_menu_without_relaxing_the_full_menu(self):
        run = self.runner(plan(item()), [creation()])
        with patch.object(workflow, "proposal_capabilities", wraps=workflow.proposal_capabilities) as menus:
            result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        create_calls = [call for call in menus.call_args_list
                        if "form.field.define" in call.kwargs.get("only", set())]
        self.assertTrue(create_calls)
        self.assertTrue(all(call.kwargs.get("partial_fields") is True for call in create_calls))
        generated = next(call for call in run.calls
                         if any(entry["capability"] == "form.field.define"
                                for entry in call["allowed_capabilities"]))
        field = next(entry["slots_schema"] for entry in generated["allowed_capabilities"]
                     if entry["capability"] == "form.field.define")
        self.assertNotIn("oneOf", field)
        self.assertEqual(field["required"], [])
        self.assertNotIn("client_ref", field["properties"])
        full = workflow.proposal_capabilities(workflow.normalize_host_context(run.step),
            components=["Input"], only={"form.field.define"})
        self.assertIn("oneOf", full[0]["slots_schema"])
        self.assertTrue(full[0]["slots_schema"]["required"])

    async def test_pipeline_inputs_and_stored_states_remain_detached_from_later_tasks(self):
        run = self.runner(plan(item(), item(label="电话")), [creation(), creation(label="电话")])
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "completed", result)
        original = run.step.inputs
        before = deepcopy(original)
        stored = []
        save = run.step.checkpoint_store.save

        async def record(**kwargs):
            stored.append((kwargs["output"], deepcopy(kwargs["output"])))
            return await save(**kwargs)

        run.step.checkpoint_store.save = record
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(original, before)
        self.assertIs(type(result["output"]), dict)
        self.assertEqual(stored[0][0]["state"], before)
        self.assertTrue(all(saved == expected for saved, expected in stored))
        result["output"]["items"][0]["field"]["label"] = "外部修改"
        self.assertTrue(all(saved == expected for saved, expected in stored))

    async def test_wait_and_resume_preserve_task_baseline_and_completed_model_work(self):
        class Waiting(Exception):
            pass

        run = self.runner(plan(item(), item(label="性别", component="SelectSingle")),
            [creation(), creation(label="性别", component="SelectSingle")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original, before = run.step.inputs, deepcopy(run.step.inputs)
        prompts = []

        async def wait(**kwargs):
            prompts.append(deepcopy(kwargs))
            raise Waiting()

        run.step.clarification.request.side_effect = wait
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(original, before)
        self.assertEqual(len(run.calls), 3)
        run.step.resume_metadata = {"clarification_key": prompts[-1]["key"]}

        async def answer(**kwargs):
            self.assertEqual(kwargs, prompts[-1])
            return {"kind": "text", "text": "男、女"}

        run.step.clarification.request.side_effect = answer
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(original, before)
        self.assertEqual(len(run.calls), 3)
        for key in run.keys[2:]:
            result = await self.run_step(run, key)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 2)

    async def test_oversized_and_nonfinite_pipeline_states_stop_before_generation_or_save(self):
        for invalid in (float("nan"), "x" * (4 * 1024 * 1024)):
            with self.subTest(nonfinite=isinstance(invalid, float)):
                run = self.runner(plan(item()), [creation()])
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                run.step.inputs["invalid"] = invalid
                with patch.object(run.step.checkpoint_store, "save", wraps=run.step.checkpoint_store.save) as save:
                    result = await self.run_step(run, workflow.PROCESS_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertTrue(result["abort_run"])
                save.assert_not_called()
                self.assertEqual(len(run.calls), 1)
                self.assertFalse(run.delivered)

    async def test_task_local_state_still_checks_full_budget_before_persisting(self):
        for invalid in (float("nan"), "x" * (4 * 1024 * 1024)):
            with self.subTest(nonfinite=isinstance(invalid, float)):
                run = self.runner(plan(item()), [creation()])
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                original, before = run.step.inputs, deepcopy(run.step.inputs)

                async def oversized(context):
                    data, _ = workflow._checkpoint(context, resolve=False)
                    data["invalid"] = invalid
                    return workflow._completed(data)

                with patch.object(workflow, "_preflight", oversized), patch.object(
                        run.step.checkpoint_store, "save", wraps=run.step.checkpoint_store.save) as save:
                    result = await self.run_step(run, workflow.PROCESS_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertTrue(result["abort_run"])
                self.assertEqual(save.await_count, 1)
                self.assertEqual(original, before)
                self.assertEqual(len(run.calls), 1)
                self.assertFalse(run.delivered)

    async def test_failed_task_cannot_mutate_prior_pipeline_state(self):
        run = self.runner(plan(item()), [creation(label="不属于当前任务")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original, before = run.step.inputs, deepcopy(run.step.inputs)
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(original, before)
        self.assertFalse(run.delivered)
