"""Trace current native calls without exposing model or host content."""
import asyncio
from copy import deepcopy
import json
import logging
import unittest
from unittest.mock import AsyncMock, patch
from uuid import UUID

from compiler_package import load_compiler_module
from workflow_fixtures import WorkflowTestCase, creation, item, native_context, plan, workflow

trace = load_compiler_module("generation_trace")


class GenerationTraceTests(WorkflowTestCase):
    def records(self, result):
        return [d for d in result["diagnostics"] if d.get("code") == "FORM_GENERATION_TRACE"]

    async def invoke(self, generate, compiler=None):
        step = native_context(generate)
        @trace.traced_step("form_work_plan")
        async def handler(context):
            return await trace.traced_generate(context, purpose="component_planning",
                compiler=compiler or (lambda ir, context: {"status": "completed", "output": ir}),
                input_data={"user_input": "private business value"})
        return await handler(step)

    async def test_registered_plan_and_process_have_independent_content_free_traces(self):
        run = self.runner(plan(item()), [creation(required=False)])
        run.step.run_id = "11111111-2222-4333-8444-555555555555"
        run.step.context["request_token"] = "private-token"
        before = deepcopy(run.step.context)
        with self.assertLogs(trace.LOGGER, level="INFO") as logs:
            results = [await self.run_step(run, key) for key in (workflow.WORK_PLAN_STEP, workflow.PROCESS_STEP)]
        first, second = [self.records(result) for result in results]
        self.assertNotEqual(first[0]["traceId"], second[0]["traceId"])
        for records, step in zip((first, second), (workflow.WORK_PLAN_STEP, workflow.PROCESS_STEP)):
            self.assertEqual([(r["stage"], r["phase"]) for r in records], [
                ("step", "started"), ("native_generate", "started"), ("compiler", "started"),
                ("compiler", "completed"), ("native_generate", "completed"), ("step", "completed")])
            self.assertEqual({r["step"] for r in records}, {step})
            self.assertEqual((records[-1]["nativeCalls"], records[-1]["compilerCalls"]), (1, 1))
            UUID(records[0]["traceId"])
            self.assertEqual(records[0]["runId"], run.step.run_id)
            self.assertEqual([r["sequence"] for r in records], list(range(1, 7)))
        serialized = json.dumps(first + second, ensure_ascii=False) + "\n".join(logs.output)
        for value in ("private-token", "姓名", "currentSchema", "capabilities", "plan_items"):
            self.assertNotIn(value, serialized)
        self.assertEqual(run.step.context, before)
        run.step.event_publisher.assert_not_awaited()

    async def test_cancelled_generation_logs_terminal_boundaries_and_propagates(self):
        entered = asyncio.Event()
        async def generate(**kwargs):
            entered.set()
            await asyncio.Future()
        with self.assertLogs(trace.LOGGER, level="INFO") as logs:
            task = asyncio.create_task(self.invoke(generate))
            await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
        self.assertEqual([(r["stage"], r["phase"]) for r in records], [
            ("step", "started"), ("native_generate", "started"),
            ("native_generate", "cancelled"), ("step", "cancelled")])
        self.assertIsNone(trace.ACTIVE_TRACE.get())

    async def test_compiler_failure_is_distinct_and_never_logs_message(self):
        def compiler(*args):
            raise ValueError("private compiler details")
        async def generate(**kwargs):
            return kwargs["compiler"]({}, None)
        with self.assertLogs(trace.LOGGER, level="INFO") as logs:
            with self.assertRaisesRegex(ValueError, "private compiler details"):
                await self.invoke(generate, compiler)
        records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
        self.assertEqual([(r["stage"], r["phase"]) for r in records[-3:]], [
            ("compiler", "failed"), ("native_generate", "failed"), ("step", "failed")])
        self.assertNotIn("private compiler details", "\n".join(logs.output))

    async def test_native_start_is_logged_before_return_or_compiler_callback(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def generate(**kwargs):
            entered.set()
            await release.wait()
            return {"status": "failed", "summary": "private model output"}
        with self.assertLogs(trace.LOGGER, level="INFO") as logs:
            task = asyncio.create_task(self.invoke(generate))
            try:
                await entered.wait()
                records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
                self.assertEqual([(r["stage"], r["phase"]) for r in records],
                                 [("step", "started"), ("native_generate", "started")])
                self.assertEqual(records[-1]["sdkRepairVisibility"], "opaque")
            finally:
                release.set()
                result = await task
        self.assertEqual(self.records(result)[-1]["compilerCalls"], 0)
        self.assertNotIn("private model output", "\n".join(logs.output))

    async def test_native_exception_preserves_identity_and_resets_trace(self):
        error = RuntimeError("private provider payload")
        async def generate(**kwargs):
            raise error
        with self.assertLogs(trace.LOGGER, level="INFO") as logs:
            with self.assertRaises(RuntimeError) as raised:
                await self.invoke(generate)
        self.assertIs(raised.exception, error)
        self.assertNotIn(str(error), "\n".join(logs.output))
        self.assertIsNone(trace.ACTIVE_TRACE.get())

    async def test_multiple_compiler_callbacks_count_only_one_native_call(self):
        async def generate(**kwargs):
            kwargs["compiler"]({"private": 1}, None)
            return kwargs["compiler"]({}, None)
        result = await self.invoke(generate)
        records = self.records(result)
        self.assertEqual((records[-1]["nativeCalls"], records[-1]["compilerCalls"]), (1, 2))
        self.assertEqual([(r["call"], r["callback"]) for r in records
                          if r["stage"] == "compiler" and r["phase"] == "started"], [(1, 1), (1, 2)])

    async def test_record_cap_keeps_terminal_counts(self):
        async def generate(**kwargs):
            for _ in range(80):
                result = kwargs["compiler"]({}, None)
            return result
        result = await self.invoke(generate)
        records = self.records(result)
        self.assertEqual(len(records), trace.MAX_RECORDS)
        self.assertEqual((records[-1]["stage"], records[-1]["phase"]), ("step", "completed"))
        self.assertEqual(records[-1]["compilerCalls"], 80)
        self.assertGreater(records[-1]["droppedRecords"], 0)

    async def test_monotonic_durations_cover_native_and_compiler(self):
        clock = 10.0
        def compiler(ir, context):
            nonlocal clock
            clock += 0.25
            return {"status": "completed", "output": ir}
        async def generate(**kwargs):
            nonlocal clock
            clock += 2
            result = kwargs["compiler"]({}, None)
            clock += 0.5
            return result
        with patch.object(trace, "perf_counter", side_effect=lambda: clock):
            result = await self.invoke(generate, compiler)
        records = self.records(result)
        self.assertEqual([r["durationMs"] for r in records if r["phase"] == "completed" and "durationMs" in r],
                         [250.0, 2750.0])
        self.assertEqual(records[-1]["elapsedMs"], 2750.0)

    async def test_untrusted_identity_and_status_do_not_enter_logs(self):
        step = native_context(lambda **kwargs: None, run_id="private run metadata")
        step.native_capability.generate = AsyncMock(return_value={"status": "private status"})
        @trace.traced_step("form_work_plan")
        async def handler(context):
            return await trace.traced_generate(context, purpose="component_planning", compiler=lambda a, b: a)
        root = logging.getLogger()
        original = (root.level, root.handlers[:])
        with self.assertLogs(trace.LOGGER, level="INFO") as logs:
            result = await handler(step)
        self.assertNotIn("private", json.dumps(self.records(result)) + "\n".join(logs.output))
        self.assertTrue(all("runId" not in r for r in self.records(result)))
        self.assertEqual((root.level, root.handlers), original)

    async def test_logging_sink_failure_does_not_change_result(self):
        async def generate(**kwargs):
            return kwargs["compiler"]({}, None)
        with patch.object(trace.LOGGER, "info", side_effect=RuntimeError("sink unavailable")):
            result = await self.invoke(generate)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(self.records(result)), 6)

    async def test_concurrent_steps_have_independent_counters(self):
        async def generate(**kwargs):
            return kwargs["compiler"]({}, None)
        results = await asyncio.gather(self.invoke(generate), self.invoke(generate))
        first, second = [self.records(result) for result in results]
        self.assertNotEqual(first[0]["traceId"], second[0]["traceId"])
        self.assertEqual([first[-1]["nativeCalls"], second[-1]["nativeCalls"]], [1, 1])
        self.assertIsNone(trace.ACTIVE_TRACE.get())
