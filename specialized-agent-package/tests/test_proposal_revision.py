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


def generate(context, intent="form_creation"):
    mode = "replace_empty_form" if context["canvas"]["isBlank"] else "append"
    return compiler.compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": {
            "summary": "待确认字段", "result_kind": "form_fields", "mode": mode, "request_intent": intent}},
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
                self.assertEqual(result["presentation"]["kind"], "shared.form-create-confirm")
                self.assertEqual(result["actions"][0]["payload"], payload)
                self.assertEqual(result["actions"][1]["payload"], original["actions"][1]["payload"])
                self.assertEqual(host, before)
                self.assertNotIn("formCreationFingerprint", result)

    def test_empty_append_revision_keeps_original_intent_despite_follow_up(self):
        host = blank_context()
        original = generate(host, "field_change")
        self.assertEqual(original["mode"], "append")
        host["proposalDraft"] = deepcopy(original)
        ir = revision_ir(original, [{"action_id": original["actions"][0]["actionId"],
                                     "payload": {"props": {"label": "类型"}}}])
        ir["plan_items"][0]["slots"].update(request_intent="form_creation", mode="replace_empty_form")
        result = self.compile(host, ir)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["kind"], "shared.form-change-confirm")
        self.assertEqual(result["mode"], "append")
        self.assertEqual(result["contractVersion"], "form_change_proposal.v1")
        self.assertEqual(result["baseProposalId"], original["proposalId"])
        self.assertEqual(result["actions"][0]["payload"]["props"]["label"], "类型")
        self.assertEqual(result["actions"][1]["payload"], original["actions"][1]["payload"])

    def test_revision_rejects_inconsistent_or_unknown_confirmation_kind(self):
        for existing, kind in ((False, "shared.form-change-confirm"), (True, "unknown")):
            with self.subTest(existing=existing, kind=kind):
                host, original = self.prepare(existing)
                host["proposalDraft"]["presentation"]["kind"] = kind
                result = self.compile(host, revision_ir(original))
                self.assertEqual(result["diagnostics"][0]["code"], "INVALID_PROPOSAL_DRAFT")
                assert_non_executable(self, result)

    def test_new_field_partial_update_preserves_unchanged_props_and_identity(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                host, original = self.prepare(existing)
                original_payload = deepcopy(original["actions"][0]["payload"])
                before = deepcopy(host)
                result = self.compile(host, revision_ir(original, [
                    {"action_id": original["actions"][0]["actionId"], "payload": {"props": {"label": "名字"}}}]))
                self.assertEqual(result["status"], "ready", result)
                expected = deepcopy(original_payload)
                expected["props"]["label"] = "名字"
                self.assertEqual(result["actions"][0]["payload"], expected)
                self.assertEqual(result["actions"][1]["payload"], original["actions"][1]["payload"])
                self.assertEqual(result["mode"], original["mode"])
                self.assertEqual(host, before)

    def test_pending_new_field_can_reposition_without_creating_or_moving_live_nodes(self):
        host, original = self.prepare(existing=True)
        before = deepcopy(host)
        target = {"kind": "relative", "anchorNodeId": host["currentSchema"]["fields"][1]["id"], "position": "before"}
        result = self.compile(host, revision_ir(original, [
            {"action_id": original["actions"][0]["actionId"], "payload": {"target": target}}]))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["baseProposalId"], original["proposalId"])
        self.assertEqual([action["action"] for action in result["actions"]], ["form.add_component"] * 2)
        self.assertEqual(result["actions"][0]["payload"], {**original["actions"][0]["payload"], "target": target})
        self.assertEqual(result["actions"][1]["payload"], original["actions"][1]["payload"])
        self.assertEqual(host, before)

    def test_new_field_partial_update_cannot_change_identity_or_use_invalid_position(self):
        host, original = self.prepare()
        for payload in (
            {"target": {"kind": "root", "index": 99}}, {"clientRef": "other"},
            {"componentName": "NumberPicker"}, {"nodeId": "invented"},
            {"props": []}, {"props": {}},
        ):
            with self.subTest(payload=payload):
                result = self.compile(host, revision_ir(original, [
                    {"action_id": original["actions"][0]["actionId"], "payload": payload}]))
                self.assertEqual(result["diagnostics"][0]["code"], "INVALID_DRAFT_EDIT")
                assert_non_executable(self, result)

    def test_new_field_partial_update_does_not_restore_explicitly_invalid_core_values(self):
        host, original = self.prepare()
        for props in ({"label": ""}, {"name": None}):
            with self.subTest(props=props):
                result = self.compile(host, revision_ir(original, [
                    {"action_id": original["actions"][0]["actionId"], "payload": {"props": props}}]))
                self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_FIELD_INCOMPLETE")
                assert_non_executable(self, result)

    def test_new_field_partial_update_still_checks_allowed_props_and_batch_name_uniqueness(self):
        host, original = self.prepare()
        result = self.compile(host, revision_ir(original, [
            {"action_id": original["actions"][0]["actionId"],
             "payload": {"props": {"unregisteredProperty": True}}}]))
        self.assertNotEqual(result["status"], "ready", result)
        assert_non_executable(self, result)
        with self.assertRaisesRegex(ValueError, "字段 name 重复"):
            self.compile(host, revision_ir(original, [
                {"action_id": original["actions"][0]["actionId"],
                 "payload": {"props": {"name": original["actions"][1]["payload"]["props"]["name"]}}}]))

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

    def test_revision_allocates_colliding_new_refs_without_changing_old_or_explicit_refs(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                host, original = self.prepare(existing)
                if existing:
                    host = profile_host()
                    host["currentSchema"]["fields"][0]["clientRef"] = "live_client_ref"
                    original = generate(host)
                    self.assertEqual(original["status"], "ready", original)
                    host["proposalDraft"] = deepcopy(original)
                before = deepcopy(host)
                index = len(host["currentSchema"]["fields"]) + len(original["actions"])
                refs = [original["actions"][0]["payload"]["clientRef"], "revision_new_001",
                        "new_note", "new_note"]
                if existing:
                    refs.extend(("live_client_ref", "existing"))
                additions = [{"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": ref, "componentName": "Input", "props": {"label": f"补充{offset}"},
                    "target": {"kind": "root", "index": index + offset}}}}
                    for offset, ref in enumerate(refs)]
                ir = revision_ir(original, additions=additions)
                before_ir = deepcopy(ir)
                result = self.compile(host, ir)
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["actions"][:2], original["actions"])
                payloads = [action["payload"] for action in result["actions"]]
                actual_refs = [payload["clientRef"] for payload in payloads]
                self.assertEqual(len(actual_refs), len(set(actual_refs)))
                self.assertNotEqual(actual_refs[2], refs[0])
                self.assertEqual(actual_refs[3], "revision_new_001")
                self.assertEqual(actual_refs[4], "new_note")
                self.assertNotEqual(actual_refs[5], "new_note")
                if existing:
                    self.assertNotIn("live_client_ref", actual_refs)
                    self.assertNotIn("existing", actual_refs)
                self.assertEqual(self.compile(host, ir)["actions"], result["actions"])
                self.assertEqual(host, before)
                self.assertEqual(ir, before_ir)

    def test_revision_ref_allocation_does_not_reuse_removed_identity(self):
        host, original = self.prepare()
        removed = original["actions"][1]
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": removed["payload"]["clientRef"], "componentName": "Input",
            "props": {"label": "补充说明", "name": "extra_note"},
            "target": {"kind": "root", "index": 1}}}}
        result = self.compile(host, revision_ir(original, removed=[removed["actionId"]], additions=[addition]))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0], original["actions"][0])
        self.assertNotEqual(result["actions"][1]["payload"]["clientRef"], removed["payload"]["clientRef"])

    def test_revision_ref_allocation_rejects_ambiguous_references_and_invalid_refs(self):
        host, original = self.prepare()
        ref = original["actions"][0]["payload"]["clientRef"]
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": ref, "componentName": "Input", "props": {"label": "补充说明", "name": "extra_note"},
            "target": {"kind": "root", "index": 2}}}}
        referenced = {"capability": "form.update_component", "slots": {"payload": {
            "nodeId": ref, "changes": {"label": "不能猜测指向"}}}}
        result = self.compile(host, revision_ir(original, additions=[addition, referenced]))
        self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_CLIENT_REF_AMBIGUOUS", result)
        assert_non_executable(self, result)
        invalid = deepcopy(addition)
        invalid["slots"]["payload"]["clientRef"] = "Invalid Ref"
        with self.assertRaisesRegex(ValueError, "合法 clientRef"):
            self.compile(host, revision_ir(original, additions=[invalid]))
        host["proposalDraft"]["actions"][1]["payload"]["clientRef"] = ref
        with self.assertRaisesRegex(ValueError, "重复 clientRef"):
            self.compile(host, revision_ir(original, additions=[addition]))

    def test_added_fields_without_names_use_existing_generator_and_reserve_the_whole_batch(self):
        names = load_fixture_compiler_module("field_names")
        original_generate_name = names.generate_field_name
        for existing in (False, True):
            with self.subTest(existing=existing):
                host, original = self.prepare(existing)
                before = deepcopy(host)
                index = len(host["currentSchema"]["fields"]) + len(original["actions"])
                additions = [
                    {"capability": "form.add_component", "slots": {"payload": {
                        "clientRef": f"extra-{offset}", "componentName": "Input",
                        "props": {"label": "备注"}, "target": {"kind": "root", "index": index + offset}}}}
                    for offset in range(3)
                ]
                additions[2]["slots"]["payload"]["props"]["name"] = "explicit_note"
                ir = revision_ir(original, additions=additions)
                before_ir = deepcopy(ir)
                generated = []
                def generate_name(title, component, context, used, *, answer_key):
                    self.assertTrue({"expense_type", "expense_note", "explicit_note"} <= used)
                    self.assertTrue({node["props"]["name"] for node in context["currentSchema"]["fields"]} <= used)
                    name = original_generate_name(title, component, context, used, answer_key=answer_key)
                    generated.append(name)
                    return name

                with patch.object(names, "generate_field_name", side_effect=generate_name):
                    result = self.compile(host, ir)
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["baseProposalId"], original["proposalId"])
                self.assertEqual(result["actions"][:2], original["actions"])
                actual_names = [action["payload"]["props"]["name"] for action in result["actions"]]
                self.assertEqual(actual_names[-3:-1], generated)
                self.assertEqual(actual_names[-1], "explicit_note")
                self.assertEqual(len(set(actual_names)), len(actual_names))
                for name in generated:
                    self.assertRegex(name, r"^bz_[a-z0-9]{4}$")
                replay = self.compile(host, ir)
                self.assertEqual(replay["actions"], result["actions"])
                self.assertEqual(host, before)
                self.assertEqual(ir, before_ir)

    def test_append_does_not_repair_explicitly_invalid_names_or_incomplete_old_drafts(self):
        for name in ("", None, "invalid name"):
            with self.subTest(name=name):
                host, original = self.prepare()
                ir = revision_ir(original, additions=[
                    {"capability": "form.add_component", "slots": {"payload": {
                        "clientRef": "extra", "componentName": "Input", "props": {"label": "备注", "name": name},
                        "target": {"kind": "root", "index": 2}}}}])
                try:
                    result = self.compile(host, ir)
                except ValueError as error:
                    self.assertIn("name", str(error))
                    continue
                self.assertNotEqual(result["status"], "ready", result)
                assert_non_executable(self, result)
        host, original = self.prepare()
        host["proposalDraft"]["actions"][0]["payload"]["props"].pop("name")
        result = self.compile(host, revision_ir(original, additions=[
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "extra", "componentName": "Input", "props": {"label": "备注"},
                "target": {"kind": "root", "index": 2}}}}]))
        self.assertEqual(result["diagnostics"][0]["code"], "INVALID_PROPOSAL_DRAFT")
        assert_non_executable(self, result)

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

    def test_pending_draft_missing_core_field_information_cannot_continue(self):
        host, original = self.prepare()
        host["proposalDraft"]["actions"][0]["payload"]["props"].pop("name")
        result = self.compile(host, revision_ir(original, [
            {"action_id": original["actions"][0]["actionId"], "payload": {"props": {"label": "名字"}}}]))
        self.assertEqual(result["diagnostics"][0]["code"], "INVALID_PROPOSAL_DRAFT")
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

    def test_model_views_keep_edited_pending_draft_separate_from_canvas(self):
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        host["proposalDraft"]["actions"][0]["payload"]["props"]["label"] = "卡片中的名字"
        host["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
        before = deepcopy(host)
        for build in (model_context.requirement_context, model_context.model_host_context):
            with self.subTest(build=build.__name__):
                view = build(host)
                self.assertEqual(view["contextState"]["draftStatus"], "pending")
                self.assertEqual(view["proposalDraft"], host["proposalDraft"])
                self.assertEqual(view["contextState"]["canvasSource"], "currentSchema")
                self.assertEqual(view["proposalDraft"]["proposalId"], original["proposalId"])
                view["proposalDraft"]["actions"].clear()
        self.assertEqual(host, before)

    def test_model_views_hide_applied_or_unavailable_drafts_without_changing_compiler_input(self):
        for marker in ("proposalId", "proposal_id", "stale", "missing-actions", "conflict"):
            with self.subTest(marker=marker):
                host = profile_host()
                original = generate(host)
                host["proposalDraft"] = deepcopy(original)
                if marker in ("proposalId", "proposal_id"):
                    host[marker] = original["proposalId"]
                    expected = "applied"
                else:
                    expected = "unavailable"
                    if marker == "stale":
                        host["currentSchema"]["title"] = "画布上的最新标题"
                    elif marker == "conflict":
                        host.update(proposalId="applied-one", proposal_id="applied-two")
                    else:
                        host["proposalDraft"].pop("actions")
                before = deepcopy(host)
                for build in (model_context.requirement_context, model_context.model_host_context):
                    view = build(host)
                    self.assertIsNone(view["proposalDraft"])
                    self.assertEqual(view["contextState"]["draftStatus"], expected)
                    if expected == "unavailable":
                        self.assertIn(view["contextState"]["code"], {
                            "DRAFT_SNAPSHOT_CHANGED", "INVALID_PROPOSAL_DRAFT", "PROPOSAL_MARKER_CONFLICT"})
                self.assertEqual(host, before)
                self.assertEqual(compiler.normalize_host_context(host)["proposalDraft"], host["proposalDraft"])

    def test_failed_apply_receipt_does_not_turn_pending_draft_into_applied_context(self):
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        for status in ("failed", "cancelled"):
            with self.subTest(status=status):
                host["executionResult"] = {"status": status, "proposalId": original["proposalId"]}
                view = model_context.requirement_context(host)
                self.assertEqual(view["contextState"]["draftStatus"], "pending")
                self.assertEqual(view["proposalDraft"]["proposalId"], original["proposalId"])
                self.assertEqual(view["executionResult"], host["executionResult"])


class ProposalRevisionPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_compact_context.RealDemandPipelineTests.setUpClass.__func__(cls)

    def registered_runner(self, host, original, responses, *, answers=(), base=True, work_item=None,
                          intent="field_change"):
        from test_component_workflow import ComponentWorkflowTests, item, plan
        work_plan = plan(work_item or item("property_changes" if base else "create",
                         label="报销类型", properties=["label"]),
                         intent=intent,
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

    def pending_leave_form(self):
        host = profile_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        fields = [
            ("申请人", "PersonSelect"), ("所属部门", "DepartmentSelect"),
            ("请假类型", "SelectSingle"), ("开始日期", "DatePicker"),
            ("结束日期", "DatePicker"), ("请假时长（天）", "NumberPicker"),
            ("请假事由", "Input.TextArea"), ("证明材料", "Upload"),
        ]
        ir = {"plan_items": [
            {"capability": "proposal.begin", "slots": {
                "summary": "请假申请单", "title": "请假申请单", "result_kind": "form_fields",
                "mode": "replace_empty_form", "request_intent": "form_creation"}},
            *[{"capability": "form.field.define", "slots": {
                "client_ref": f"leave-{index}", "label": label, "name": f"leave_{index}",
                "component_name": component, "required": False,
                **({"options": [{"label": value, "value": str(offset)} for offset, value in enumerate(
                    ("事假", "病假", "年假", "婚假"), 1)]} if component == "SelectSingle" else {}),
            }} for index, (label, component) in enumerate(fields)],
        ]}
        proposal = compiler.compile_form_proposal(ir, host)["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 8)
        host["proposalDraft"] = deepcopy(proposal)
        return host, proposal

    async def test_pending_leave_form_repairs_missing_addition_and_delivers_nine_then_ten_fields(self):
        from test_component_workflow import item
        host, original = self.pending_leave_form()
        host["proposalDraft"]["actions"][0]["display"]["selectedByDefault"] = False
        for label, total in (("备注", 9), ("补充说明", 10)):
            with self.subTest(total=total):
                original = deepcopy(host["proposalDraft"])
                host["requestId"] = f"leave-follow-up-{total}"
                before = deepcopy(host)
                missing = revision_ir(original)
                missing["plan_items"][0]["slots"]["summary"] = f"已追加{label}，共{total}个字段。"
                addition = {"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": f"leave-note-{total}", "componentName": "Input.TextArea",
                    "props": {"label": label, "required": False},
                    "target": {"kind": "root", "index": total - 1}}}}
                corrected = revision_ir(original, additions=[addition])
                corrected["plan_items"][0]["slots"]["summary"] = "沿用旧摘要，共8个字段。"
                run = self.registered_runner(host, original, [missing, corrected], base=False,
                    work_item=item(label=label, component="Input.TextArea"))
                run.step.inputs = f"追加一个{label}字段，先不应用"

                result = await self.finish_registered(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(run.calls), 3)
                self.assertEqual(len(proposal["actions"]), total)
                self.assertEqual(proposal["actions"][:-1], original["actions"])
                self.assertEqual(proposal["actions"][-1]["payload"]["props"]["label"], label)
                self.assertEqual(proposal["actions"][-1]["payload"]["target"]["index"], total - 1)
                self.assertEqual(proposal["baseProposalId"], original["proposalId"])
                self.assertNotEqual(proposal["proposalId"], original["proposalId"])
                self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
                self.assertEqual(proposal["mode"], "replace_empty_form")
                self.assertIn(f"共{total}个字段", proposal["summary"])
                self.assertIn("尚未应用", proposal["summary"])
                self.assertNotIn("共8个字段", proposal["summary"])
                self.assertEqual(host, before)
                run.step.clarification.request.assert_not_awaited()
                run.step.event_publisher.assert_awaited_once()
                self.assertEqual(run.step.event_publisher.call_args.args[1]["proposal"], proposal)
                host["proposalDraft"] = deepcopy(proposal)

    async def test_pending_append_cannot_deliver_old_draft_when_repair_still_omits_field(self):
        from test_component_workflow import fragment, item
        for state in ("proposal.begin", "proposal.no_change"):
            with self.subTest(state=state):
                host, original = self.pending_leave_form()
                before = deepcopy(host)
                ir = (revision_ir(original) if state == "proposal.begin" else
                      fragment(state, summary="已追加备注，共9个字段。", request_intent="field_change"))
                ir["plan_items"][0]["slots"]["summary"] = "已追加备注，共9个字段。"
                run = self.registered_runner(host, original, [ir, ir], base=False,
                    work_item=item(label="备注", component="Input.TextArea"))

                result = await self.finish_registered(run)

                self.assertEqual(result["status"], "failed", result)
                self.assertIn("备注", result["summary"])
                self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_ADDITIONS_INCOMPLETE")
                self.assertEqual(len(run.calls), 3)
                self.assertEqual(host, before)
                run.step.event_publisher.assert_not_awaited()
                run.step.clarification.request.assert_not_awaited()

    async def test_pending_append_checks_identity_not_just_total_and_cannot_edit_retained_fields(self):
        from test_component_workflow import item
        for fault in ("label", "type", "retained", "extra"):
            with self.subTest(fault=fault):
                host, original = self.pending_leave_form()
                addition = {"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": "leave-note", "componentName": "Input.TextArea",
                    "props": {"label": "备注"}, "target": {"kind": "root", "index": 8}}}}
                if fault == "label":
                    addition["slots"]["payload"]["props"]["label"] = "其他字段"
                if fault == "type":
                    addition["slots"]["payload"]["componentName"] = "Input"
                updates = ([{"action_id": original["actions"][0]["actionId"],
                             "payload": {"props": {"label": "改写申请人"}}}] if fault == "retained" else [])
                ir = revision_ir(original, updates, additions=[addition])
                if fault == "extra":
                    ir["plan_items"].append(deepcopy(addition))
                run = self.registered_runner(host, original, [ir, ir], base=False,
                    work_item=item(label="备注", component="Input.TextArea"))

                result = await self.finish_registered(run)

                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_ADDITIONS_MISMATCH")
                run.step.event_publisher.assert_not_awaited()

    async def test_revision_schema_error_identifies_component_and_property_without_values(self):
        from test_component_workflow import item
        host, original = self.pending_leave_form()
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "leave-note", "componentName": ["PRIVATE_COMPONENT"],
            "props": {"label": "PRIVATE_LABEL", "name": "leave_note", "required": False},
            "target": {"kind": "root"},
        }}}
        run = self.registered_runner(host, original, [revision_ir(original, additions=[addition])],
            base=False, work_item=item(label="PRIVATE_LABEL", component="Input.TextArea"))

        result = await self.finish_registered(run)

        self.assertEqual(result["status"], "failed", result)
        diagnostic = result["diagnostics"][0]
        self.assertEqual(diagnostic["code"], "FORM_COMPONENT_IR_STRUCTURE_INVALID")
        self.assertEqual(diagnostic["componentName"], "Input.TextArea")
        self.assertEqual(diagnostic["itemId"], "component_01")
        self.assertEqual(diagnostic["property"], "component_name")
        self.assertEqual(diagnostic["propertyLabel"], "字段类型")
        self.assertEqual(diagnostic["path"], "$.plan_items[1].slots.payload.componentName")
        self.assertIn("多行文本", result["summary"])
        self.assertNotIn("PRIVATE_COMPONENT", repr(result))
        self.assertNotIn("PRIVATE_LABEL", repr(result))
        self.assertNotIn("leave_note", repr(result))

    async def test_revision_conflicts_only_for_new_or_relabelled_additions(self):
        from test_component_workflow import ComponentWorkflowTests
        for choice in ("keep", "update", "add", "custom"):
            with self.subTest(choice=choice):
                host = profile_host()
                original = generate(host)
                host["proposalDraft"] = deepcopy(original)
                host["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
                host["requestId"] = "conflicting-revision"
                props = {"label": "原姓名", "required": True}
                if choice == "keep":
                    ir = revision_ir(original, updates=[{"action_id": original["actions"][0]["actionId"],
                                                         "payload": {"props": props}}])
                else:
                    ir = revision_ir(original, additions=[{"capability": "form.add_component", "slots": {"payload": {
                        "componentName": "Input", "clientRef": "extra", "target": {"kind": "root", "index": 3},
                        "props": {**props, "name": "extra_name"}}}}])
                responses = [ir]
                answer = choice
                if choice == "custom":
                    responses.append({"capability": "form.conflict.resolve", "slots": {"choice": "add",
                        "new_label": "学生姓名", "existing_changes": [{"property": "label", "value": "家长姓名"}]}})
                    answer = {"kind": "text", "text": "原字段改为家长姓名，新增学生姓名"}
                run = self.registered_runner(host, original, responses)
                ComponentWorkflowTests().conflict_group(run, answer)
                result = await self.finish_registered(run)
                self.assertEqual(result["status"], "completed", result)
                run.step.clarification.request_group.assert_awaited_once()
                proposal = result["output"]["form_proposal"]
                run.step.event_publisher.assert_awaited_once()
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
                self.assertEqual(proposal["baseProposalId"], original["proposalId"])
                actions = proposal["actions"]
                retained = actions[0 if choice == "keep" else 1]
                self.assertEqual(retained["actionId"], original["actions"][1]["actionId"])
                self.assertFalse(retained["display"]["selectedByDefault"])
                self.assertEqual(len(run.calls), 3 if choice == "custom" else 2)
                if choice == "keep":
                    self.assertEqual(len(actions), 1)
                elif choice == "update":
                    self.assertEqual(actions[-1]["payload"]["nodeId"], "existing")
                    self.assertIs(actions[-1]["payload"]["value"], True)
                elif choice == "custom":
                    self.assertEqual(actions[-2]["payload"]["value"], "家长姓名")
                    self.assertEqual(actions[-1]["payload"]["props"]["label"], "学生姓名")
                else:
                    self.assertEqual(actions[-1]["payload"]["props"]["label"], "原姓名")

    async def test_revision_conflict_rename_followups_share_business_round_limit(self):
        from test_component_workflow import ComponentWorkflowTests, policy
        for last_title in ("学生姓名", "新姓名"):
            with self.subTest(last_title=last_title):
                host = profile_host()
                host["currentSchema"]["fields"].append({"id": "second", "componentName": "Input",
                    "props": {"label": "学生姓名", "name": "student"}})
                host["nodePolicies"]["second"] = policy("Input")
                original = generate(host)
                host.update(proposalDraft=deepcopy(original), requestId="rename-limit")
                ir = revision_ir(original, updates=[{"action_id": original["actions"][0]["actionId"],
                    "payload": {"props": {"label": "原姓名"}}}])
                responses = [{"capability": "form.conflict.resolve", "slots": {"choice": "add", "new_label": title}}
                             for title in ("学生姓名", "原姓名") * 5 + (last_title,)]
                run = self.registered_runner(host, original, [ir, *responses,
                    {"capability": "form.conflict.resolve", "slots": {"choice": "keep"}}])
                ComponentWorkflowTests().conflict_group(run, {"kind": "text", "text": "换个标题"})
                result = await self.finish_registered(run)
                # The first conflict is a choice; only subsequent collisions use the ten business rounds.
                self.assertEqual(run.step.clarification.request_group.await_count, 11)
                if last_title == "学生姓名":
                    self.assertEqual(result.get("error_code"), "form_guidance_round_limit", result)
                    run.step.event_publisher.assert_not_awaited()
                else:
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], last_title)

    async def test_revision_conflict_rechecks_custom_title_and_preserves_other_edits(self):
        from test_component_workflow import ComponentWorkflowTests, policy
        host = profile_host()
        host["currentSchema"]["fields"].append({"id": "second", "componentName": "Input",
            "props": {"label": "学生姓名", "name": "student"}})
        host["nodePolicies"]["second"] = policy("Input")
        original = generate(host)
        host.update(proposalDraft=deepcopy(original), requestId="rename-again")
        ir = revision_ir(original, updates=[{"action_id": original["actions"][0]["actionId"],
            "payload": {"props": {"label": "原姓名"}}}])
        run = self.registered_runner(host, original, [ir, {"capability": "form.conflict.resolve", "slots": {
            "choice": "add", "new_label": "学生姓名", "existing_changes": [{"property": "label", "value": "家长姓名"}]}}])
        ComponentWorkflowTests().conflict_group(run, {"kind": "text", "text": "原姓名改家长姓名，另增学生姓名"})
        first_group = run.step.clarification.request_group.side_effect
        ComponentWorkflowTests().conflict_group(run, "keep")
        second_group = run.step.clarification.request_group.side_effect
        async def answer(**kwargs):
            if "学生姓名" in kwargs["questions"][0]["question"]:
                return await second_group(**kwargs)
            return await first_group(**kwargs)
        run.step.clarification.request_group.side_effect = answer
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        calls = run.step.clarification.request_group.await_args_list
        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0].kwargs["key"], calls[1].kwargs["key"])
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        retained, edit = proposal["actions"]
        self.assertEqual(retained["actionId"], original["actions"][1]["actionId"])
        self.assertEqual(edit["payload"]["nodeId"], "existing")
        self.assertEqual(edit["payload"]["value"], "家长姓名")

    async def test_revision_conflict_partial_keeps_contiguous_positions_and_skips_unchanged(self):
        from test_component_workflow import ComponentWorkflowTests
        for choice in ("keep", "update"):
            with self.subTest(choice=choice):
                host = profile_host()
                original = generate(host)
                host.update(proposalDraft=deepcopy(original), requestId="partial-conflict")
                additions = [{"capability": "form.add_component", "slots": {"payload": {
                    "componentName": "Input", "clientRef": name, "target": {"kind": "root", "index": index},
                    "props": {"name": name, "label": label, "placeholder": "未保存提示"}}}}
                    for index, (name, label) in enumerate((("extra", "原姓名"), ("student_id", "学号")), 3)]
                run = self.registered_runner(host, original, [revision_ir(original, additions=additions)])
                ComponentWorkflowTests().conflict_group(run, choice)
                result = await self.finish_registered(run)
                self.assertEqual(result["status"], "completed", result)
                run.step.clarification.request_group.assert_awaited_once()
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual([a["payload"]["target"]["index"] for a in proposal["actions"]], [1, 2, 3])
                self.assertEqual(proposal["actions"][-1]["payload"]["props"]["label"], "学号")

    async def test_revision_conflict_rebases_only_independent_contiguous_additions(self):
        from test_component_workflow import ComponentWorkflowTests
        for scenario in ("contiguous", "gap", "dependency", "reference", "trailing"):
            with self.subTest(scenario=scenario):
                host = profile_host()
                original = generate(host)
                first, second = original["actions"]
                if scenario == "dependency":
                    second["dependsOn"] = [first["actionId"]]
                host.update(proposalDraft=deepcopy(original), requestId="rebase")
                updates = [{"action_id": first["actionId"], "payload": {"props": {"label": "原姓名"}}}]
                additions = [{"capability": "form.add_component", "slots": {"payload": {
                    "componentName": "Input", "clientRef": "student", "props": {"name": "student", "label": "学号"},
                    "target": {"kind": "root", "index": 0 if scenario in ("gap", "trailing") else 3}}}}]
                if scenario == "reference":
                    additions[0]["slots"]["payload"]["props"]["fieldRef"] = first["payload"]["clientRef"]
                if scenario == "trailing":
                    updates = []
                    additions.append({"capability": "form.add_component", "slots": {"payload": {
                        "componentName": "Input", "clientRef": "last", "props": {"name": "last", "label": "原姓名"},
                        "target": {"kind": "root"}}}})
                run = self.registered_runner(host, original, [revision_ir(original, updates, additions=additions)])
                ComponentWorkflowTests().conflict_group(run, "keep")
                result = await self.finish_registered(run)
                if scenario in ("gap", "dependency", "reference"):
                    self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_POSITION_UNSAFE", result)
                    run.step.event_publisher.assert_not_awaited()
                else:
                    self.assertEqual(result["status"], "completed", result)
                    actions = result["output"]["form_proposal"]["actions"]
                    self.assertEqual([a["payload"]["target"]["index"] for a in actions],
                                     [1, 2, 0] if scenario == "trailing" else [1, 2])
                    self.assertEqual(actions[-2]["actionId"], second["actionId"])

    async def test_revision_conflict_does_not_discard_overlapping_or_locked_update(self):
        from test_component_workflow import ComponentWorkflowTests
        for scenario in ("locked", "overlap", "independent"):
            with self.subTest(scenario=scenario):
                host = profile_host()
                if scenario == "locked":
                    host["nodePolicies"]["existing"]["lockedProperties"] = ["placeholder"]
                    original = generate(host)
                else:
                    edit = change("required", True) if scenario == "independent" else change("placeholder", "新提示")
                    original = compiler.compile_form_proposal(property_ir(edit),
                        SimpleNamespace(context=host))["output"]["form_proposal"]
                self.assertEqual(original["status"], "ready", original)
                host.update(proposalDraft=deepcopy(original), requestId="overlap")
                field = {"capability": "form.add_component", "slots": {"payload": {
                    "componentName": "Input", "clientRef": "extra",
                    "props": {"label": "原姓名", "placeholder": "未保存提示", "name": "extra"},
                    "target": {"kind": "root"}}}}
                run = self.registered_runner(host, original, [revision_ir(original, additions=[field])])
                ComponentWorkflowTests().conflict_group(run, "update")
                result = await self.finish_registered(run)
                run.step.clarification.request_group.assert_awaited_once()
                proposal = result.get("output", {}).get("form_proposal", {})
                if scenario == "independent":
                    self.assertEqual(proposal.get("status"), "ready", result)
                    self.assertEqual([a["payload"]["property"] for a in proposal["actions"]], ["required"])
                    continue
                self.assertNotEqual(proposal.get("status"), "ready", result)
                diagnostics = proposal.get("diagnostics") or result.get("diagnostics")
                self.assertTrue(diagnostics, result)
                if scenario == "overlap":
                    self.assertEqual(diagnostics[0]["code"], "PROPERTY_CONFLICT", result)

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
                self.assertEqual(run.keys, ["form_work_plan", "form_work_process", "form_work_assemble", "form.proposal.generate"])
                self.assertEqual(len(run.calls), 2)
                self.assertTrue(all(call["include_conversation_context"] for call in run.calls))
                self.assertTrue(all(call["output_type"] == "internal" for call in run.calls))
                run.step.clarification.request.assert_not_awaited()
                run.step.event_publisher.assert_awaited_once()

    async def test_registered_revision_keeps_independent_rename_when_move_is_unsupported(self):
        from test_component_workflow import item, plan
        host = profile_host()
        original = compiler.compile_form_proposal(
            property_ir(change("label", "总体满意度"), change("required", True)), host)["output"]["form_proposal"]
        host["proposalDraft"] = deepcopy(original)
        payload = deepcopy(original["actions"][0]["payload"])
        payload["value"] = "满意度"
        run = self.registered_runner(host, original,
            [revision_ir(original, [{"action_id": original["actions"][0]["actionId"], "payload": payload}])])
        work_plan = plan(
            item("unsupported", "原姓名", "Input", "existing", independent=True,
                 requirements="移动到表单最后暂不支持"),
            item("property_changes", "原姓名", "Input", "existing", ["label"],
                 requirements="将待确认标题改为满意度"), base_proposal_id=original["proposalId"])
        original_generate = run.step.native_capability.generate.side_effect
        async def generate(**kwargs):
            if not run.calls:
                run.calls.append(kwargs)
                return kwargs["compiler"](deepcopy(work_plan), None)
            return await original_generate(**kwargs)
        run.step.native_capability.generate.side_effect = generate
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["baseProposalId"], original["proposalId"])
        self.assertEqual(proposal["actions"][0]["payload"], payload)
        self.assertEqual(proposal["actions"][0]["preconditions"], original["actions"][0]["preconditions"])
        self.assertEqual(proposal["actions"][1], original["actions"][1])
        self.assertIn("移动到表单最后暂不支持", proposal["summary"])
        run.step.clarification.request.assert_not_awaited()

    async def test_blank_pending_survey_adds_two_followups_without_field_names(self):
        from test_component_workflow import item
        host = profile_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        fields = [
            *[{"label": label, "component_name": "Rating", "properties": {"count": 5}} for label in (
                "您对本次整体体验的满意程度如何？", "您对产品质量的满意程度如何？",
                "您对服务态度的满意程度如何？", "您对问题响应速度的满意程度如何？")],
            {"label": "您是否愿意向他人推荐本产品或服务？", "component_name": "Radio.Group",
             "options": [{"label": label, "value": str(index)} for index, label in enumerate(
                 ("愿意", "不确定", "不愿意"), 1)]},
            {"label": "您最看重本产品或服务的哪些方面？", "component_name": "CheckboxGroup",
             "options": [{"label": label, "value": str(index)} for index, label in enumerate(
                 ("产品质量", "服务态度", "响应速度", "价格合理性", "售后支持"), 1)]},
            {"label": "您通常通过哪些渠道了解或使用本产品或服务？", "component_name": "CheckboxGroup",
             "options": [{"label": label, "value": str(index)} for index, label in enumerate(
                 ("官网", "朋友推荐", "线下门店"), 1)]},
            {"label": "您在使用过程中遇到的主要问题是什么？", "component_name": "Input.TextArea"},
            {"label": "您对改进本产品或服务还有哪些建议？", "component_name": "Input.TextArea"},
            {"label": "您是否愿意接受后续回访？", "component_name": "Radio.Group",
             "options": [{"label": "愿意", "value": "1"}, {"label": "不愿意", "value": "2"}]},
        ]
        original = compiler.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {
                "summary": "客户满意度调查问卷", "title": "客户满意度调查问卷",
                "result_kind": "form_fields", "mode": "replace_empty_form",
                "request_intent": "form_creation"}},
            *[{"capability": "form.field.define", "slots": {
                **field, "client_ref": f"survey-{index:02d}", "name": f"survey_question_{index:02d}",
                "required": False}} for index, field in enumerate(fields, 1)],
        ]}, host)["output"]["form_proposal"]
        self.assertEqual(original["status"], "ready", original)
        self.assertEqual(len(original["actions"]), 10)
        host["proposalDraft"] = deepcopy(original)
        host["requestId"] = "add-eleventh-survey-field"
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "survey-note", "componentName": "Input",
            "props": {"label": "备注"},
            "target": {"kind": "root", "index": 10}}}}
        run = self.registered_runner(host, original, [revision_ir(original, additions=[addition])],
            base=False, work_item=item(label="备注", component="Input"))
        run.step.inputs = "添加一个备注，单行文本"
        before = deepcopy(host)

        result = await self.finish_registered(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["mode"], "replace_empty_form")
        self.assertEqual(proposal["baseProposalId"], original["proposalId"])
        self.assertEqual(len(proposal["actions"]), 11)
        for actual, expected in zip(proposal["actions"][:10], original["actions"]):
            self.assertEqual(actual["actionId"], expected["actionId"])
            self.assertEqual(actual["payload"], expected["payload"])
        self.assertEqual(proposal["actions"][10]["payload"]["props"]["label"], "备注")
        self.assertRegex(proposal["actions"][10]["payload"]["props"]["name"], r"^bz_[a-z0-9]{4}$")
        self.assertEqual(proposal["actions"][10]["payload"]["target"]["index"], 10)
        self.assertEqual(host, before)
        run.step.clarification.request.assert_not_awaited()
        run.step.event_publisher.assert_awaited_once()

        host["proposalDraft"] = deepcopy(proposal)
        host["requestId"] = "add-twelfth-survey-field"
        next_addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "survey-follow-up", "componentName": "Rating",
            "props": {"label": "售后服务评分", "count": 5}, "target": {"kind": "root", "index": 11}}}}
        next_run = self.registered_runner(host, proposal, [revision_ir(proposal, additions=[next_addition])],
            base=False, work_item=item(label="售后服务评分", component="Rating", properties=["count"]))
        next_run.step.inputs = "再追加一个售后服务评分问题，5星，先不应用"
        before = deepcopy(host)

        next_result = await self.finish_registered(next_run)

        self.assertEqual(next_result["status"], "completed", next_result)
        latest = next_result["output"]["form_proposal"]
        self.assertEqual(latest["status"], "ready", latest)
        self.assertEqual(latest["baseProposalId"], proposal["proposalId"])
        self.assertEqual(latest["mode"], "replace_empty_form")
        self.assertEqual(latest["contractVersion"], original["contractVersion"])
        self.assertEqual(len(latest["actions"]), 12)
        self.assertEqual(latest["actions"][:11], proposal["actions"])
        self.assertEqual(latest["actions"][11]["payload"]["props"]["count"], 5)
        self.assertRegex(latest["actions"][11]["payload"]["props"]["name"], r"^shfwpf_[a-z0-9]{4}$")
        self.assertEqual(host, before)
        next_run.step.clarification.request.assert_not_awaited()
        next_run.step.event_publisher.assert_awaited_once()

    async def test_registered_property_revision_keeps_before_and_unmodified_action(self):
        from test_component_workflow import item
        host = profile_host()
        original = compiler.compile_form_proposal(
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

    async def test_registered_pending_discussion_uses_complete_edited_draft_without_replacing_card(self):
        from test_component_workflow import item, fragment
        host = profile_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        host["proposalDraft"]["actions"][0]["payload"]["props"]["label"] = "卡片最新名字"
        host["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
        before = deepcopy(host)
        answer = "这份待确认方案包含卡片最新名字和备注，备注目前未勾选；尚未应用。"

        def discuss(kwargs):
            view = kwargs["input_data"]["host_context"]
            self.assertEqual(view["contextState"]["draftStatus"], "pending")
            self.assertEqual(view["proposalDraft"], host["proposalDraft"])
            self.assertEqual(view["currentSchema"]["fields"], [])
            self.assertEqual({entry["capability"] for entry in kwargs["allowed_capabilities"]},
                             {"proposal.no_change", "proposal.unsupported", "proposal.needs_clarification"})
            self.assertNotIn("proposal.begin必须", "".join(kwargs["prompt_rules"]))
            return fragment("proposal.no_change", summary=answer, request_intent="other")

        run = self.registered_runner(host, original, [discuss], intent="other",
            work_item=item("no_change", label=None, component=None,
                           requirements="这份尚未应用的方案有哪些字段，现在分别勾选了吗？"))
        run.step.inputs = "这份尚未应用的方案有哪些字段，现在分别勾选了吗？"
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "no_change")
        self.assertEqual(proposal["summary"], answer)
        for key in ("actions", "baseProposalId", "presentation"):
            self.assertNotIn(key, proposal)
        self.assertEqual(host, before)
        self.assertEqual(len(run.calls), 2)
        self.assertTrue(all(call["include_conversation_context"] for call in run.calls))
        self.assertEqual(run.calls[0]["input_data"]["host_index"]["contextState"]["draftStatus"], "pending")
        run.step.clarification.request.assert_not_awaited()

    async def test_registered_pending_discussion_cannot_generate_actions_or_clear_the_draft(self):
        from test_component_workflow import item, fragment
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        for response in (
            revision_ir(original),
            fragment("proposal.no_change", summary="解释方案", request_intent="other",
                     baseProposalId=original["proposalId"]),
        ):
            with self.subTest(response=response):
                run = self.registered_runner(host, original, [response], intent="other",
                    work_item=item("no_change", label=None, component=None))
                result = await self.finish_registered(run)
                self.assertEqual(result["status"], "failed", result)
                run.step.event_publisher.assert_not_awaited()
                self.assertEqual(run.step.context["proposalDraft"], original)

    async def test_registered_applied_context_uses_latest_canvas_not_residual_pending_or_history(self):
        from test_component_workflow import item, fragment
        host = profile_host()
        original = compiler.compile_form_proposal(
            property_ir(change("label", "旧提案标题")), host)["output"]["form_proposal"]
        host["proposalDraft"] = deepcopy(original)
        host["proposal_id"] = original["proposalId"]
        host["executionResult"] = {"status": "applied", "proposalId": original["proposalId"]}
        host["target"]["revision"] = "after-apply-r2"
        host["currentSchema"]["fields"][0]["props"]["label"] = "画布手动改过的名字"
        before = deepcopy(host)

        def followup(kwargs):
            view = kwargs["input_data"]["host_context"]
            self.assertEqual(view["contextState"]["draftStatus"], "applied")
            self.assertIsNone(view["proposalDraft"])
            self.assertEqual(view["currentSchema"]["fields"][0]["props"]["label"], "画布手动改过的名字")
            return fragment("form.property.change", node_id="existing", property="label",
                            operation="set", value="最终名字")

        run = self.registered_runner(host, original, [followup], base=False,
            work_item=item("property_changes", label="画布手动改过的名字",
                           node="existing", properties=["label"]))
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["preconditions"]["before"],
                         {"exists": True, "value": "画布手动改过的名字"})
        self.assertEqual(proposal["actions"][0]["payload"]["value"], "最终名字")
        self.assertNotIn("baseProposalId", proposal)
        self.assertIsNone(run.calls[0]["input_data"]["host_index"]["proposalDraft"])
        self.assertEqual(host, before)

    async def test_registered_student_draft_renames_only_label_and_preserves_all_five_fields(self):
        from test_component_workflow import item
        host = profile_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        fields = [
            {"label": "姓名", "name": "student_name", "component_name": "Input", "placeholder": "请输入姓名"},
            {"label": "年龄", "name": "age", "component_name": "NumberPicker"},
            {"label": "性别", "name": "gender", "component_name": "Radio.Group",
             "options": [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}]},
            {"label": "兴趣", "name": "hobbies", "component_name": "CheckboxGroup",
             "options": [{"label": "阅读", "value": "1"}, {"label": "运动", "value": "2"}]},
            {"label": "学科", "name": "subject", "component_name": "SelectSingle",
             "options": [{"label": "语文", "value": "1"}, {"label": "数学", "value": "2"},
                         {"label": "英语", "value": "3"}, {"label": "物理", "value": "4"}]},
        ]
        original = compiler.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {"summary": "学生信息表", "title": "学生信息表",
                "result_kind": "form_fields", "mode": "replace_empty_form", "request_intent": "form_creation"}},
            *[{"capability": "form.field.define", "slots": {**field,
                "client_ref": field["name"], "required": False}} for field in fields],
        ]}, host)["output"]["form_proposal"]
        self.assertEqual(original["status"], "ready", original)
        host["proposalDraft"] = deepcopy(original)
        host["requestId"] = "rename-student-name"
        before = deepcopy(host)
        run = self.registered_runner(host, original, [
            revision_ir(original, [{"action_id": original["actions"][0]["actionId"],
                                    "payload": {"props": {"label": "名字"}}}])],
            work_item=item("property_changes", label="姓名", properties=["label"]))
        run.step.inputs = "将姓名的名称改为名字，保留其他配置，先不应用"
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        revised = result["output"]["form_proposal"]
        self.assertEqual(revised["status"], "ready", revised)
        self.assertEqual(revised["baseProposalId"], original["proposalId"])
        self.assertEqual(revised["mode"], "replace_empty_form")
        self.assertEqual(len(revised["actions"]), 5)
        expected = deepcopy(original["actions"])
        expected[0]["payload"]["props"]["label"] = "名字"
        for actual, wanted in zip(revised["actions"], expected):
            self.assertEqual(actual["actionId"], wanted["actionId"])
            self.assertEqual(actual["payload"], wanted["payload"])
            self.assertEqual(actual["dependsOn"], wanted["dependsOn"])
        self.assertEqual(host, before)
        run.step.clarification.request.assert_not_awaited()
        run.step.event_publisher.assert_awaited_once()

    async def test_registered_feedback_creation_then_pending_append_preserves_all_five_fields(self):
        from test_component_workflow import creation, item, plan
        host = profile_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        before = deepcopy(host)
        fields = [
            ("客户姓名", "Input"), ("联系方式", "Input"), ("反馈类型", "Radio.Group"),
            ("总体评分", "Rating"), ("开放式评论", "Input.TextArea"),
        ]
        initial_plan = plan(*[item(label=label, component=component) for label, component in fields],
                            intent="form_creation", mode="replace_empty_form")
        responses = [creation(label, component, required=False,
            **({"options": [{"label": value, "value": str(index)}
                            for index, value in enumerate(("建议", "投诉", "表扬"), 1)]}
               if component == "Radio.Group" else {})) for label, component in fields]
        run = self.registered_runner(host, None, responses, base=False, intent="form_creation")
        original_generate = run.step.native_capability.generate.side_effect

        async def generate(**kwargs):
            if not run.calls:
                run.calls.append(kwargs)
                return kwargs["compiler"](deepcopy(initial_plan), None)
            return await original_generate(**kwargs)

        run.step.native_capability.generate.side_effect = generate
        run.step.inputs = "做一个客户反馈表，包含评分和开放式评论等五个字段"
        initial_result = await self.finish_registered(run)
        self.assertEqual(initial_result["status"], "completed", initial_result)
        original = initial_result["output"]["form_proposal"]
        self.assertEqual(original["status"], "ready", original)
        self.assertEqual(len(original["actions"]), 5)
        self.assertEqual(host, before)
        run.step.event_publisher.assert_awaited_once()
        host["proposalDraft"] = deepcopy(original)
        host["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
        host["requestId"] = "feedback-follow-up"
        before = deepcopy(host)
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "component_01", "componentName": "SelectSingle",
            "props": {"label": "回访方式", "required": False,
                      "options": [{"label": label, "value": str(index)}
                                  for index, label in enumerate(("电话", "微信", "上门"), 1)]},
            "target": {"kind": "root", "index": 5}}}}
        follow_up = self.registered_runner(host, original, [revision_ir(original, additions=[addition])],
            base=False, work_item=item(label="回访方式", component="SelectSingle"))
        follow_up.step.inputs = "增加‘回访方式’下拉字段（电话/微信/上门）"

        result = await self.finish_registered(follow_up)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["baseProposalId"], original["proposalId"])
        self.assertEqual(proposal["mode"], original["mode"])
        self.assertEqual(proposal["presentation"], original["presentation"])
        self.assertEqual(proposal["actions"][:-1], host["proposalDraft"]["actions"])
        self.assertEqual(len(proposal["actions"]), 6)
        refs = [action["payload"]["clientRef"] for action in proposal["actions"]]
        self.assertEqual(len(set(refs)), 6)
        payload = proposal["actions"][-1]["payload"]
        self.assertEqual(payload["componentName"], "SelectSingle")
        self.assertEqual(payload["props"]["label"], "回访方式")
        self.assertRegex(payload["props"]["name"], r"^hffs_[a-z0-9]{4}$")
        self.assertEqual(payload["props"]["options"], addition["slots"]["payload"]["props"]["options"])
        self.assertEqual(payload["target"], {"kind": "root", "index": 5})
        self.assertEqual(len(follow_up.calls), 2)
        self.assertEqual(host, before)
        follow_up.step.clarification.request.assert_not_awaited()
        follow_up.step.event_publisher.assert_awaited_once()
        self.assertEqual(follow_up.step.event_publisher.call_args.args[1]["proposal"], proposal)

    async def test_registered_pending_append_compiler_failure_is_not_masked_by_null_sdk_output(self):
        from test_component_workflow import item
        host, original = self.pending_leave_form()
        before = deepcopy(host)
        invalid = revision_ir(original)
        invalid["plan_items"][0]["slots"]["draft_revision"]["proposal_id"] = "another-draft"
        run = self.registered_runner(host, original, [invalid, invalid], base=False,
            work_item=item(label="回访方式", component="SelectSingle"))
        original_generate = run.step.native_capability.generate.side_effect
        rejected = []

        async def generate(**kwargs):
            result = await original_generate(**kwargs)
            if result["status"] == "failed":
                rejected.append(deepcopy(result))
                result = await original_generate(**kwargs)
                rejected.append(deepcopy(result))
                return {**result, "output": None}
            return result

        run.step.native_capability.generate.side_effect = generate
        result = await self.finish_registered(run)

        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "component_revision_invalid")
        self.assertEqual(result["summary"], rejected[-1]["summary"])
        self.assertNotIn("NoneType", result["summary"])
        self.assertTrue(result["abort_run"])
        self.assertIsNone(result["output"])
        traces = [entry for entry in result["diagnostics"] if entry.get("code") == "FORM_GENERATION_TRACE"]
        self.assertEqual(traces[-1]["nativeCalls"], 1)
        self.assertEqual(traces[-1]["compilerCalls"], 2)
        self.assertEqual(traces[-1]["resultStatus"], "failed")
        self.assertEqual(len(rejected), 2)
        self.assertEqual(host, before)
        self.assertFalse(run.delivered)
        run.step.event_publisher.assert_not_awaited()

    async def test_pending_feedback_add_and_remove_does_not_reuse_retained_client_ref(self):
        await self.check_feedback_revision(repair=False)

    async def test_pending_feedback_add_and_remove_repairs_new_option_identity(self):
        await self.check_feedback_revision(repair=True)

    async def check_feedback_revision(self, *, repair):
        from test_component_workflow import item, plan
        host = profile_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        fields = [
            ("客户姓名", "Input"), ("联系方式", "Input"),
            ("反馈类型", "Radio.Group"), ("总体评分", "Rating"),
            ("开放式评论", "Input.TextArea"),
        ]
        original = compiler.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {
                "summary": "客户反馈表", "title": "客户反馈表", "result_kind": "form_fields",
                "mode": "replace_empty_form", "request_intent": "form_creation"}},
            *[{"capability": "form.field.define", "slots": {
                "client_ref": f"component_{index:02d}", "component_name": component,
                "label": label, "name": f"feedback_{index}", "required": False,
                **({"options": [{"label": value, "value": str(offset)} for offset, value in enumerate(
                    ("建议", "投诉", "表扬"), 1)]} if component == "Radio.Group" else {}),
            }} for index, (label, component) in enumerate(fields, 1)],
        ]}, host)["output"]["form_proposal"]
        self.assertEqual(original["status"], "ready", original)
        host["proposalDraft"] = deepcopy(original)
        host["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
        before = deepcopy(host)
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "component_01", "componentName": "SelectSingle",
            "props": {"label": "回访方式", "required": False,
                      "options": [{"label": label, "value": str(index)}
                                  for index, label in enumerate(("电话", "微信", "上门"), 1)]},
            "target": {"kind": "root", "index": 4}}}}
        ir = revision_ir(original, removed=[original["actions"][4]["actionId"]], additions=[addition])
        work_plan = plan(
            item(label="回访方式", component="SelectSingle", properties=["label", "options"]),
            item("form_actions", label="开放式评论", component="Input.TextArea",
                 capability="form.remove_component"),
            base_proposal_id=original["proposalId"])
        responses = [ir]
        if repair:
            ir["plan_items"][0]["slots"].pop("mode")
            props = ir["plan_items"][1]["slots"]["payload"]["props"]
            props.pop("required")
            invalid = deepcopy(ir)
            for option in invalid["plan_items"][1]["slots"]["payload"]["props"]["options"]:
                option["primaryKey"] = option["value"]
            responses.insert(0, invalid)
        run = self.registered_runner(host, original, responses)
        original_generate = run.step.native_capability.generate.side_effect

        async def generate(**kwargs):
            if not run.calls:
                run.calls.append(kwargs)
                return kwargs["compiler"](deepcopy(work_plan), None)
            return await original_generate(**kwargs)

        run.step.native_capability.generate.side_effect = generate
        run.step.inputs = "增加‘回访方式’下拉字段（电话/微信/上门），删掉‘开放式评论’字段"
        result = await self.finish_registered(run)
        self.assertEqual(len(run.calls), 3 if repair else 2)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["baseProposalId"], original["proposalId"])
        self.assertEqual(proposal["mode"], "replace_empty_form")
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
        self.assertEqual(proposal["actions"][:4], host["proposalDraft"]["actions"][:4])
        self.assertEqual(len(proposal["actions"]), 5)
        refs = [action["payload"]["clientRef"] for action in proposal["actions"]]
        self.assertEqual(len(set(refs)), 5)
        self.assertTrue(all(action["action"] == "form.add_component" for action in proposal["actions"]))
        follow_up = proposal["actions"][4]["payload"]
        self.assertEqual(follow_up["componentName"], "SelectSingle")
        self.assertEqual(follow_up["props"]["label"], "回访方式")
        self.assertRegex(follow_up["props"]["name"], r"^hffs_[a-z0-9]{4}$")
        self.assertEqual(follow_up["target"], {"kind": "root", "index": 4})
        self.assertEqual([option["label"] for option in follow_up["props"]["options"]],
                         ["电话", "微信", "上门"])
        self.assertEqual([option["value"] for option in follow_up["props"]["options"]], ["1", "2", "3"])
        self.assertEqual(host, before)
        run.step.clarification.request.assert_not_awaited()
        run.step.event_publisher.assert_awaited_once()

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
                    limit = run.keys.index("form_work_process") + 1 if when == "after-generation" else 1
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

    async def test_registered_revision_defers_rejection_with_a_business_question_without_clearing_draft(self):
        from test_component_workflow import fragment
        host = profile_host()
        original = generate(host)
        host["proposalDraft"] = deepcopy(original)
        before = deepcopy(host)
        run = self.registered_runner(host, original, [
            fragment("proposal.unsupported", summary="仍需确认业务含义", code="UNSUPPORTED_PROPERTY",
                     question="会话是指绘画吗？", choices=["是", "不是"]),
            fragment("proposal.unsupported", summary="确认后仍不支持该项操作", code="UNSUPPORTED_PROPERTY")],
            answers=[{"kind": "selected", "selected_option_id": "choice-1"}])
        result = await self.finish_registered(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertNotIn("baseProposalId", proposal)
        self.assertEqual(run.calls[-1]["input_data"]["clarification_history"],
                         [{"question": "会话是指绘画吗？", "text": "是"}])
        run.step.clarification.request.assert_awaited_once()
        self.assertEqual(host, before)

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
