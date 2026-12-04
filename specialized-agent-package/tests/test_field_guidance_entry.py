"""Exercise actual preparation, native compiler callback and waiting handlers."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import test_field_guidance as fixtures
from test_field_guidance import field_ir, slots
from test_form_proposal import compile_items


def plain(kind=None):
    item = {"capability": "proposal.needs_clarification", "slots": {
        "summary": "需要字段信息", "question": "请说明要添加的字段名称和类型", "choices": []}}
    if kind:
        item["slots"]["clarification_kind"] = kind
    return item


def complete_candidate():
    item = field_ir()
    draft = item["slots"]["field_draft"]
    draft["fields"] = draft["fields"][:1]
    draft["groups"] = [{"field": 0, "slot": "semantics", "reason": "字段语义尚未确定", "options": [
        {"label": label, "patch": {"label": label, "name": name, "component_name": "Input"}}
        for label, name in (("联系人", "contact"), ("备注", "memo"), ("手机号", "phone"))]}]
    return item


def gender_draft():
    item = field_ir()
    draft = item["slots"]["field_draft"]
    draft["fields"] = [
        {"client_ref": "person-name", "name": "person_name", "label": "姓名", "component_name": "Input"},
        {"client_ref": "person-gender", "name": "person_gender", "label": "性别",
         "component_name": "SelectSingle", "options": []},
    ]
    draft["groups"] = [{"field": 1, "slot": "data_source", "reason": "性别选项需要确认", "options": []}]
    return item


class FieldEntryTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.RegisteredFieldGuidanceTests.setUpClass.__func__(cls)

    def context(self, items):
        context = fixtures.FieldGuidanceTests().context()
        context.inputs = "添加一个字段"
        responses = iter(items)
        async def generate(**kw):
            return kw["compiler"]({"plan_items": [next(responses)]}, None)
        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        context.event_publisher = AsyncMock()
        return context

    async def finish(self, context):
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        context.inputs = prepared["output"]
        collected = await self.agent.collect_guidance(context)
        self.assertEqual(collected["status"], "completed", collected)
        context.inputs = collected["output"]
        validated = await self.agent.prepare_confirmed_requirement(context)
        self.assertEqual(validated["status"], "completed", validated)
        context.inputs = validated["output"]
        return await self.agent.generate_confirmed_proposal(context)

    async def test_missing_gender_options_ask_once_and_preserve_both_new_fields(self):
        from test_form_field_list import apply_field_actions, assert_non_executable

        item = gender_draft()
        original_ir = deepcopy(item)
        context = self.context([item])
        original_host = deepcopy(context.context)
        context.inputs = "添加两个姓名和性别字段"
        context.clarification.request.side_effect = lambda **kw: {"kind": "text", "text": "男、女"}
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        pending = prepared["output"]["proposal"]
        self.assertEqual(pending["clarificationKind"], "form_completion")
        self.assertIn("性别", pending["question"])
        self.assertEqual(pending["formCompletion"]["path"][-2:], ["fields", 1])
        assert_non_executable(self, pending)
        context.event_publisher.assert_not_awaited()
        context.inputs = prepared["output"]
        collected = await self.agent.collect_guidance(context)
        self.assertEqual(collected["status"], "completed", collected)
        context.inputs = collected["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        final = result["output"]["form_proposal"]
        self.assertEqual(final["status"], "ready")
        self.assertEqual([a["payload"]["props"]["label"] for a in final["actions"]], ["姓名", "性别"])
        self.assertEqual(final["actions"][1]["payload"]["props"]["options"],
                         [{"label": "男", "value": "男"}, {"label": "女", "value": "女"}])
        self.assertEqual([a["payload"]["target"]["index"] for a in final["actions"]], [1, 2])
        existing = original_host["currentSchema"]["fields"]
        candidate = apply_field_actions(existing, final["actions"])
        self.assertEqual(candidate[:1] + candidate[3:], existing)
        self.assertEqual(context.context, original_host)
        self.assertEqual(item, original_ir)
        context.clarification.request.assert_awaited_once()
        context.clarification.request_group.assert_not_awaited()
        context.native_capability.generate.assert_awaited_once()
        context.event_publisher.assert_awaited_once()

    async def test_completion_retains_other_groups_and_replays_without_model_calls(self):
        item = gender_draft()
        item["slots"]["field_draft"]["groups"].append({
            "field": 1, "slot": "validation", "reason": "是否必填待确认",
            "options": [{"label": "非必填", "patch": {"required": False}}],
        })
        context = self.context([item])
        context.clarification.request.side_effect = lambda **kw: (
            {"kind": "selected", "selected_option_id": kw["options"][0]["id"]}
            if kw["key"].endswith(":review") else {"kind": "text", "text": "男=male\n女=female"})
        prepared = await self.agent.prepare_form_requirement(context)
        context.inputs = prepared["output"]
        checkpoint = deepcopy(context.inputs)
        first = await self.agent.collect_guidance(context)
        replay = await self.agent.collect_guidance(context)
        self.assertEqual(first, replay)
        self.assertEqual(context.inputs, checkpoint)
        self.assertEqual(first["output"]["proposal"]["fieldGuidance"]["groups"][0]["slot"], "validation")
        self.assertEqual(len(first["output"]["proposal"]["fieldGuidance"]["groups"]), 1)
        calls = context.clarification.request.await_args_list
        self.assertEqual(calls[:2], calls[2:])
        self.assertEqual(*context.clarification.request_group.await_args_list)
        context.inputs = first["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        props = result["output"]["form_proposal"]["actions"][1]["payload"]["props"]
        self.assertEqual(props["options"], [{"label": "男", "value": "male"}, {"label": "女", "value": "female"}])
        self.assertFalse(props["required"])
        context.native_capability.generate.assert_awaited_once()

    async def test_identical_incomplete_candidate_patches_have_distinct_completion_paths(self):
        item = gender_draft()
        draft = item["slots"]["field_draft"]
        for field in draft["fields"]:
            field.update(component_name="SelectSingle", options=[{"label": "原值", "value": "original"}])
        draft["groups"] = [{"field": index, "slot": "data_source", "reason": "选项待确认",
                            "options": [{"label": "业务选项", "patch": {"options": []}}]} for index in range(2)]
        context = self.context([item])
        async def answer(**kwargs):
            if kwargs["key"].endswith(":review"):
                return {"kind": "selected", "selected_option_id": kwargs["options"][0]["id"]}
            return {"kind": "text", "text": "新值=explicit"}
        context.clarification.request.side_effect = answer
        result = await self.finish(context)
        final = result["output"]["form_proposal"]
        self.assertEqual(final["status"], "ready")
        self.assertTrue(all(a["payload"]["props"]["options"] == [{"label": "新值", "value": "explicit"}]
                            for a in final["actions"]))
        calls = context.clarification.request.await_args_list
        self.assertEqual(len(calls), 3)
        self.assertIn("姓名", calls[0].kwargs["question"])
        self.assertIn("性别", calls[1].kwargs["question"])
        self.assertNotEqual(calls[0].kwargs["key"], calls[1].kwargs["key"])
        context.clarification.request_group.assert_awaited_once()
        context.native_capability.generate.assert_awaited_once()

    async def test_missing_draft_options_preserve_pause_cancel_and_snapshot_checks(self):
        from test_form_field_list import assert_non_executable

        for choice in ("pause", "cancel", "stale"):
            with self.subTest(choice=choice):
                context = self.context([gender_draft()])
                prepared = await self.agent.prepare_form_requirement(context)
                self.assertEqual(prepared["status"], "completed", prepared)
                context.inputs = prepared["output"]
                context.clarification.request.side_effect = None
                context.clarification.request.return_value = {"kind": "selected", "selected_option_id": choice}
                if choice == "stale":
                    context.context["target"]["revision"] = "changed"
                result = await self.agent.collect_guidance(context)
                if choice == "stale":
                    self.assertEqual(result["status"], "failed")
                    context.clarification.request.assert_not_awaited()
                else:
                    proposal = result["output"]["proposal"]
                    self.assertEqual(proposal["status"], "no_change" if choice == "cancel" else "needs_clarification")
                    assert_non_executable(self, proposal)
                context.clarification.request_group.assert_not_awaited()
                context.event_publisher.assert_not_awaited()

    async def test_structural_completion_after_normal_answer_still_collects_field_selection(self):
        item = gender_draft()
        item["slots"]["field_draft"]["groups"] = [{
            "field": 1, "slot": "validation", "reason": "是否必填待确认",
            "options": [{"label": "非必填", "patch": {"required": False}}],
        }]
        context = self.context([plain("target"), item])
        context.clarification.request.side_effect = lambda **kw: (
            {"kind": "selected", "selected_option_id": kw["options"][0]["id"]}
            if kw["key"].endswith(":review") else {"kind": "text", "text": "男=男\n女=女"})
        result = await self.finish(context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 2)
        self.assertEqual(context.native_capability.generate.await_count, 2)
        context.clarification.request_group.assert_awaited_once()
        context.event_publisher.assert_awaited_once()

    async def test_binary_gender_generation_example_goes_directly_to_confirmation(self):
        context = self.context([])
        context.inputs = "添加两个姓名和性别字段"
        async def generate(**kwargs):
            example = next(item for item in kwargs["examples"] if "添加两个姓名和性别字段" in item["input"])
            return kwargs["compiler"](example["output"], None)
        context.native_capability.generate.side_effect = generate
        result = await self.finish(context)
        final = result["output"]["form_proposal"]
        self.assertEqual(final["status"], "ready")
        self.assertEqual(final["presentation"]["kind"], "shared.form-change-confirm")
        self.assertEqual([a["payload"]["props"]["label"] for a in final["actions"]], ["姓名", "性别"])
        self.assertEqual(final["actions"][1]["payload"]["props"]["options"],
                         [{"label": "男", "value": "男"}, {"label": "女", "value": "女"}])
        context.clarification.request.assert_not_awaited()
        context.clarification.request_group.assert_not_awaited()
        context.native_capability.generate.assert_awaited_once()

    async def test_empty_clarification_repaired_before_wait_and_direct_compilation(self):
        context = self.context([plain(), complete_candidate()])
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        self.assertEqual(context.native_capability.generate.await_count, 2)
        context.inputs = prepared["output"]
        first = await self.agent.collect_guidance(context)
        replay = await self.agent.collect_guidance(context)
        self.assertEqual(first, replay)
        questions = context.clarification.request_group.await_args.kwargs["questions"]
        self.assertEqual(len(questions[0]["options"]), 4)
        self.assertNotEqual(context.clarification.request.await_args.kwargs["key"], "form_requirement")
        context.inputs = first["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        props = result["output"]["form_proposal"]["actions"][0]["payload"]["props"]
        self.assertEqual(props["label"], "联系人")
        self.assertEqual(context.native_capability.generate.await_count, 2)

    async def test_existing_canvas_addition_accepts_field_and_change_ir(self):
        from test_form_field_list import apply_field_actions, assert_non_executable

        for result_kind in ("form_fields", "form_changes"):
            for with_intent in (False, True):
                for relative in (False, True):
                    with self.subTest(result_kind=result_kind, with_intent=with_intent, relative=relative):
                        item = complete_candidate()
                        begin = item["slots"]["field_draft"]["begin"]
                        begin["result_kind"] = result_kind
                        if with_intent:
                            begin["request_intent"] = "field_change"
                        if not relative:
                            begin.pop("target")
                        original_ir = deepcopy(item)
                        context = self.context([item])
                        context.inputs = "新增一个字段"
                        original_host = deepcopy(context.context)
                        prepared = await self.agent.prepare_form_requirement(context)
                        self.assertEqual(prepared["status"], "completed", prepared)
                        proposal = prepared["output"]["proposal"]
                        self.assertEqual(proposal["status"], "needs_clarification")
                        assert_non_executable(self, proposal)
                        context.event_publisher.assert_not_awaited()
                        context.inputs = prepared["output"]
                        confirmed = await self.agent.collect_guidance(context)
                        self.assertEqual(confirmed["status"], "completed", confirmed)
                        context.clarification.request_group.assert_awaited_once()
                        context.inputs = confirmed["output"]
                        result = await self.agent.generate_confirmed_proposal(context)
                        final = result["output"]["form_proposal"]
                        self.assertEqual(final["status"], "ready")
                        self.assertEqual(final["contractVersion"], "form_change_proposal.v1")
                        self.assertEqual(final["actionVersion"], "form_change_actions.v1")
                        self.assertEqual(final["mode"], "append")
                        self.assertEqual(final["presentation"]["kind"], "shared.form-change-confirm")
                        self.assertEqual(len(final["actions"]), 1)
                        action = final["actions"][0]
                        self.assertEqual(action["payload"]["props"]["label"], "联系人")
                        self.assertEqual(action["payload"]["target"], {"kind": "root", "index": 1 if relative else 3})
                        existing = original_host["currentSchema"]["fields"]
                        candidate = apply_field_actions(existing, final["actions"])
                        index = action["payload"]["target"]["index"]
                        self.assertEqual(candidate[:index] + candidate[index + 1:], existing)
                        self.assertEqual(context.context, original_host)
                        self.assertEqual(item, original_ir)
                        self.assertNotIn("fieldGuidance", final)
                        context.native_capability.generate.assert_awaited_once()
                        context.event_publisher.assert_awaited_once()

    async def test_published_existing_canvas_example_reaches_native_guidance(self):
        context = self.context([])
        async def generate(**kwargs):
            example = next(item for item in kwargs["examples"] if item["input"] == "当前画布已有字段，新增一个字段")
            return kwargs["compiler"](example["output"], None)
        context.native_capability.generate.side_effect = generate
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        context.inputs = prepared["output"]
        confirmed = await self.agent.collect_guidance(context)
        self.assertEqual(confirmed["status"], "completed", confirmed)
        context.clarification.request_group.assert_awaited_once()
        context.native_capability.generate.assert_awaited_once()
        context.event_publisher.assert_not_awaited()

    async def test_change_field_guidance_does_not_bypass_capabilities(self):
        for key in ("supportedProposalContracts", "supportedPresentationKinds", "supportedActionVersions"):
            with self.subTest(key=key):
                item = complete_candidate()
                item["slots"]["field_draft"]["begin"]["result_kind"] = "form_changes"
                context = self.context([item])
                context.context["capabilities"][key] = []
                result = await self.agent.prepare_form_requirement(context)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["proposal"]
                self.assertEqual(proposal["status"], "unsupported")
                self.assertEqual(proposal["diagnostics"][0]["code"], "CHANGE_CONTRACT_UNSUPPORTED")
                self.assertNotIn("actions", proposal)
                context.clarification.request_group.assert_not_awaited()
                context.event_publisher.assert_not_awaited()

    def test_field_draft_begin_rejects_invalid_mode_kind_and_unknown_slots(self):
        cases = (
            ({"mode": "replace_empty_form"}, "mode"),
            ({"mode": None}, "mode"),
            ({"result_kind": "form_actions"}, "result_kind"),
            ({"result_kind": "property_changes"}, "result_kind"),
            ({"request_intent": "form_creation"}, "request_intent"),
            ({"actions": []}, "actions"),
            ({"field_requirements": {"fields": [{}]}}, "field_requirements"),
        )
        for patch, message in cases:
            with self.subTest(patch=patch):
                item = complete_candidate()
                item["slots"]["field_draft"]["begin"].update(patch)
                with self.assertRaisesRegex(ValueError, message):
                    compile_items([item])

    def test_field_draft_begin_schema_matches_accepted_ir(self):
        capabilities = self.agent.proposal_capabilities()
        state = next(item for item in capabilities if item["capability"] == "proposal.needs_clarification")
        schema = state["slots_schema"]["properties"]["field_draft"]["properties"]["begin"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), {"summary", "result_kind", "mode"})
        props = schema["properties"]
        self.assertEqual(props["result_kind"]["enum"], ["form_fields", "form_changes"])
        self.assertEqual(props["mode"]["enum"], ["append"])
        self.assertEqual(props["request_intent"]["enum"], ["field_change"])
        self.assertEqual(set(props), {"summary", "title", "result_kind", "mode", "target", "request_intent"})

    async def test_repair_is_bounded_and_cannot_guess_ready(self):
        for second in (plain(), plain("field_addition"), {"capability": "proposal.no_change", "slots": {"summary": "完成"}}):
            context = self.context([plain("field_addition"), second])
            result = await self.agent.prepare_form_requirement(context)
            self.assertEqual(result["status"], "failed")
            self.assertEqual(context.native_capability.generate.await_count, 2)
            context.clarification.request.assert_not_awaited()

    async def test_missing_context_reports_without_repair(self):
        for key in ("currentSchema", "capabilities"):
            context = self.context([plain()])
            context.context.pop(key)
            result = await self.agent.prepare_form_requirement(context)
            self.assertEqual(result["error_code"], "form_guidance_host_context_missing")
            context.native_capability.generate.assert_awaited_once()

    async def test_v2_profile_context_repairs_unclassified_clarification_without_network_action_versions(self):
        from test_capability_profile import host

        context = self.context([])
        context.context = host()
        self.assertNotIn("supportedActionVersions", context.context)
        previous = {"status": "needs_clarification", "question": "具体要添加哪个字段？", "summary": "字段待定"}
        repaired = {**previous, "clarificationKind": "property"}
        outputs = [{"status": "completed", "output": {"form_proposal": item}}
                   for item in (previous, repaired)]
        with patch.object(self.agent, "generate_form_proposal", new=AsyncMock(side_effect=outputs)) as generate:
            result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["proposal"]["clarificationKind"], "property")
        self.assertEqual(generate.await_count, 2)

    def test_v2_profile_action_version_is_resolved_before_compiler_guard(self):
        from test_capability_profile import host, field_ir

        context = host()
        self.assertNotIn("supportedActionVersions", context)
        result = self.agent.compile_platform_proposal(field_ir(), context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)

    async def test_v2_field_clarification_compiles_after_business_confirmation(self):
        from test_capability_profile import host

        item = complete_candidate()
        item["slots"]["field_draft"]["begin"].pop("target")
        context = self.context([item])
        context.context = host()
        analysis = AsyncMock(return_value={"status": "completed", "output": {"requirement_scope": {
            "components": ["Input"], "properties": [], "node_ids": ["existing"]}}})
        with patch.object(self.agent, "analyze_requirements", analysis):
            result = await self.finish(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual(proposal["actionVersion"], "form_change_actions.v1")
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "联系人")
        context.native_capability.generate.assert_awaited_once()

    async def test_v2_restricted_field_clarification_preserves_unsupported_reason(self):
        from test_capability_profile import host, restrict

        item = complete_candidate()
        item["slots"]["field_draft"]["begin"].pop("target")
        context = self.context([item])
        context.context = restrict(host(), {"supportedPresentationKinds": []})
        analysis = AsyncMock(return_value={"status": "completed", "output": {"requirement_scope": {
            "components": ["Input"], "properties": [], "node_ids": ["existing"]}}})
        with patch.object(self.agent, "analyze_requirements", analysis):
            result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "unsupported", result)
        self.assertEqual(proposal["diagnostics"][0]["code"], "CHANGE_CONTRACT_UNSUPPORTED")
        self.assertNotIn("actions", proposal)
        self.assertNotIn("fieldGuidance", proposal)
        context.clarification.request_group.assert_not_awaited()

    async def test_property_and_scenario_not_routed_to_fields(self):
        from test_guidance import scenario
        for item in (plain("property"), plain("target"), scenario()):
            context = self.context([item])
            result = await self.agent.prepare_form_requirement(context)
            self.assertEqual(result["status"], "completed")
            self.assertNotIn("fieldGuidance", result["output"]["proposal"])
            context.native_capability.generate.assert_awaited_once()

    async def test_unclassified_property_repair_preserves_request(self):
        context = self.context([plain(), plain("property")])
        context.inputs = "给手机号字段添加一个校验规则"
        result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["output"]["proposal"]["clarificationKind"], "property")
        repair_input = context.native_capability.generate.await_args.kwargs["input_data"]["user_input"]
        self.assertEqual(repair_input["original_request"], context.inputs)
        self.assertNotIn("fieldGuidance", result["output"]["proposal"])

    async def test_invalid_repair_is_compiler_failure_without_another_attempt(self):
        item = complete_candidate()
        item["slots"]["field_draft"]["groups"][0]["options"][0]["patch"]["component_name"] = "Unknown"
        context = self.context([plain("field_addition"), item])
        result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(context.native_capability.generate.await_count, 2)
        context.clarification.request_group.assert_not_awaited()

    async def test_explicit_field_direct(self):
        context = self.context([])
        context.inputs = "添加手机号文本字段"
        async def generate(**kw):
            draft = complete_candidate()["slots"]["field_draft"]
            return kw["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": draft["begin"]},
                {"capability": "form.field.define", "slots": dict(draft["fields"][0], label="手机号", name="phone")},
            ]}, None)
        context.native_capability.generate.side_effect = generate
        result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["output"]["proposal"]["status"], "ready")
        context.native_capability.generate.assert_awaited_once()

    def test_full_semantics_switch_requires_explicit_residual_cleanup(self):
        item = complete_candidate()
        draft = item["slots"]["field_draft"]
        draft["fields"][0].update(component_name="SelectSingle", options=[{"label": "员工", "value": "employee"}])
        with self.assertRaisesRegex(ValueError, "非选项组件"):
            compile_items([item])
        for option in draft["groups"][0]["options"]:
            option["patch"]["unset"] = ["options"]
        proposal = compile_items([item])
        frozen = proposal["fieldGuidance"]
        field = slots._patch(frozen["fields"], frozen["groups"][0], frozen["groups"][0]["options"][0]["patch"])[0]
        self.assertNotIn("options", field)
        self.assertEqual(field["component_name"], "Input")
        for invalid in (["client_ref"], ["options", "options"], [123]):
            broken = deepcopy(item)
            broken["slots"]["field_draft"]["groups"][0]["options"][0]["patch"]["unset"] = invalid
            with self.assertRaises(ValueError):
                compile_items([broken])

    def test_complete_semantics_cannot_overlap_property_group(self):
        item = complete_candidate()
        draft = item["slots"]["field_draft"]
        draft["groups"][0]["options"][0]["patch"]["placeholder"] = "姓名"
        draft["groups"].append({"field": 0, "slot": "properties", "reason": "提示待定", "options": []})
        with self.assertRaisesRegex(ValueError, "同时修改"):
            compile_items([item])
