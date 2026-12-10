"""Trace the real two-stage entry without exposing model or host content."""
import asyncio
from copy import deepcopy
import json
import logging
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from uuid import UUID

import test_compact_context as fixtures
from test_compact_context import compact_host, property_ir


class GenerationTraceTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.RealDemandPipelineTests.setUpClass.__func__(cls)
        import importlib
        cls.trace = importlib.import_module(cls.agent.__package__ + ".form_generation.generation_trace")

    def context(self, generate=None):
        async def default_generate(**kwargs):
            ir = {"capability": "form.requirements.analyze", "slots": {
                "components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}],
                "node_ids": ["n1"],
            }} if kwargs["output_type"] == "internal" else property_ir()
            return kwargs["compiler"](ir, None)

        return SimpleNamespace(
            run_id="11111111-2222-4333-8444-555555555555", inputs="修改私密业务字段标题",
            context=compact_host(), native_capability=SimpleNamespace(
                generate=AsyncMock(side_effect=generate or default_generate)), event_publisher=AsyncMock())

    def records(self, result):
        return [d for d in result["diagnostics"] if d.get("code") == "FORM_GENERATION_TRACE"]

    async def test_two_stage_entry_logs_native_and_compiler_boundaries_without_content(self):
        context = self.context()
        context.context["request_token"] = "private-token"
        original_host = deepcopy(context.context)
        with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
            analysis = await self.agent.analyze_form_requirement(context)
            context.inputs = analysis["output"]
            prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["output"]["proposal"]["status"], "ready", prepared)
        self.assertEqual(context.context, original_host)
        all_records = []
        for result, step in ((analysis, self.agent.ANALYZE_STEP), (prepared, self.agent.PREPARE_STEP)):
            records = self.records(result)
            all_records.extend(records)
            self.assertEqual([(r["stage"], r["phase"]) for r in records], [
                ("step", "started"), ("native_generate", "started"), ("compiler", "started"),
                ("compiler", "completed"), ("native_generate", "completed"), ("step", "completed")])
            self.assertEqual({r["step"] for r in records}, {step})
            self.assertEqual(records[-1]["nativeCalls"], 1)
            self.assertEqual(records[-1]["compilerCalls"], 1)
            self.assertEqual([r["sequence"] for r in records], list(range(1, 7)))
            self.assertEqual(records[2]["call"], records[1]["call"])
            self.assertGreaterEqual(records[3]["durationMs"], 0)
            UUID(records[0]["traceId"])
            self.assertEqual(records[0]["runId"], context.run_id)
        self.assertNotEqual(all_records[0]["traceId"], all_records[-1]["traceId"])
        self.assertEqual(len(logs.records), len(all_records))
        serialized = json.dumps(all_records, ensure_ascii=False) + "\n".join(logs.output)
        for forbidden in ("private-token", "修改私密业务字段标题", "学生姓名", "currentSchema", "capabilities",
                          "requirement_scope", "reasoning_content", "plan_items", "n1"):
            self.assertNotIn(forbidden, serialized)
        context.event_publisher.assert_not_awaited()
        await self.agent.generate_confirmed_proposal(SimpleNamespace(
            inputs=prepared["output"], context=context.context, event_publisher=context.event_publisher))
        context.event_publisher.assert_awaited_once()
        self.assertEqual(context.event_publisher.await_args.args[0], "form.proposal.completed")
        self.assertNotIn("FORM_GENERATION_TRACE", json.dumps(context.event_publisher.await_args.args[1]))

    async def test_confirmed_analysis_and_revalidation_have_separate_traces(self):
        context = self.context()
        context.inputs = {"original_input": "修改姓名", "answer": {"text": "改为学生姓名"},
                          "proposal": {"status": "needs_clarification"}}
        with self.assertLogs(self.trace.LOGGER, level="INFO"):
            analyzed = await self.agent.analyze_confirmed_requirement(context)
            context.inputs = analyzed["output"]
            validated = await self.agent.prepare_confirmed_requirement(context)
        for result, step in ((analyzed, self.agent.CONFIRMED_ANALYZE_STEP), (validated, self.agent.VALIDATE_STEP)):
            records = self.records(result)
            self.assertEqual({record["step"] for record in records}, {step})
            self.assertEqual(records[-1]["nativeCalls"], 1)
            self.assertEqual(records[-1]["compilerCalls"], 1)
        self.assertNotEqual(self.records(analyzed)[0]["traceId"], self.records(validated)[0]["traceId"])
        self.assertEqual(validated["output"]["proposal"]["status"], "ready")
        output_trace = [d for d in validated["output"]["diagnostics"] if d.get("code") == "FORM_GENERATION_TRACE"]
        self.assertEqual(output_trace, self.records(validated))
        self.assertEqual([d["stage"] for d in validated["output"]["diagnostics"]
                          if d.get("code") == "FORM_HOST_CONTEXT_TRACE"], ["handler", "compiler"])
        context.event_publisher.assert_not_awaited()

    async def test_passthrough_output_keeps_prior_diagnostics_without_mutation(self):
        context = self.context()
        context.inputs = {"original_input": "已有草稿", "proposal": {"status": "ready"},
                          "diagnostics": [{"code": "PRIOR_DIAGNOSTIC"}]}
        original = deepcopy(context.inputs)
        result = await self.agent.analyze_confirmed_requirement(context)
        self.assertEqual(context.inputs, original)
        self.assertEqual(result["output"]["diagnostics"][0], {"code": "PRIOR_DIAGNOSTIC"})
        self.assertEqual(self.records(result)[-1]["nativeCalls"], 0)
        context.native_capability.generate.assert_not_awaited()

    async def test_cancelled_generation_logs_terminal_boundaries_and_propagates(self):
        entered = asyncio.Event()
        async def generate(**kwargs):
            entered.set()
            await asyncio.Future()
        context = self.context(generate)
        with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
            task = asyncio.create_task(self.agent.analyze_form_requirement(context))
            await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
        self.assertEqual([(r["stage"], r["phase"]) for r in records], [
            ("step", "started"), ("native_generate", "started"),
            ("native_generate", "cancelled"), ("step", "cancelled")])
        self.assertEqual(records[-1]["compilerCalls"], 0)
        context.event_publisher.assert_not_awaited()

    async def test_compiler_failure_is_distinct_from_native_exception_and_never_logs_message(self):
        async def generate(**kwargs):
            return kwargs["compiler"](property_ir(), None)
        context = self.context(generate)
        with patch.object(self.agent, "compile_platform_proposal", side_effect=ValueError("secret compiler details")):
            with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
                with self.assertRaisesRegex(ValueError, "secret compiler details"):
                    await self.agent.generate_form_proposal(context, requirement_scope={
                        "components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}],
                        "node_ids": ["n1"]})
        text = "\n".join(logs.output)
        self.assertNotIn("secret compiler details", text)
        records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
        self.assertEqual([(r["stage"], r["phase"]) for r in records[-3:]], [
            ("compiler", "failed"), ("native_generate", "failed"), ("step", "failed")])

    async def test_retry_call_and_reanalysis_reason_are_visible(self):
        calls = 0
        async def generate(**kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                return kwargs["compiler"](property_ir(), None)
            ir = {"capability": "form.requirements.analyze", "slots": {
                "components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}],
                "node_ids": ["n1"], "knowledge_only": False,
            }} if kwargs["output_type"] == "internal" else property_ir()
            return kwargs["compiler"](ir, None)
        context = self.context(generate)
        scope = {"components": ["Input"], "properties": [], "node_ids": ["n1"], "knowledge_only": True}
        with self.assertLogs(self.trace.LOGGER, level="INFO"):
            result = await self.agent.generate_form_proposal(context, publish=False, requirement_scope=scope)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        records = self.records(result)
        self.assertEqual(calls, 3)
        self.assertEqual(records[-1]["nativeCalls"], 3)
        self.assertEqual(records[-1]["compilerCalls"], 3)
        retries = [r for r in records if r["stage"] == "retry"]
        self.assertEqual([r["reason"] for r in retries], ["knowledge_scope_mismatch"])
        self.assertEqual([r["purpose"] for r in records
                          if r["stage"] == "native_generate" and r["phase"] == "started"],
                         ["proposal_generation", "requirement_analysis", "proposal_generation"])
        failures = [r for r in records if r["stage"] == "compiler" and r["phase"] == "returned"]
        self.assertEqual(failures[0]["resultStatus"], "failed")
        self.assertEqual(failures[0]["reason"], "requirement_scope_mismatch")

    async def test_native_start_is_logged_before_return_or_compiler_callback(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def generate(**kwargs):
            entered.set()
            await release.wait()
            return {"status": "failed", "summary": "private model output", "error_code": "private error"}
        context = self.context(generate)
        with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
            task = asyncio.create_task(self.agent.analyze_form_requirement(context))
            try:
                await entered.wait()
                records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
                self.assertEqual([(r["stage"], r["phase"]) for r in records], [
                    ("step", "started"), ("native_generate", "started")])
                self.assertEqual(records[-1]["sdkRepairVisibility"], "opaque")
            finally:
                release.set()
                result = await task
        records = self.records(result)
        self.assertEqual(records[-1]["compilerCalls"], 0)
        self.assertEqual(records[-1]["nativeCalls"], 1)
        self.assertEqual(records[-2]["phase"], "returned")
        self.assertNotIn("private", json.dumps(records) + "\n".join(logs.output))
        context.event_publisher.assert_not_awaited()

    async def test_native_exception_preserves_identity_and_does_not_log_message(self):
        error = RuntimeError("private provider payload")
        async def generate(**kwargs):
            raise error
        with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
            with self.assertRaises(RuntimeError) as raised:
                await self.agent.analyze_form_requirement(self.context(generate))
        self.assertIs(raised.exception, error)
        self.assertNotIn("private provider payload", "\n".join(logs.output))
        records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
        self.assertEqual([(r["stage"], r["phase"]) for r in records[-2:]], [
            ("native_generate", "failed"), ("step", "failed")])
        self.assertIsNone(self.trace.ACTIVE_TRACE.get())

    async def test_multiple_compiler_callbacks_are_not_counted_as_model_calls(self):
        observations = []
        original = self.agent.compile_platform_proposal
        def compile_proposal(*args, **kwargs):
            observations.append(len(logs.records))
            latest = json.loads(logs.records[-1].getMessage().split(" ", 1)[1])
            self.assertEqual((latest["stage"], latest["phase"]), ("compiler", "started"))
            return original(*args, **kwargs)
        async def generate(**kwargs):
            kwargs["compiler"](property_ir("placeholder", "private placeholder"), None)
            return kwargs["compiler"](property_ir(), None)
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}],
                 "node_ids": ["n1"]}
        with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
            with patch.object(self.agent, "compile_platform_proposal", side_effect=compile_proposal):
                result = await self.agent.generate_form_proposal(self.context(generate), publish=False,
                                                                 requirement_scope=scope)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        records = self.records(result)
        self.assertEqual(records[-1]["nativeCalls"], 1)
        self.assertEqual(records[-1]["compilerCalls"], 2)
        callbacks = [r for r in records if r["stage"] == "compiler" and r["phase"] == "started"]
        self.assertEqual([(r["call"], r["callback"]) for r in callbacks], [(1, 1), (1, 2)])
        self.assertEqual(len(observations), 1)
        self.assertNotIn("private placeholder", "\n".join(logs.output))

    async def test_guidance_repair_records_reason_and_keeps_all_agent_calls(self):
        context = self.context()
        proposal = {"status": "needs_clarification", "clarificationKind": "field_addition"}
        results = iter([
            {"status": "completed", "output": {"form_proposal": proposal}},
            {"status": "completed", "output": {"form_proposal": {"status": "unsupported"}}},
        ])
        async def generate(**kwargs):
            if kwargs["output_type"] == "internal":
                return {"status": "completed", "output": {"requirement_scope": {
                    "components": ["Input"], "properties": [], "node_ids": ["n1"]}}}
            return next(results)
        context.native_capability.generate.side_effect = generate
        with self.assertLogs(self.trace.LOGGER, level="INFO"):
            result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["output"]["proposal"]["status"], "unsupported")
        records = self.records(result)
        self.assertEqual(records[-1]["nativeCalls"], 4)
        self.assertEqual(records[-1]["compilerCalls"], 0)
        self.assertEqual([r["reason"] for r in records if r["stage"] == "retry"],
                         ["field_guidance_structure_missing"])
        self.assertEqual([r["call"] for r in records if r["stage"] == "native_generate" and r["phase"] == "started"],
                         [1, 2, 3, 4])
        self.assertEqual(result["output"]["diagnostics"], result["diagnostics"])
        context.event_publisher.assert_not_awaited()

    async def test_record_cap_retains_terminal_counts_and_reports_truncation(self):
        async def generate(**kwargs):
            payload = {"capability": "form.requirements.analyze", "slots": {
                "components": ["Input"], "properties": [], "node_ids": ["n1"]}}
            for _ in range(80):
                result = kwargs["compiler"](payload, None)
            return result
        with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
            result = await self.agent.analyze_form_requirement(self.context(generate))
        records = self.records(result)
        self.assertEqual(len(records), self.trace.MAX_RECORDS)
        self.assertEqual(len(logs.records), self.trace.MAX_RECORDS)
        self.assertEqual((records[-1]["stage"], records[-1]["phase"]), ("step", "completed"))
        self.assertEqual(records[-1]["nativeCalls"], 1)
        self.assertEqual(records[-1]["compilerCalls"], 80)
        self.assertGreater(records[-1]["droppedRecords"], 0)

    async def test_monotonic_durations_cover_native_call_and_compiler_separately(self):
        clock = 10.0
        context = self.context()
        compiler = self.agent.compile_platform_proposal
        def timed_compiler(*args, **kwargs):
            nonlocal clock
            clock += 0.25
            return compiler(*args, **kwargs)
        async def generate(**kwargs):
            nonlocal clock
            clock += 2.0
            result = kwargs["compiler"](property_ir(), None)
            clock += 0.5
            return result
        context.native_capability.generate.side_effect = generate
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}],
                 "node_ids": ["n1"]}
        with patch.object(self.trace, "perf_counter", side_effect=lambda: clock):
            with patch.object(self.agent, "compile_platform_proposal", side_effect=timed_compiler):
                result = await self.agent.generate_form_proposal(context, publish=False, requirement_scope=scope)
        records = self.records(result)
        self.assertEqual([r["durationMs"] for r in records if r["phase"] == "completed" and "durationMs" in r],
                         [250.0, 2750.0])
        self.assertEqual(records[-1]["elapsedMs"], 2750.0)

    async def test_cancelled_compiler_propagates_and_resets_trace(self):
        error = asyncio.CancelledError("private cancel message")
        async def generate(**kwargs):
            return kwargs["compiler"](property_ir(), None)
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}],
                 "node_ids": ["n1"]}
        with patch.object(self.agent, "compile_platform_proposal", side_effect=error):
            with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
                with self.assertRaises(asyncio.CancelledError) as raised:
                    await self.agent.generate_form_proposal(self.context(generate), publish=False,
                                                            requirement_scope=scope)
        self.assertIs(raised.exception, error)
        records = [json.loads(r.getMessage().split(" ", 1)[1]) for r in logs.records]
        self.assertEqual([(r["stage"], r["phase"]) for r in records[-3:]], [
            ("compiler", "cancelled"), ("native_generate", "cancelled"), ("step", "cancelled")])
        self.assertNotIn("private cancel message", "\n".join(logs.output))
        self.assertIsNone(self.trace.ACTIVE_TRACE.get())

    async def test_untrusted_identity_and_status_cannot_enter_logs(self):
        context = self.context()
        context.run_id = "private run metadata"
        context.native_capability.generate.side_effect = None
        context.native_capability.generate.return_value = {"status": "private status", "error_code": "private error"}
        root = logging.getLogger()
        original_root = (root.level, root.handlers[:])
        with self.assertLogs(self.trace.LOGGER, level="INFO") as logs:
            result = await self.agent.analyze_form_requirement(context)
        records = self.records(result)
        self.assertNotIn("private", json.dumps(records) + "\n".join(logs.output))
        self.assertTrue(all("runId" not in r for r in records))
        self.assertEqual(records[-1]["resultStatus"], "unknown")
        self.assertEqual((root.level, root.handlers), original_root)
        allowed = {"code", "traceId", "step", "sequence", "stage", "phase", "elapsedMs", "purpose", "call",
                   "callback", "sdkRepairVisibility", "durationMs", "resultStatus", "reason", "nativeCalls",
                   "compilerCalls", "droppedRecords", "runId", "generationProfile", "requestBytes"}
        self.assertTrue(all(set(record) <= allowed for record in records))
        self.assertTrue(all(isinstance(record["requestBytes"], int) and record["requestBytes"] > 0
                            for record in records if "requestBytes" in record))

    async def test_logging_sink_failure_cannot_change_result_or_business_events(self):
        context = self.context()
        with patch.object(self.trace.LOGGER, "info", side_effect=RuntimeError("sink unavailable")):
            result = await self.agent.analyze_form_requirement(context)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(self.records(result)), 6)
        context.event_publisher.assert_not_awaited()

    async def test_concurrent_steps_do_not_share_counters_or_trace_ids(self):
        contexts = [self.context(), self.context()]
        with self.assertLogs(self.trace.LOGGER, level="INFO"):
            results = await asyncio.gather(*(self.agent.analyze_form_requirement(c) for c in contexts))
        first, second = [self.records(result) for result in results]
        self.assertNotEqual(first[0]["traceId"], second[0]["traceId"])
        self.assertEqual([first[-1]["nativeCalls"], second[-1]["nativeCalls"]], [1, 1])
        self.assertIsNone(self.trace.ACTIVE_TRACE.get())


if __name__ == "__main__":
    unittest.main()
