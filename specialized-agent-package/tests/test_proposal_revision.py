"""Pending proposal continuation uses real snapshots and the normal compiler."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from compiler_package import load_fixture_compiler_module
from test_form_field_list import blank_context, assert_non_executable
from test_existing_canvas import saved_context
from test_capability_profile import host as profile_host, property_ir, change
import test_compact_context

compiler = load_fixture_compiler_module("proposal")
requirements = load_fixture_compiler_module("requirements")
model_context = load_fixture_compiler_module("model_context")


def generate(context):
    mode = "replace_empty_form" if context["canvas"]["isBlank"] else "append"
    return compiler.compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": {
            "summary": "待确认字段", "result_kind": "form_fields", "mode": mode, "request_intent": "form_creation"}},
        {"capability": "form.field.define", "slots": {
            "client_ref": "expense-type", "component_name": "Input", "label": "报销类型",
            "name": "expense_type", "required": False}},
        {"capability": "form.field.define", "slots": {
            "client_ref": "expense-note", "component_name": "Input", "label": "备注",
            "name": "expense_note", "required": False}},
    ]}, SimpleNamespace(context=context))["output"]["form_proposal"]


def revision_ir(proposal, updates=None, removed=None, additions=()):
    return {"plan_items": [
        {"capability": "proposal.begin", "slots": {
            "summary": "调整待确认方案", "result_kind": "form_changes", "mode": "append",
            "request_intent": "field_change", "draft_revision": {
                "proposal_id": proposal["proposalId"], "updates": updates or [],
                "remove_action_ids": removed or []}}},
        *deepcopy(additions),
    ]}


class ProposalRevisionTests(unittest.TestCase):
    def prepare(self, existing=False):
        host = saved_context() if existing else blank_context()
        proposal = generate(host)
        self.assertEqual(proposal["status"], "ready", proposal)
        host["proposalDraft"] = deepcopy(proposal)
        host["requestId"] = "follow-up"
        return host, proposal

    def compile(self, host, ir):
        return compiler.compile_form_proposal(ir, SimpleNamespace(context=host))["output"]["form_proposal"]

    def test_blank_and_existing_canvas_continue_without_applying(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                host, original = self.prepare(existing)
                before = deepcopy(host)
                payload = deepcopy(original["actions"][0]["payload"])
                payload["props"].update(label="类型", required=True)
                result = self.compile(host, revision_ir(original, [
                    {"action_id": original["actions"][0]["actionId"], "payload": payload}]))
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["baseProposalId"], original["proposalId"])
                self.assertNotEqual(result["proposalId"], original["proposalId"])
                self.assertEqual(result["mode"], original["mode"])
                self.assertEqual(result["contractVersion"], original["contractVersion"])
                self.assertEqual(result["actions"][0]["payload"], payload)
                self.assertEqual(result["actions"][1]["payload"], original["actions"][1]["payload"])
                self.assertEqual(host, before)
                self.assertNotIn("formCreationFingerprint", result)

    def test_user_edited_draft_is_the_working_baseline(self):
        host, original = self.prepare()
        host["proposalDraft"]["actions"][1]["payload"]["props"]["label"] = "费用说明"
        host["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
        result = self.compile(host, revision_ir(original))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][1]["payload"]["props"]["label"], "费用说明")
        self.assertFalse(result["actions"][1]["display"]["selectedByDefault"])

    def test_removing_draft_action_never_deletes_live_node(self):
        host, original = self.prepare(existing=True)
        result = self.compile(host, revision_ir(original, removed=[original["actions"][0]["actionId"]]))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(len(result["actions"]), 1)
        self.assertEqual(result["actions"][0]["action"], "form.add_component")
        self.assertEqual(result["actions"][0]["payload"]["target"], original["actions"][0]["payload"]["target"])

    def test_removing_all_suggestions_returns_no_change(self):
        host, original = self.prepare()
        result = self.compile(host, revision_ir(original, removed=[a["actionId"] for a in original["actions"]]))
        self.assertEqual(result["status"], "no_change", result)
        self.assertEqual(result["baseProposalId"], original["proposalId"])
        assert_non_executable(self, result)

    def test_new_suggestion_is_compiled_with_retained_batch(self):
        host, original = self.prepare()
        result = self.compile(host, revision_ir(original, additions=[
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "extra", "componentName": "Input", "props": {"label": "用途", "name": "purpose"},
                "target": {"kind": "root", "index": 2}}}}]))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(len(result["actions"]), 3)
        self.assertEqual(result["actions"][2]["payload"]["props"]["label"], "用途")

    def test_field_limit_is_checked_for_the_complete_retained_batch(self):
        host = blank_context()
        host["capabilities"]["fieldNameRules"]["maxFields"] = 2
        original = generate(host)
        self.assertEqual(original["status"], "ready", original)
        host["proposalDraft"] = deepcopy(original)
        self.assertEqual(self.compile(host, revision_ir(original))["status"], "ready")
        result = self.compile(host, revision_ir(original, additions=[
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "extra", "componentName": "Input", "props": {"label": "用途", "name": "purpose"},
                "target": {"kind": "root", "index": 2}}}}]))
        self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_FIELD_LIMIT")
        assert_non_executable(self, result)

    def test_stale_or_missing_material_is_non_executable(self):
        for change, code in [
            (lambda host: host.pop("proposalDraft"), "DRAFT_NOT_AVAILABLE"),
            (lambda host: host["target"].update(revision="changed"), "DRAFT_SNAPSHOT_CHANGED"),
            (lambda host: host["currentSchema"].update(title="未保存修改"), "DRAFT_SNAPSHOT_CHANGED"),
            (lambda host: host.update(proposal_id=host["proposalDraft"]["proposalId"]), "DRAFT_ALREADY_APPLIED"),
            (lambda host: host["proposalDraft"].pop("snapshotFingerprint"), "DRAFT_SNAPSHOT_CHANGED"),
        ]:
            host, original = self.prepare()
            change(host)
            result = self.compile(host, revision_ir(original))
            self.assertEqual(result["status"], "unsupported", result)
            self.assertEqual(result["diagnostics"][0]["code"], code)
            assert_non_executable(self, result)

    def test_invalid_edit_and_missing_dependency_are_non_executable(self):
        host, original = self.prepare()
        for updates, removed, code in [
            ([{"action_id": "unknown", "payload": {}}], [], "INVALID_DRAFT_EDIT"),
            ([{"action_id": original["actions"][0]["actionId"], "payload": {}}], [], "INVALID_DRAFT_EDIT"),
            ([], ["unknown"], "INVALID_DRAFT_EDIT"),
        ]:
            result = self.compile(host, revision_ir(original, updates, removed))
            self.assertEqual(result["diagnostics"][0]["code"], code)
            assert_non_executable(self, result)
        host["proposalDraft"]["actions"][1]["dependsOn"] = [original["actions"][0]["actionId"]]
        result = self.compile(host, revision_ir(original, removed=[original["actions"][0]["actionId"]]))
        self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_DEPENDENCY_REQUIRED")
        assert_non_executable(self, result)

    def test_marker_alias_and_conflict(self):
        host = blank_context()
        host["proposal_id"] = "applied-old"
        self.assertEqual(compiler.normalize_host_context(host)["proposalId"], "applied-old")
        host["proposalId"] = "different"
        result = generate(host)
        self.assertEqual(result["diagnostics"][0]["code"], "PROPOSAL_MARKER_CONFLICT")
        assert_non_executable(self, result)

    def test_existing_property_draft_keeps_real_before_and_other_actions(self):
        host = profile_host()
        original = self.compile(host, property_ir(change("label", "报销类型"), change("required", True)))
        self.assertEqual(original["status"], "ready", original)
        host["proposalDraft"] = deepcopy(original)
        host["requestId"] = "follow-up"
        payload = deepcopy(original["actions"][0]["payload"])
        payload["value"] = "类型"
        result = self.compile(host, revision_ir(original, [
            {"action_id": original["actions"][0]["actionId"], "payload": payload}]))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(len(result["actions"]), 2)
        self.assertEqual(result["actions"][0]["payload"]["value"], "类型")
        self.assertEqual(result["actions"][0]["preconditions"], original["actions"][0]["preconditions"])
        self.assertEqual(result["actions"][1]["payload"], original["actions"][1]["payload"])
        self.assertEqual(host["currentSchema"]["fields"][0]["props"]["label"], "原姓名")

    def test_forged_before_cannot_be_carried_forward(self):
        host = profile_host()
        original = self.compile(host, property_ir(change("label", "报销类型")))
        host["proposalDraft"] = deepcopy(original)
        host["proposalDraft"]["actions"][0]["preconditions"]["before"] = {"exists": True, "value": "伪造原值"}
        result = self.compile(host, revision_ir(original))
        self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_BEFORE_MISMATCH")
        assert_non_executable(self, result)

    def test_missing_core_field_information_cannot_return_ready(self):
        host, original = self.prepare()
        payload = deepcopy(original["actions"][0]["payload"])
        payload["props"].pop("label")
        result = self.compile(host, revision_ir(original, [
            {"action_id": original["actions"][0]["actionId"], "payload": payload}]))
        self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_FIELD_INCOMPLETE")
        assert_non_executable(self, result)

    def test_multiple_followups_use_the_selected_latest_draft(self):
        host, original = self.prepare(existing=True)
        second = self.compile(host, revision_ir(original))
        host["proposalDraft"] = deepcopy(second)
        host["requestId"] = "third-round"
        payload = deepcopy(second["actions"][0]["payload"])
        payload["props"]["label"] = "最终类型"
        third = self.compile(host, revision_ir(second, [
            {"action_id": second["actions"][0]["actionId"], "payload": payload}]))
        self.assertEqual(third["status"], "ready", third)
        self.assertEqual(third["baseProposalId"], second["proposalId"])
        self.assertEqual(len(third["actions"]), 2)
        self.assertEqual(third["actions"][0]["payload"]["props"]["label"], "最终类型")

    def test_normal_new_request_does_not_consume_unrelated_draft(self):
        host, original = self.prepare(existing=True)
        host["proposalDraft"]["snapshotFingerprint"] = "stale-unrelated"
        result = generate(host)
        self.assertEqual(result["status"], "ready", result)
        self.assertNotIn("baseProposalId", result)


class ProposalRevisionPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_compact_context.RealDemandPipelineTests.setUpClass.__func__(cls)

    def registered_runner(self, host, original, responses, *, answers=(), base=True, work_item=None):
        from test_component_workflow import ComponentWorkflowTests, item, plan
        work_plan = plan(work_item or item(label="报销类型", properties=["label"]),
                         **({"base_proposal_id": original["proposalId"]} if base else {}))
        run = ComponentWorkflowTests().runner(work_plan, responses, context=host, answers=answers)
        builder = MagicMock()
        with patch.object(self.agent, "create_external_agent", return_value=builder):
            self.agent.register_agent(SimpleNamespace())
        run.registrations = {call.kwargs["key"]: call.kwargs for call in builder.pipeline_step.call_args_list}
        run.keys = builder.output_pipeline.call_args.kwargs["steps"]
        return run

    async def finish_registered(self, run):
        from test_component_workflow import ComponentWorkflowTests
        return await ComponentWorkflowTests().finish(run)

    async def test_registered_shared_queue_preserves_blank_and_existing_pending_drafts(self):
        for blank in (False, True):
            with self.subTest(blank=blank):
                host = profile_host()
                if blank:
                    host["currentSchema"]["fields"] = []
                    host["canvas"]["isBlank"] = True
                    host["selection"] = {}
                original = generate(host)
                host["proposalDraft"] = deepcopy(original)
                host["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
                host["requestId"] = "registered-follow-up"
                before = deepcopy(host)
                payload = deepcopy(original["actions"][0]["payload"])
                payload["props"].update(label="类型", required=True)
                ir = revision_ir(original, [{"action_id": original["actions"][0]["actionId"], "payload": payload}])
                run = self.registered_runner(host, original, [ir])
                result = await self.finish_registered(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["baseProposalId"], original["proposalId"])
                self.assertEqual(proposal["mode"], original["mode"])
                self.assertEqual(proposal["actions"][0]["payload"], payload)
                self.assertEqual(proposal["actions"][1]["payload"], original["actions"][1]["payload"])
                self.assertFalse(proposal["actions"][1]["display"]["selectedByDefault"])
                self.assertEqual(host, before)
                self.assertEqual(len(run.keys), 195)
                self.assertEqual(len(run.calls), 2)
                self.assertTrue(all(call["include_conversation_context"] for call in run.calls))
                self.assertTrue(all(call["output_type"] == "internal" for call in run.calls))
                run.step.clarification.request.assert_not_awaited()
                run.step.event_publisher.assert_awaited_once()

    async def test_registered_property_revision_keeps_before_and_unmodified_action(self):
        from test_component_workflow import item
        host = profile_host()
        original = self.agent.compile_form_proposal(
            property_ir(change("label", "报销类型"), change("required", True)), host)["output"]["form_proposal"]
        host["proposalDraft"] = deepcopy(original)
        host["requestId"] = "registered-property-follow-up"
        payload = deepcopy(original["actions"][0]["payload"])
        payload["value"] = "类型"
        run = self.registered_runner(host, original,
            [revision_ir(original, [{"action_id": original["actions"][0]["actionId"], "payload": payload}])],
            work_item=item("property_changes", label="原姓名", node="existing", properties=["label"]))
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"], payload)
        self.assertEqual(proposal["actions"][0]["preconditions"], original["actions"][0]["preconditions"])
        self.assertEqual(proposal["actions"][1]["payload"], original["actions"][1]["payload"])

    async def test_registered_removal_and_addition_recompile_the_complete_batch(self):
        for remove_all in (False, True):
            with self.subTest(remove_all=remove_all):
                host = profile_host()
                original = generate(host)
                host["proposalDraft"] = deepcopy(original)
                removed = original["actions"] if remove_all else original["actions"][:1]
                additions = [] if remove_all else [{"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": "extra", "componentName": "Input", "props": {"label": "用途", "name": "purpose"},
                    "target": {"kind": "root", "index": original["actions"][-1]["payload"]["target"]["index"]}}}}]
                run = self.registered_runner(host, original, [
                    revision_ir(original, removed=[action["actionId"] for action in removed], additions=additions)])
                result = await self.finish_registered(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["baseProposalId"], original["proposalId"])
                if remove_all:
                    self.assertEqual(proposal["status"], "no_change")
                    assert_non_executable(self, proposal)
                else:
                    self.assertEqual(proposal["status"], "ready", proposal)
                    self.assertEqual(len(proposal["actions"]), 2)
                    self.assertTrue(all(action["action"] == "form.add_component" for action in proposal["actions"]))

    async def test_registered_revision_cannot_drop_or_switch_selected_baseline(self):
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        for mutate in (
            lambda ir: ir["plan_items"][0]["slots"].pop("draft_revision"),
            lambda ir: ir["plan_items"][0]["slots"]["draft_revision"].update(proposal_id="other"),
        ):
            ir = revision_ir(original)
            mutate(ir)
            run = self.registered_runner(host, original, [ir])
            result = await self.finish_registered(run)
            self.assertEqual(result["status"], "failed", result)
            run.step.event_publisher.assert_not_awaited()

    async def test_registered_revision_rejects_stale_baseline_and_midrun_draft_changes(self):
        from test_component_workflow import ComponentWorkflowTests
        for when in ("before", "after-plan", "after-generation"):
            with self.subTest(when=when):
                host = profile_host()
                original = generate(host)
                host["proposalDraft"] = deepcopy(original)
                if when == "before":
                    host["target"]["revision"] = "changed"
                run = self.registered_runner(host, original, [revision_ir(original)])
                if when != "before":
                    helper = ComponentWorkflowTests()
                    limit = run.keys.index("form_work_advance_001") + 1 if when == "after-generation" else 1
                    for key in run.keys[:limit]:
                        result = await helper.run_step(run, key)
                        self.assertEqual(result["status"], "completed", result)
                    run.keys = run.keys[limit:]
                    run.step.context["proposalDraft"]["actions"][0]["payload"]["props"]["label"] = "卡片新编辑"
                result = await self.finish_registered(run)
                self.assertEqual(result["status"], "failed", result)
                run.step.event_publisher.assert_not_awaited()

    async def test_registered_revision_clarifies_in_same_run_and_keeps_answer_history(self):
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        clarification = {"plan_items": [{"capability": "proposal.needs_clarification", "slots": {
            "request_intent": "field_change", "summary": "需要确认标题", "question": "新的标题是什么？"}}]}
        payload = deepcopy(original["actions"][0]["payload"])
        payload["props"]["label"] = "类型"
        run = self.registered_runner(host, original, [clarification,
            revision_ir(original, [{"action_id": original["actions"][0]["actionId"], "payload": payload}])],
            answers=[{"kind": "text", "text": "类型"}])
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(run.calls), 3)
        self.assertEqual(run.calls[-1]["input_data"]["clarification_history"],
                         [{"question": "新的标题是什么？", "text": "类型"}])
        run.step.clarification.request.assert_awaited_once()
        run.step.event_publisher.assert_awaited_once()

    async def test_registered_new_request_ignores_unrelated_pending_draft(self):
        from test_component_workflow import creation
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        host["proposalDraft"]["snapshotFingerprint"] = "unrelated-stale"
        run = self.registered_runner(host, original, [creation("报销类型")], base=False)
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertNotIn("baseProposalId", proposal)

    async def test_registered_revision_pause_and_resume_preserve_question_and_baseline(self):
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        clarification = {"plan_items": [{"capability": "proposal.needs_clarification", "slots": {
            "request_intent": "field_change", "summary": "需要确认标题", "question": "新的标题是什么？"}}]}
        run = self.registered_runner(host, original, [clarification, revision_ir(original)],
            answers=[{"kind": "selected", "selected_option_id": "workflow:pause"}, {"kind": "text", "text": "保持原样"}])
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "needs_clarification")
        self.assertEqual(proposal["question"], "新的标题是什么？")
        assert_non_executable(self, proposal)
        self.assertEqual(len(run.calls), 2)
        run.step.inputs = {"resume_component_workflow": deepcopy(proposal["componentWork"])}
        run.step.context["requestId"] = "resumed-revision"
        run.step.event_publisher.reset_mock()
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["baseProposalId"], original["proposalId"])
        self.assertEqual(len(proposal["actions"]), 2)
        self.assertEqual(len(run.calls), 3)

    async def test_analysis_and_generation_use_pending_draft_with_real_v2_context(self):
        host = profile_host()
        host["proposal_id"] = "previously-applied"
        original = compiler.compile_form_proposal(
            property_ir(change("label", "报销类型"), change("required", True)), host)["output"]["form_proposal"]
        host["proposalDraft"] = deepcopy(original)
        host["requestId"] = "real-follow-up"
        before = deepcopy(host)
        payload = deepcopy(original["actions"][0]["payload"])
        payload["value"] = "类型"
        ir = revision_ir(original, [{"action_id": original["actions"][0]["actionId"], "payload": payload}])
        calls = []

        async def generate(**kwargs):
            calls.append(kwargs["output_type"])
            self.assertTrue(kwargs["include_conversation_context"])
            if kwargs["output_type"] == "internal":
                index = kwargs["input_data"]["host_index"]
                self.assertEqual(index["proposalId"], "previously-applied")
                self.assertEqual(index["proposalDraft"]["proposalId"], original["proposalId"])
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                    "components": [], "properties": [], "node_ids": [], "proposal_kinds": ["property_changes"],
                    "base_proposal_id": original["proposalId"]}}, None)
            self.assertIn("draft_revision", kwargs["allowed_capabilities"][0]["slots_schema"]["properties"])
            view = kwargs["input_data"]["host_context"]
            self.assertEqual(view["currentSchema"]["fields"][0]["props"]["label"], "原姓名")
            self.assertEqual(view["proposalDraft"]["actions"][0]["payload"]["value"], "报销类型")
            return kwargs["compiler"](ir, {})

        step = SimpleNamespace(inputs="将报销类型改为类型，保留必填，先不应用",
                               context=host, native_capability=SimpleNamespace(generate=generate))
        step.inputs = (await self.agent.analyze_form_requirement(step))["output"]
        prepared = await self.agent.prepare_form_requirement(step)
        result = prepared["output"]["proposal"]
        self.assertEqual(result["status"], "ready", prepared)
        self.assertEqual(result["baseProposalId"], original["proposalId"])
        self.assertEqual(result["actions"][0]["payload"]["value"], "类型")
        self.assertEqual(len(result["actions"]), 2)
        self.assertEqual(calls, ["internal", "json"])
        self.assertEqual(host, before)
