"""Complete structured work still uses the registered compiler and recovery seams."""
from copy import deepcopy
from unittest.mock import AsyncMock, patch

from test_capability_profile import host, restrict
from compiler_package import load_compiler_module
from workflow_fixtures import WorkflowTestCase, creation, fragment, item, plan, workflow


class DeterministicWorkTests(WorkflowTestCase):
    async def test_complete_structured_configuration_needs_only_the_planning_model(self):
        cases = [
            (item(properties=["required"], confirmed=[{"property": "required", "value": True}]),
             creation(required=True)),
            (item("property_changes", "原姓名", "Input", "existing", ["label"],
                  confirmed=[{"property": "label", "value": "学生姓名"}]),
             fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")),
            (item("form_config", None, None, None, ["columns"],
                  confirmed=[{"property": "columns", "value": 2}]),
             fragment("form.update_form_config", payload={"changes": {"columns": 2}})),
        ]
        for current, response in cases:
            with self.subTest(operation=current["operation"]):
                current["configuration_complete"] = True
                run = self.runner(plan(current), [response])
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                with patch.object(workflow, "compile_form_proposal", wraps=workflow.compile_form_proposal) as compile_ir:
                    for key in run.keys[1:]:
                        result = await self.run_step(run, key)
                        self.assertEqual(result["status"], "completed", result)
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
                self.assertEqual(len(run.calls), 1)
                self.assertGreaterEqual(compile_ir.call_count, 2)
                self.assertEqual(len(run.delivered), 1)

    async def test_description_and_current_value_queries_do_not_generate_configuration(self):
        for operation, prop, capability, status in (
            ("component_description", "placeholder", "form.component.describe", "no_change"),
            ("property_query", "placeholder", "form.property.query", "unsupported"),
        ):
            with self.subTest(operation=operation):
                current = item(operation, "原姓名", "Input", "existing", [prop])
                slots = {"component_name": "Input", "property": prop} if operation == "component_description" else {
                    "node_id": "existing", "property": prop}
                run = self.runner(plan(current, intent="other"), [fragment(capability, **slots)])
                result = await self.finish(run)
                self.assertEqual(result["output"]["form_proposal"]["status"], status, result)
                self.assertEqual(len(run.calls), 1)
                self.assertNotIn("actions", result["output"]["form_proposal"])

    async def test_missing_configuration_retains_semantic_generation_without_guessing(self):
        cases = [
            item(properties=["required"], configuration_complete=True),
            item(label="性别", component="Radio.Group", configuration_complete=True),
            item(properties=["placeholder"], confirmed=[{"property": "placeholder", "value": "请输入"}]),
        ]
        responses = [creation(required=True), creation(label="性别", component="Radio.Group",
            options=[{"label": "男", "value": "1"}, {"label": "女", "value": "2"}]), creation(placeholder="请输入")]
        for current, response in zip(cases, responses):
            with self.subTest(current=current):
                result, run = await self.run_workflow(plan(current), [response])
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
                self.assertEqual(len(run.calls), 2)
                if "required" not in current["properties"]:
                    self.assertNotIn("required", result["output"]["form_proposal"]["actions"][0]["payload"]["props"])

    def test_structured_fast_path_excludes_references_and_option_patches(self):
        build = load_compiler_module("structured_work").structured_entries
        for current, group, known in (
            (item("property_changes", node="existing", references=[{
                "node_id": "source", "property": "placeholder"}], configuration_complete=True),
             ["placeholder"], {"placeholder": "输入姓名"}),
            (item("property_changes", component="Radio.Group", node="existing", configuration_complete=True),
             ["options"], {"options": {"patches": []}}),
        ):
            with self.subTest(current=current):
                self.assertIsNone(build(current, group, 0, known))

    async def test_structured_creation_preserves_options_default_and_dependent_groups(self):
        options = [{"label": "甲", "value": "a"}, {"label": "乙", "value": "b"}]
        current = item(label="分类", component="Radio.Group", properties=["options", "defaultValue"],
            confirmed=[{"property": "options", "value": options}, {"property": "defaultValue", "value": "a"}],
            configuration_complete=True)
        result, run = await self.run_workflow(plan(current))
        output = result["output"]["form_proposal"]
        self.assertEqual(output["status"], "ready", result)
        props = output["actions"][0]["payload"]["props"]
        self.assertEqual([option["value"] for option in props["options"]], ["1", "2"])
        self.assertEqual(props["defaultValue"], "1")
        self.assertEqual(len(run.calls), 1)

    async def test_native_gap_replays_saved_structured_work_without_generation(self):
        class Waiting(Exception):
            pass

        current = item(properties=["required"], confirmed=[{"property": "required", "value": True}],
                       configuration_complete=True)
        # A compiler-discovered name collision must still use the native preflight seam.
        current["label"] = "原姓名"
        run = self.runner(plan(current), [])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original = deepcopy(run.step.inputs)
        run.step.clarification.request_group = AsyncMock(side_effect=Waiting())
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        prompt = deepcopy(run.step.clarification.request_group.await_args.kwargs)
        self.assertEqual(run.step.inputs, original)
        run.step.resume_metadata = {"clarification_key": prompt["key"]}
        run.step.clarification.request_group.side_effect = None
        run.step.clarification.request_group.return_value = {"kind": "group", "group_key": prompt["key"],
            "round": 1, "answers": {"component_01": {"kind": "selected", "selected_option_id": "add"}}}
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(len(run.delivered), 1)

    async def test_later_field_gap_restores_completed_structured_work_without_regeneration(self):
        class Waiting(Exception):
            pass

        run = self.runner(plan(
            item(label="电话", configuration_complete=True),
            item("property_changes", "原姓名", "Input", "existing", ["required"], configuration_complete=True)),
            [fragment("proposal.needs_clarification", summary="需要必填设置", question="原姓名字段必填吗？")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.clarification.request.side_effect = Waiting()
        for _ in range(2):
            with self.assertRaises(Waiting):
                await self.run_step(run, workflow.PROCESS_STEP)
            prompt = run.step.clarification.request.await_args.kwargs
            run.step.resume_metadata = {"clarification_key": prompt["key"]}
            self.assertEqual(len(run.calls), 2)
        run.step.clarification.request.side_effect = [{"kind": "text", "text": "必填"}]
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([action["action"] for action in proposal["actions"]], [
            "form.add_component", "form.apply_property_change"])
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(len(run.delivered), 1)

    async def test_waiting_structured_work_rechecks_authorization_before_replay(self):
        class Waiting(Exception):
            pass

        current = item(label="原姓名", configuration_complete=True)
        run = self.runner(plan(current), [])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.clarification.request_group = AsyncMock(side_effect=Waiting())
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        prompt = run.step.clarification.request_group.await_args.kwargs
        run.step.resume_metadata = {"clarification_key": prompt["key"]}
        run.step.context["nodePolicies"]["existing"]["canModify"] = False
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(len(run.calls), 1)
        self.assertFalse(run.delivered)
        self.assertEqual(run.step.clarification.request_group.await_count, 1)

    async def test_direct_ir_still_rejects_value_and_authorization_failures(self):
        for failure in ("value", "locked", "capability", "changed_authorization"):
            with self.subTest(failure=failure):
                context = host()
                value = "" if failure == "value" else "学生姓名"
                current = item("property_changes", "原姓名", "Input", "existing", ["label"],
                    confirmed=[{"property": "label", "value": value}], configuration_complete=True)
                if failure == "locked":
                    context["nodePolicies"]["existing"]["lockedProperties"] = ["label"]
                elif failure == "capability":
                    restrict(context, {"components": {"Input": {"properties": {"label": None}}}})
                run = self.runner(plan(current), [], context=context)
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                if failure == "changed_authorization":
                    run.step.context["nodePolicies"]["existing"]["canModify"] = False
                result = await self.run_step(run, workflow.PROCESS_STEP)
                if result["status"] == "completed":
                    for key in run.keys[2:]:
                        result = await self.run_step(run, key)
                output = result.get("output") or {}
                self.assertNotIn("actions", output.get("form_proposal", {}))
                self.assertNotEqual(output.get("form_proposal", {}).get("status"), "ready")
                self.assertEqual(len(run.calls), 1)

    async def test_cross_field_conflict_is_rejected_by_final_batch(self):
        currents = [item(label=label, name="same_name", configuration_complete=True) for label in ("姓名", "电话")]
        run = self.runner(plan(*currents), [])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(len(run.calls), 1)
        self.assertFalse(run.delivered)

    async def test_scoped_model_request_excludes_other_work_and_preserves_original_checkpoint(self):
        current = item(properties=["placeholder"])
        other = item(label="电话", configuration_complete=True)
        run = self.runner(plan(current, other, shared_requirements="保留字段原顺序。"), [creation(placeholder="请输入")])
        original = "姓名需占位提示；电话的独立原文不应重复发送" * 200
        run.step.inputs = original
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        data = run.step.inputs
        data["clarificationHistory"] = [
            {"question": "用途？", "text": "登记"},
            {"component": "component_01", "question": "提示？", "text": "请输入"},
            {"component": "component_02", "question": "电话？", "text": "仅电话独立回答"},
        ]
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        request = run.calls[1]
        self.assertFalse(request["include_conversation_context"])
        self.assertNotIn("user_input", request["input_data"])
        self.assertEqual(request["input_data"]["shared_requirements"], "保留字段原顺序。")
        self.assertEqual([entry["text"] for entry in request["input_data"]["clarification_history"]], ["登记", "请输入"])
        self.assertIsNone(request["input_data"]["host_context"]["proposalDraft"])
        self.assertEqual(data["original_input"], original)

    async def test_scoped_followup_keeps_its_answer_but_not_other_component_history(self):
        current = item("property_changes", "原姓名", "Input", "existing", ["label"],
                       confirmed=[{"property": "label", "value": "学生姓名"}])
        run = self.runner(plan(current, shared_requirements="只改标题。"), [
            fragment("proposal.needs_clarification", summary="需补充", question="标题是什么？"),
            fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")],
            answers=[{"kind": "text", "text": "学生姓名"}])
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        request = run.calls[-1]
        self.assertFalse(request["include_conversation_context"])
        self.assertEqual(request["input_data"]["clarification_answer"]["text"], "学生姓名")
        self.assertEqual(request["input_data"]["component_work"]["properties"], ["label"])
        self.assertNotIn("original_request", request["input_data"])
        self.assertNotIn("nativeAnswers", request["input_data"]["component_work"])

    async def test_revision_and_discussion_keep_full_selected_draft_and_current_authorization(self):
        proposal = load_compiler_module("proposal")
        for discussion in (False, True):
            with self.subTest(discussion=discussion):
                context = host()
                draft = proposal.compile_form_proposal({"plan_items": [
                    {"capability": "proposal.begin", "slots": {"summary": "新增电话", "request_intent": "field_change",
                        "mode": "append", "result_kind": "form_fields"}},
                    {"capability": "form.field.define", "slots": {"label": "电话", "name": "phone",
                        "client_ref": "phone", "component_name": "Input"}},
                ]}, context)["output"]["form_proposal"]
                context["proposalDraft"] = draft
                current = item("no_change", None, None) if discussion else item(
                    "property_changes", "电话", "Input", properties=["label"],
                    confirmed=[{"property": "label", "value": "联系电话"}], configuration_complete=True)
                response = fragment("proposal.no_change", summary="电话使用单行文本。", request_intent="other") if discussion else fragment(
                    "proposal.begin", summary="修改标题", result_kind="form_changes", mode="append", request_intent="field_change",
                    draft_revision={"proposal_id": draft["proposalId"], "updates": [{
                        "action_id": draft["actions"][0]["actionId"], "payload": {"props": {"label": "联系电话"}}}],
                        "remove_action_ids": []})
                run = self.runner(plan(current, intent="other" if discussion else "field_change",
                    base_proposal_id=draft["proposalId"], shared_requirements="保留其他建议。"), [response], context=context)
                before = deepcopy(run.step.context)
                result = await self.finish(run)
                output = result["output"]["form_proposal"]
                self.assertEqual(output["status"], "no_change" if discussion else "ready", result)
                self.assertEqual(len(run.calls), 2)
                self.assertTrue(run.calls[-1]["include_conversation_context"])
                self.assertEqual(run.calls[-1]["input_data"]["host_context"]["proposalDraft"], draft)
                self.assertEqual(run.step.context, before)
                if discussion:
                    self.assertNotIn("baseProposalId", output)
                    self.assertNotIn("actions", output)
                else:
                    self.assertEqual(output["actions"][0]["payload"]["props"]["name"], "phone")
                    self.assertEqual(output["actions"][0]["payload"]["props"]["label"], "联系电话")

    def test_normalization_copies_capabilities_once_and_never_caches_authorization(self):
        proposal = load_compiler_module("proposal")
        context = host()
        before = deepcopy(context)
        caps = context["capabilities"]
        copies = []
        def record(value):
            if value is caps:
                copies.append(value)
            return deepcopy(value)
        with patch.object(proposal, "deepcopy", side_effect=record):
            normalized = proposal.normalize_host_context(context)
        self.assertFalse(copies)
        normalized["capabilities"]["components"]["Input"]["create"]["supported"] = False
        self.assertEqual(context, before)
        restrict(context, {"components": {"Input": {"create": None}}})
        current = proposal.normalize_host_context(context)
        self.assertNotIn("create", current["capabilities"]["components"]["Input"])

    async def test_description_never_builds_configuration_model_view(self):
        current = item("component_description", None, "Input", properties=["placeholder"])
        run = self.runner(plan(current, intent="other"), [])
        with patch.object(workflow, "_visible_host", side_effect=AssertionError("not a configuration task")):
            result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "no_change", result)
        self.assertEqual(len(run.calls), 1)
