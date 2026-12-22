"""Registered generation uses one independent full snapshot per run."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

from workflow_fixtures import WorkflowTestCase, creation, item, plan, workflow
from test_capability_profile import host


class HostContextBoundaryTests(WorkflowTestCase):
    async def test_callback_context_cannot_replace_handler_snapshot(self):
        for callback in (None, {}, {"currentSchema": {"fields": []}}, SimpleNamespace(context={})):
            with self.subTest(callback=type(callback).__name__):
                run = self.runner(plan(item()), [creation(required=False)])
                before = deepcopy(run.step.context)
                generate = run.step.native_capability.generate.side_effect
                async def native(**kwargs):
                    compiler = kwargs["compiler"]
                    kwargs["compiler"] = lambda ir, context: compiler(ir_payload=ir, context=callback)
                    return await generate(**kwargs)
                run.step.native_capability.generate.side_effect = native
                result = await self.finish(run)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", result)
                self.assertEqual(proposal["target"]["baseRevision"], before["target"]["revision"])
                self.assertEqual(run.step.context, before)

    async def test_visible_snapshot_mutation_does_not_change_compilation(self):
        def response(request):
            request["input_data"]["host_context"]["target"].clear()
            request["input_data"]["host_context"]["currentSchema"].clear()
            return creation(required=False)
        context = host()
        before = deepcopy(context)
        result, _ = await self.run_workflow(plan(item()), [response], context=context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(context, before)

    async def test_live_snapshot_mutation_aborts_without_confirmation(self):
        run = self.runner(plan(item()), [creation(required=False)])
        def response(request):
            run.step.context["target"]["revision"] = "changed"
            return creation(required=False)
        responses = iter([response])
        generate = run.step.native_capability.generate.side_effect
        async def native(**kwargs):
            if kwargs["allowed_capabilities"][0]["capability"] != "form.work.plan":
                return kwargs["compiler"](next(responses)(kwargs), None)
            return await generate(**kwargs)
        run.step.native_capability.generate.side_effect = native
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)

    async def test_concurrent_runs_keep_independent_identity_and_revision(self):
        runs = []
        for number in (1, 2):
            context = host()
            context["requestId"] = f"request-{number}"
            context["target"] = {"schemaId": f"form-{number}", "revision": f"revision-{number}"}
            runs.append(self.runner(plan(item()), [creation(required=False)], context=context))
        results = await asyncio.gather(*(self.finish(run) for run in runs))
        for number, result in enumerate(results, 1):
            proposal = result["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "ready", result)
            self.assertEqual(proposal["requestId"], f"request-{number}")
            self.assertEqual(proposal["target"], {"schemaId": f"form-{number}", "baseRevision": f"revision-{number}"})

    async def test_missing_handler_snapshot_cannot_borrow_valid_callback(self):
        run = self.runner(plan(item()), [creation(required=False)])
        run.step.context = {}
        result = await self.finish(run)
        self.assertNotEqual(result.get("output", {}).get("form_proposal", {}).get("status"), "ready", result)
        self.assertNotIn("actions", result.get("output", {}).get("form_proposal", {}))
