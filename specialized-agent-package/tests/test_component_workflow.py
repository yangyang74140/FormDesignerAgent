"""Mock SDK checkpoint runs using the real compact profile, not platform E2E."""
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from compiler_package import load_compiler_module
from test_capability_profile import host, policy, restrict, saved_dropdown_context

workflow = load_compiler_module("component_workflow")
proposal = load_compiler_module("proposal")


def plan(*items, intent="field_change", mode="append", **extra):
    return {"capability": "form.work.plan", "slots": {"summary": "本轮完整组件草稿。",
        "request_intent": intent, "mode": mode, "items": list(items),
        "clarification_required": bool(extra.get("question")), **extra}}


def item(operation="create", label="姓名", component="Input", node=None, properties=(), **extra):
    return {"operation": operation, "label": label, "component_name": component, "node_id": node,
            "requirements": f"配置{label or '当前组件'}，保留其余明确要求。", "properties": list(properties), "confirmed": [], **extra}


def fragment(capability, **slots):
    return {"plan_items": [{"capability": capability, "slots": slots}]}


def creation(label="姓名", component="Input", **extra):
    return fragment("form.field.define", label=label, component_name=component, **extra)


class ComponentWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def runner(self, work_plan, responses, *, context=None, answers=(),
               document_evidence=None, evidence_plan=None):
        builder = MagicMock()
        builder.pipeline_step.return_value = builder
        delivered = []

        async def deliver(step, proposal, diagnostics):
            delivered.append(deepcopy(proposal))
            await step.event_publisher("form.proposal.completed", {"proposal": proposal})
            return {"status": "completed", "output": {"form_proposal": proposal}, "diagnostics": diagnostics}

        keys = workflow.register_component_workflow(builder, domain_rule="仅处理表单业务。", deliver=deliver)
        registrations = {call.kwargs["key"]: call.kwargs for call in builder.pipeline_step.call_args_list}
        calls = []
        evidence_calls = []
        pending = iter(responses)

        async def generate(**kwargs):
            if kwargs["allowed_capabilities"][0]["capability"] == "form.requirements.evidence_plan":
                evidence_calls.append(kwargs)
                slots = evidence_plan or {"decision": "read_attachment",
                    "question": "读取当前任务指定的全部字段、选项和明确配置，保留原始来源与完整范围。"}
                if callable(slots):
                    slots = slots(kwargs)
                return kwargs["compiler"]({"capability": "form.requirements.evidence_plan",
                                           "slots": deepcopy(slots)}, None)
            calls.append(kwargs)
            capability = kwargs["allowed_capabilities"][0]["capability"]
            if capability == "form.work.plan" and (len(calls) == 1 or callable(work_plan)):
                ir = work_plan
            else:
                ir = next(pending)
            if callable(ir):
                ir = ir(kwargs)
            return kwargs["compiler"](deepcopy(ir), None)

        saved = {}
        async def save(*, run_id, pipeline_key, step_key, output):
            ref_id = f"checkpoint_{len(saved) + 1}"
            saved[ref_id] = json.loads(json.dumps(output, ensure_ascii=False))
            return {"ref_id": ref_id, "step_key": step_key, "schema_version": "v1"}
        async def load(*, run_id, pipeline_key, checkpoint):
            return deepcopy(saved[checkpoint["ref_id"]])

        step = SimpleNamespace(run_id="workflow-test-run", resume_metadata={},
            checkpoint_store=SimpleNamespace(save=save, load=load),
            inputs="新增姓名、性别字段；保持全部明确要求。", context=deepcopy(context or host()),
            native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)),
            clarification=SimpleNamespace(request=AsyncMock(side_effect=list(answers))),
            document_evidence=(SimpleNamespace(read=AsyncMock(return_value=document_evidence))
                               if document_evidence is not None else None),
            event_publisher=AsyncMock())
        return SimpleNamespace(keys=keys, registrations=registrations, calls=calls,
                               evidence_calls=evidence_calls, step=step, delivered=delivered)

    async def run_step(self, run, key):
        before = len(run.calls)
        result = await run.registrations[key]["handler"](run.step)
        if key == workflow.WORK_PLAN_STEP:
            self.assertLessEqual(len(run.calls) - before, 1, key)
        # Production checkpoints, unlike live Python closures, must survive JSON restoration.
        if result.get("status") == "completed":
            run.step.inputs = json.loads(json.dumps(result["output"], ensure_ascii=False))
        return result

    async def finish(self, run):
        for key in run.keys:
            result = await self.run_step(run, key)
            if key != run.keys[-1]:
                self.assertFalse(run.delivered, key)
                run.step.event_publisher.assert_not_awaited()
            if result.get("status") != "completed":
                return result
        return result

    def test_pipeline_progress_copy_uses_business_language(self):
        builder = MagicMock()
        builder.pipeline_step.return_value = builder
        workflow.register_component_workflow(builder, domain_rule="仅处理表单业务。", deliver=AsyncMock())
        registrations = {call.kwargs["key"]: call.kwargs for call in builder.pipeline_step.call_args_list}

        self.assertEqual(registrations[workflow.WORK_PLAN_STEP]["title"], "梳理本次表单需求")
        self.assertEqual(registrations[workflow.PROCESS_STEP]["title"], "整理字段配置")
        self.assertEqual(registrations[workflow.ASSEMBLE_STEP]["title"], "检查整份方案")
        self.assertEqual(registrations[workflow.FORM_PROPOSAL_STEP]["title"], "整理方案结果")
        self.assertEqual(registrations[workflow.PROCESS_STEP]["running_title"], "正在整理字段配置")
        self.assertEqual(registrations[workflow.ASSEMBLE_STEP]["completed_title"], "方案检查完成")
        self.assertTrue(all("骨架" not in entry["title"] and "子编排" not in entry["title"]
                            for entry in registrations.values()))

    async def test_serial_workflow_rejects_missing_step_result_without_masking_failure(self):
        for bad_result in (None, {"status": "completed", "output": None}):
            with self.subTest(bad_result=bad_result):
                run = self.runner(plan(item()), [creation(required=False)])
                planned = await self.run_step(run, workflow.WORK_PLAN_STEP)
                self.assertEqual(planned["status"], "completed", planned)
                with patch.object(workflow, "_advance_work", AsyncMock(return_value=bad_result)):
                    result = await run.registrations[workflow.PROCESS_STEP]["handler"](run.step)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "component_serial_work_invalid")
                self.assertIn("work步骤", result["summary"])
                self.assertFalse(run.delivered)
                run.step.event_publisher.assert_not_awaited()

    async def test_serial_workflow_propagates_failed_revision_without_reading_null_output(self):
        context = host()
        draft = proposal.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {
                "summary": "待确认字段", "result_kind": "form_fields",
                "mode": "append", "request_intent": "field_change"}},
            {"capability": "form.field.define", "slots": {
                "client_ref": "pending-name", "component_name": "Input",
                "label": "姓名", "name": "name", "required": False}},
        ]}, context)["output"]["form_proposal"]
        context["proposalDraft"] = draft
        run = self.runner(plan(item(), base_proposal_id=draft["proposalId"]),
                          [creation(required=False)], context=context)
        planned = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(planned["status"], "completed", planned)
        failure = {
            "status": "failed",
            "error_code": "DRAFT_ADDITIONS_INCOMPLETE",
            "summary": "本轮追加字段未完整生成。",
            "diagnostics": [{"code": "DRAFT_ADDITIONS_INCOMPLETE", "fieldLabel": "爱好"}],
            "output": None,
            "abort_run": False,
        }
        with patch.object(workflow, "_advance_work", AsyncMock(return_value=failure)):
            result = await run.registrations[workflow.PROCESS_STEP]["handler"](run.step)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], failure["error_code"])
        self.assertEqual(result["summary"], failure["summary"])
        self.assertIn(failure["diagnostics"][0], result["diagnostics"])
        self.assertTrue(result["abort_run"])
        self.assertFalse(run.delivered)
        run.step.event_publisher.assert_not_awaited()

    def test_progress_summaries_name_real_business_operation_and_status(self):
        previous = {"items": [{"itemId": "move-name", "operation": "form_actions", "label": "姓名",
                               "capability": "form.move_component", "completedGroups": 0, "status": "pending"}]}
        updated = {"items": [{"itemId": "move-name", "operation": "form_actions", "label": "姓名",
                              "capability": "form.move_component", "completedGroups": 1, "status": "complete"}]}
        self.assertEqual(workflow._work_summary(previous, updated), "正在处理“姓名”字段的位置调整。")
        for operation, capability, expected in (
            ("create", None, "已整理“学生姓名”字段配置；尚未创建。"),
            ("form_actions", "form.remove_component", "已整理“学生姓名”字段的删除方案；尚未删除。"),
            ("property_query", None, "已读取“姓名”字段的当前配置。"),
            ("no_change", None, "当前无需修改表单。"),
        ):
            changed_item = {"itemId": "task", "operation": operation, "label": "学生姓名" if operation != "property_query" else "姓名",
                            "completedGroups": 1, "status": "complete"}
            if capability:
                changed_item["capability"] = capability
            self.assertEqual(workflow._work_summary({"items": [{"itemId": "task", "operation": "pending"}]},
                {"items": [changed_item]}), expected)
        self.assertEqual(workflow._proposal_progress_summary({"status": "ready", "summary": "将“姓名”移动到表单最后。",
            "actions": [{"action": "form.move_component"}]}),
            "将“姓名”移动到表单最后。")
        self.assertEqual(workflow._proposal_progress_summary({"status": "ready", "summary": "将“姓名”改为“学生姓名”。",
            "actions": [{"action": "form.apply_property_change"}]}),
            "方案已通过检查，等待确认应用：将“姓名”改为“学生姓名”。")
        self.assertEqual(workflow._proposal_progress_summary({"status": "needs_clarification",
            "summary": "还需要补充信息。", "question": "姓名字段要使用哪种类型？"}),
            "还需要补充信息：姓名字段要使用哪种类型？ 画布未修改。")
        self.assertEqual(workflow._proposal_progress_summary({"status": "unsupported", "summary": "暂不支持移动字段。"}),
                         "暂不支持移动字段。 画布未修改。")
        self.assertEqual(workflow._proposal_progress_summary({"status": "no_change", "summary": "字段已在最后。"}),
                         "字段已在最后。")

    async def test_remove_uses_frozen_string_id_without_regenerating_or_rebinding_selection(self):
        node_id = "2127279368400142336"
        capability = "form.remove_component"
        for selection in ({}, {"nodeId": "existing"}):
            with self.subTest(selection=selection):
                context = host()
                context["selection"] = selection
                context["currentSchema"]["fields"].append({"id": node_id, "componentName": "Input",
                    "props": {"label": "学生姓名", "name": "student_name"}})
                context["nodePolicies"][node_id] = policy("Input")
                run = self.runner(plan(item("form_actions", "学生姓名", "Input", node_id,
                    capability=capability, requirements="删除学生姓名，不改其他字段。")),
                    [fragment(capability, payload={"node_id": node_id})], context=context)
                run.step.inputs = "删除学生姓名"
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
                self.assertEqual([a["action"] for a in proposal["actions"]], [capability])
                self.assertEqual(proposal["actions"][0]["payload"], {"nodeId": node_id})
                self.assertTrue(proposal["actions"][0]["display"]["selectedByDefault"])
                self.assertEqual(len(run.calls), 1)
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(run.step.context, context)

    async def test_remove_ambiguous_label_uses_answer_and_keeps_other_work(self):
        context = host()
        context["currentSchema"]["fields"].append({"id": "second", "componentName": "Input",
            "props": {"label": "原姓名", "name": "second_name"}})
        context["nodePolicies"]["second"] = policy("Input")
        run = self.runner(plan(item("form_actions", "原姓名", capability="form.remove_component"),
            item("property_changes", "原姓名", "Input", "existing", ["label"])),
            [fragment("form.property.change", node_id="existing", operation="set", property="label", value="姓名")],
            context=context, answers=[{"kind": "selected", "selected_option_id": "second"}])
        run.step.inputs = "删除原姓名，把第一个原姓名改为姓名"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([(a["action"], a["payload"]["nodeId"]) for a in proposal["actions"]],
            [("form.remove_component", "second"), ("form.apply_property_change", "existing")])
        run.step.clarification.request.assert_awaited_once()
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(len(run.delivered), 1)

    async def test_remove_rejects_missing_or_inconsistent_target_without_using_selection(self):
        for node_id in ("absent", "existing"):
            with self.subTest(node_id=node_id):
                run = self.runner(plan(item("form_actions", "学生姓名", "Input", node_id,
                    capability="form.remove_component")), [fragment("form.remove_component", payload={"nodeId": "existing"})])
                run.step.inputs = "删除学生姓名"
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)
                self.assertEqual(len(run.calls), 1)

    async def test_generic_lifecycle_does_not_retarget_model_deletion(self):
        context = host()
        context["currentSchema"]["fields"].append({"id": "second", "componentName": "Input",
            "props": {"label": "学生姓名", "name": "student_name"}})
        context["nodePolicies"]["second"] = policy("Input")
        run = self.runner(plan(item("form_actions", "学生姓名", "Input", "second")),
            [fragment("form.remove_component", payload={"nodeId": "existing"})], context=context)
        run.step.inputs = "删除学生姓名"
        result = await self.finish(run)
        self.assertEqual(result["error_code"], "component_fragment_scope_mismatch", result)
        self.assertFalse(run.delivered)
        self.assertEqual(len(run.calls), 2)

    async def test_remove_still_requires_host_component_authorization(self):
        run = self.runner(plan(item("form_actions", "原姓名", "Input", "existing", capability="form.remove_component")),
            [fragment("form.remove_component", payload={"nodeId": "existing"})],
            context=restrict(host(), {"components": {"Input": None}}))
        run.step.inputs = "删除原姓名"
        result = await self.finish(run)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertEqual(proposal["diagnostics"][0]["code"], "UNSUPPORTED_COMPONENT")
        self.assertNotIn("actions", proposal)
        self.assertEqual(len(run.calls), 1)

    async def test_missing_move_source_asks_before_preparing_a_new_field_at_form_end(self):
        run = self.runner(plan(item("form_actions", "姓名", "Input", capability="form.move_component"), target={"kind": "root"}),
            [creation("姓名", required=False)], answers=[{"kind": "selected", "selected_option_id": "create"}])
        run.step.inputs = "把姓名字段移动到表单最后"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["action"] for action in proposal["actions"]], ["form.add_component"])
        self.assertEqual(proposal["actions"][0]["payload"]["target"], {"kind": "root", "index": 1})
        question = run.step.clarification.request.call_args_list[0].kwargs["question"]
        self.assertIn("没有", question)
        self.assertIn("新增", question)
        self.assertEqual(len(run.step.context["currentSchema"]["fields"]), 1)

    async def test_missing_move_source_cancel_returns_no_actions_without_generating(self):
        run = self.runner(plan(item("form_actions", "姓名", "Input", capability="form.move_component")), [],
            answers=[{"kind": "selected", "selected_option_id": "cancel"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "no_change")
        self.assertNotIn("actions", result["output"]["form_proposal"])
        self.assertEqual(len(run.calls), 1)

    async def test_existing_field_already_last_returns_no_change_without_requesting_creation(self):
        context = host()
        context["nodePolicies"]["existing"]["canMove"] = True
        run = self.runner(plan(item("form_actions", "原姓名", "Input", capability="form.move_component")),
            [fragment("form.move_component", payload={"nodeId": "existing", "target": {"kind": "root"}})], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "no_change", proposal)
        self.assertNotIn("actions", proposal)
        run.step.clarification.request.assert_not_awaited()

    async def test_move_to_end_sees_nodes_after_source_in_model_view(self):
        context = host()
        context["currentSchema"]["fields"].append(
            {"id": "button", "componentName": "CustomButton", "componentCategory": "helper",
             "props": {"label": "提交", "description": "无需发送的无关配置"}})
        context["nodePolicies"]["existing"]["canMove"] = True
        original = deepcopy(context)

        def move_from_visible_order(request):
            fields = request["input_data"]["host_context"]["currentSchema"]["fields"]
            if fields[-1]["id"] == "existing":
                return fragment("proposal.no_change", summary="该字段已经位于表单最后，无需移动。")
            self.assertEqual([node["id"] for node in fields], ["existing", "button"])
            self.assertEqual(fields[-1]["componentCategory"], "helper")
            self.assertNotIn("description", fields[-1]["props"])
            self.assertEqual(set(request["input_data"]["host_context"]["nodePolicies"]), {"existing"})
            return fragment("form.move_component", payload={"nodeId": "existing", "target": {"kind": "root"}})

        run = self.runner(plan(item("form_actions", "原姓名", "Input", "existing",
            capability="form.move_component", requirements="将原姓名移动到整个表单最后"), target={"kind": "root"}),
            [move_from_visible_order], context=context)
        run.step.inputs = "将原姓名移动到表单最后"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"], {"nodeId": "existing", "target": {"kind": "root"}})
        self.assertEqual(context, original)

    async def test_reported_rating_move_keeps_complete_root_order_and_saved_identity(self):
        for capability in ("form.move_component", None):
            with self.subTest(capability=capability):
                context = host()
                context["currentSchema"]["fields"][0].update(componentName="Rating", props={
                    "label": "产品质量满意度", "name": "quality", "sourceFieldId": "stored-rating"})
                context["currentSchema"]["fields"].extend([
                    {"id": "note", "componentName": "Input", "props": {"label": "备注", "name": "note"}},
                    {"id": "button", "componentName": "CustomButton", "componentCategory": "helper",
                     "props": {"label": "提交"}}])
                context["nodePolicies"]["existing"]["canMove"] = True
                original = deepcopy(context)

                def move_from_visible_order(request):
                    fields = request["input_data"]["host_context"]["currentSchema"]["fields"]
                    if fields[-1]["id"] == "existing":
                        return fragment("proposal.no_change", summary="已经在最后")
                    self.assertEqual([node["id"] for node in fields], ["existing", "note", "button"])
                    return fragment("form.move_component", payload={"nodeId": "existing", "target": {"kind": "root"}})

                run = self.runner(plan(item("form_actions", "产品质量满意度", "Rating", "existing",
                    **({"capability": capability} if capability else {}),
                    requirements="将产品质量满意度移动到整个画布所有组件之后，不修改字段身份、绑定或配置"),
                    target={"kind": "root"}), [move_from_visible_order], context=context)
                run.step.inputs = "将【产品质量满意度】移动到最后"
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual([action["action"] for action in proposal["actions"]], ["form.move_component"])
                self.assertEqual(proposal["actions"][0]["payload"], {"nodeId": "existing", "target": {"kind": "root"}})
                self.assertEqual(context, original)
                run.step.clarification.request.assert_not_awaited()

    async def test_model_no_change_cannot_skip_explicit_movement_even_when_already_last(self):
        for already_last in (False, True):
            with self.subTest(already_last=already_last):
                context = host()
                context["nodePolicies"]["existing"]["canMove"] = True
                if not already_last:
                    context["currentSchema"]["fields"].append({"id": "button", "componentName": "CustomButton",
                        "componentCategory": "helper", "props": {"label": "提交"}})
                run = self.runner(plan(item("form_actions", "原姓名", "Input", "existing",
                    capability="form.move_component"), target={"kind": "root"}),
                    [fragment("proposal.no_change", summary="已经在最后")], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "component_fragment_scope_mismatch")
                self.assertTrue(result["abort_run"])
                self.assertFalse(run.delivered)

    async def test_single_relative_move_uses_planned_source_and_target_without_regeneration(self):
        context = host()
        context["currentSchema"]["fields"][0]["props"]["label"] = "客户姓名"
        context["currentSchema"]["fields"].append(
            {"id": "rating", "componentName": "Rating", "props": {"label": "评分", "name": "rating"}})
        context["nodePolicies"]["existing"]["canMove"] = True
        target = {"kind": "relative", "anchorNodeId": "rating", "position": "after"}
        request = "将客户姓名移动到评分后面"
        work = plan(item("form_actions", "客户姓名", "Input", "existing", capability="form.move_component",
                         requirements=request), target=target)
        run = self.runner(work, [fragment("form.move_component", payload={"nodeId": "rating", "target": target})],
                          context=context)
        run.step.inputs = request
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"] for action in proposal["actions"]], [{"nodeId": "existing", "target": target}])
        self.assertEqual(len(run.calls), 1)

    async def test_missing_planned_move_anchor_requires_answer_before_retargeting(self):
        context = host()
        context["currentSchema"]["fields"].append(
            {"id": "note", "componentName": "Input", "props": {"label": "备注", "name": "note"}})
        context["nodePolicies"]["existing"]["canMove"] = True
        target = {"kind": "relative", "anchorNodeId": "missing", "position": "after"}
        work = plan(item("form_actions", "原姓名", "Input", "existing", capability="form.move_component",
                         requirements="将原姓名移到评分后面"), target=target)
        replacement = fragment("form.move_component", payload={"nodeId": "existing",
            "target": {**target, "anchorNodeId": "note"}})
        run = self.runner(work, [replacement], context=context, answers=[{"kind": "text", "text": "改到备注之后"}])
        run.step.inputs = "将原姓名移到评分后面"
        result = await self.finish(run)
        run.step.clarification.request.assert_awaited_once()
        self.assertIn("目标字段", run.step.clarification.request.call_args.kwargs["question"])
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["actions"][0]["payload"]["target"]["anchorNodeId"], "note")

    async def test_planned_relative_move_still_checks_permission_and_current_order(self):
        for allowed, expected in ((False, "unsupported"), (True, "no_change")):
            with self.subTest(allowed=allowed):
                context = host()
                context["currentSchema"]["fields"].append(
                    {"id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone"}})
                context["nodePolicies"]["existing"]["canMove"] = allowed
                work = plan(item("form_actions", "原姓名", "Input", "existing", capability="form.move_component",
                                 requirements="将原姓名移到电话之前"),
                            target={"kind": "relative", "anchorNodeId": "phone", "position": "before"})
                run = self.runner(work, [], context=context)
                run.step.inputs = "将原姓名移到电话之前"
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], expected, proposal)
                self.assertNotIn("actions", proposal)
                self.assertEqual(len(run.calls), 1)

    async def test_existing_field_pure_move_retains_anchor_and_does_not_apply_in_agent(self):
        context = host()
        context["currentSchema"]["fields"].extend([
            {"id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone", "placeholder": "无需发送的无关配置"}},
            {"id": "note", "componentName": "Input", "props": {"label": "备注", "name": "note"}}])
        context["nodePolicies"]["existing"]["canMove"] = True
        original = deepcopy(context)
        def move_fragment(request):
            self.assertIn(workflow._MOVEMENT_RULE, request["prompt_rules"])
            self.assertEqual([node["id"] for node in request["input_data"]["host_context"]["currentSchema"]["fields"]], ["existing", "phone", "note"])
            self.assertNotIn("placeholder", request["input_data"]["host_context"]["currentSchema"]["fields"][1]["props"])
            return fragment("form.move_component", payload={"nodeId": "existing", "target": {
                "kind": "relative", "anchorNodeId": "note", "position": "before"}})
        run = self.runner(plan(item("form_actions", "原姓名", "Input", "existing", capability="form.move_component",
            references=[{"node_id": "note", "property": "label"}], requirements="姓名移到备注之前")),
            [move_fragment], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["target"]["anchorNodeId"], "note")
        self.assertEqual(proposal["summary"], "将“原姓名”移动到“备注”之前。")
        self.assertEqual(context, original)
        run.step.clarification.request.assert_not_awaited()

    async def test_multiple_moves_deliver_one_summary_with_each_fields_own_target(self):
        context = host()
        context["currentSchema"]["fields"].extend([
            {"id": key, "componentName": "Input", "props": {"label": label, "name": key}}
            for key, label in (("phone", "电话"), ("dept", "部门"), ("note", "备注"))])
        context["nodePolicies"]["existing"]["canMove"] = True
        context["nodePolicies"]["phone"] = {**policy("Input"), "canMove": True}
        after = {"kind": "relative", "anchorNodeId": "dept", "position": "after"}
        for target, destination, expected in (
            (after, "部门之后", "将“电话”、“原姓名”依次移动到“部门”之后。"),
            ({"kind": "root"}, "表单最后", "将“原姓名”移动到“部门”之后，“电话”移动到表单最后。"),
        ):
            with self.subTest(destination=destination):
                work = plan(item("form_actions", "原姓名", "Input", "existing", capability="form.move_component",
                                 requirements="原姓名移到部门之后"),
                            item("form_actions", "电话", "Input", "phone", capability="form.move_component",
                                 requirements=f"电话移到{destination}"))
                if target == after:
                    work["slots"]["target"] = after
                moves = [{"nodeId": "existing", "target": after}, {"nodeId": "phone", "target": target}]
                run = self.runner(work, [fragment("form.move_component", payload=move) for move in moves], context=context)
                run.step.inputs = f"先将原姓名移到部门之后，再将电话移到{destination}。"
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal, = run.delivered
                self.assertEqual([action["payload"] for action in proposal["actions"]], moves)
                self.assertEqual(proposal["summary"], expected)
                run.step.event_publisher.assert_awaited_once()
                run.step.clarification.request.assert_not_awaited()

    async def test_same_name_move_sources_require_native_selection_without_guessing_component(self):
        context = host()
        context["currentSchema"]["fields"].extend([
            {"id": "other_name", "componentName": "Input.TextArea", "props": {"label": "原姓名", "name": "other_name"}},
            {"id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone"}}])
        context["nodePolicies"]["existing"]["canMove"] = True
        context["nodePolicies"]["other_name"] = {**policy("Input.TextArea"), "canMove": True}
        run = self.runner(plan(item("form_actions", "原姓名", "Input", capability="form.move_component")),
            [fragment("form.move_component", payload={"nodeId": "other_name", "target": {"kind": "root"}})],
            context=context, answers=[{"kind": "selected", "selected_option_id": "other_name"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["nodeId"], "other_name")
        options = run.step.clarification.request.call_args_list[0].kwargs["options"]
        self.assertEqual([option["id"] for option in options], ["existing", "other_name"])
        self.assertEqual(context["currentSchema"]["fields"][1]["id"], "other_name")

    async def test_ambiguous_move_anchor_is_resolved_through_native_business_question(self):
        context = host()
        context["currentSchema"]["fields"].extend([
            {"id": "note_1", "componentName": "Input", "props": {"label": "备注", "name": "note_1"}},
            {"id": "note_2", "componentName": "Input", "props": {"label": "备注", "name": "note_2"}}])
        context["nodePolicies"]["existing"]["canMove"] = True
        run = self.runner(plan(item("form_actions", "原姓名", "Input", "existing", capability="form.move_component",
            references=[{"node_id": node, "property": "label"} for node in ("note_1", "note_2")])),
            [fragment("form.move_component", payload={"nodeId": "existing", "target": {
                "kind": "relative", "anchorLabel": "备注", "position": "after"}}),
             fragment("form.move_component", payload={"nodeId": "existing", "target": {
                "kind": "relative", "anchorNodeId": "note_2", "position": "after"}})],
            context=context, answers=[{"kind": "text", "text": "第二个备注字段之后"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["payload"]["target"]["anchorNodeId"], "note_2")
        self.assertEqual(run.step.clarification.request.await_count, 1)
        self.assertIn("目标字段", run.step.clarification.request.call_args.kwargs["question"])
        self.assertIn(workflow._MOVEMENT_RULE, run.calls[-1]["prompt_rules"])

    async def test_move_and_rename_planner_example_compiles_as_one_complete_batch(self):
        context = host()
        context["currentSchema"]["fields"][0]["props"]["label"] = "姓名"
        context["currentSchema"]["fields"].append(
            {"id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone"}})
        context["nodePolicies"]["existing"]["canMove"] = True

        def from_example(request):
            rules = "".join(request["prompt_rules"])
            example = deepcopy(request["examples"][0]["output"])
            for token in ("proposal.begin", "draft_revision", "plan_items", "form_changes", "form.property.change"):
                self.assertNotIn(token, json.dumps(example, ensure_ascii=False))
            self.assertIn("slots.target", rules)
            self.assertEqual(example["slots"]["target"], {"kind": "root"})
            source, = example["slots"]["items"]
            self.assertEqual(source["label"], "姓名")
            self.assertEqual(source["capability"], "form.move_component")
            self.assertEqual(source["properties"], ["label"])
            self.assertEqual(source["confirmed"], [{"property": "label", "value": "学生姓名"}])
            source["node_id"] = request["input_data"]["host_index"]["nodes"][0]["nodeId"]
            return example

        def generate(request):
            self.assertIn("slots.payload", "".join(request["prompt_rules"]))
            work = request["input_data"]["component_work"]
            result = fragment("form.move_component", payload={"nodeId": work["node_id"], "target": {"kind": "root"}})
            result["plan_items"] += fragment("form.property.change", node_id=work["node_id"],
                operation="set", property="label", value=work["confirmed"][0]["value"])["plan_items"]
            return result

        run = self.runner(from_example, [generate], context=context)
        run.step.inputs = "将【姓名】移动到最后并改名为学生姓名"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        move, rename = proposal["actions"]
        self.assertEqual(move["action"], "form.move_component")
        self.assertEqual(move["payload"], {"nodeId": "existing", "target": {"kind": "root"}})
        self.assertEqual(rename["action"], "form.apply_property_change")
        self.assertEqual(rename["payload"]["value"], "学生姓名")
        self.assertEqual(len(run.calls), 2)

    async def test_move_planning_rejects_misplaced_slots_with_safe_paths(self):
        for path, key, expected in [
            ((), "result_kind", "slots.result_kind"),
            (("items", 0), "target", "slots.items[0].target"),
            (("items", 0, "confirmed", 0), "operation", "slots.items[0].confirmed[0].operation"),
            (("target",), "nodeId", "slots.target.nodeId"),
            (("items", 0), "用户资料\n不应回显", "slots.items[0]"),
        ]:
            with self.subTest(key=key):
                ir = plan(item("form_actions", "姓名", "Input", "existing", ["label"], capability="form.move_component",
                    confirmed=[{"property": "label", "value": "学生姓名"}]), target={"kind": "root"})
                parent = ir["slots"]
                for part in path:
                    parent = parent[part]
                parent[key] = "不应回显的内容"
                run = self.runner(ir, [])
                result = await self.finish(run)
                self.assertEqual(result["error_code"], "component_work_plan_invalid")
                self.assertTrue(result["abort_run"])
                self.assertIn("form.work.plan." + expected, result["summary"])
                self.assertNotIn("不应回显", result["summary"])
                self.assertFalse(run.delivered)

    async def test_move_with_title_cannot_drop_either_requirement_and_become_a_partial_proposal(self):
        context = host()
        context["currentSchema"]["fields"].append({"id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone"}})
        context["nodePolicies"]["existing"]["canMove"] = True
        for response in (fragment("form.move_component", payload={"nodeId": "existing", "target": {"kind": "root"}}),
                         fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")):
            with self.subTest(response=response):
                run = self.runner(plan(item("form_actions", "原姓名", "Input", "existing", ["label"],
                    requirements="将姓名移至表单最后并改标题为学生姓名", capability="form.move_component")), [response], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertNotIn("form_proposal", result.get("output", {}))
                self.assertFalse(run.delivered)

    async def test_lifecycle_requested_properties_are_complete_for_semantic_and_raw_updates(self):
        context = host()
        context["currentSchema"]["fields"].append({"id": "phone", "componentName": "Input",
            "props": {"label": "电话", "name": "phone"}})
        context["nodePolicies"]["existing"]["canMove"] = True
        before = deepcopy(context)
        for capability in ("form.move_component", "form.update_component"):
            for complete in (False, True):
                with self.subTest(capability=capability, complete=complete):
                    if capability == "form.move_component":
                        response = fragment(capability, payload={"nodeId": "existing", "target": {"kind": "root"}})
                        response["plan_items"] += fragment("form.property.change", node_id="existing",
                            property="label", operation="set", value="学生姓名")["plan_items"]
                        if complete:
                            response["plan_items"] += fragment("form.property.change", node_id="existing",
                                property="placeholder", operation="set", value="请输入学生姓名")["plan_items"]
                    else:
                        changes = {"label": "学生姓名"}
                        if complete:
                            changes["placeholder"] = "请输入学生姓名"
                        response = fragment(capability, payload={"nodeId": "existing", "changes": changes})
                    requirements = "改名为学生姓名并将占位提示设为请输入学生姓名。"
                    if capability == "form.move_component":
                        requirements = "将姓名移至表单最后，并" + requirements
                    work = item("form_actions", "原姓名", "Input", "existing", ["label", "placeholder"],
                        capability=capability, requirements=requirements)
                    run = self.runner(plan(work), [response], context=context)
                    run.step.inputs = requirements
                    result = await self.finish(run)
                    if complete:
                        self.assertEqual(result["status"], "completed", result)
                        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
                        self.assertEqual(len(run.delivered), 1)
                    else:
                        self.assertEqual(result["status"], "failed", result)
                        diagnostic = next(entry for entry in result["diagnostics"]
                                          if entry["code"] == "FORM_COMPONENT_FRAGMENT_MISSING")
                        self.assertEqual(diagnostic["missingProperties"], ["placeholder"])
                        self.assertEqual(diagnostic["providedProperties"], ["label"])
                        self.assertFalse(run.delivered)
                    self.assertEqual(run.step.context, before)

    async def test_raw_options_coverage_preserves_compiler_restrictions_and_other_requirements(self):
        for properties in (["options"], ["options", "label"]):
            with self.subTest(properties=properties):
                context = saved_dropdown_context()
                before = deepcopy(context)
                work = item("form_actions", "原姓名", "SelectSingle", "existing", properties,
                    capability="form.update_component_options")
                run = self.runner(plan(work), [fragment("form.update_component_options", payload={
                    "nodeId": "existing", "options": [{"label": "甲", "value": "1"}, {"label": "乙", "value": "2"}]})],
                    context=context)
                result = await self.finish(run)
                if "label" in properties:
                    self.assertEqual(result["status"], "failed", result)
                    diagnostic = next(entry for entry in result["diagnostics"]
                                      if entry["code"] == "FORM_COMPONENT_FRAGMENT_MISSING")
                    self.assertEqual(diagnostic["missingProperties"], ["label"])
                    self.assertEqual(diagnostic["providedProperties"], ["options"])
                    self.assertFalse(run.delivered)
                else:
                    self.assertEqual(result["status"], "completed", result)
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "unsupported", proposal)
                    self.assertNotIn("actions", proposal)
                self.assertEqual(run.step.context, before)

    async def test_existing_field_move_and_title_change_share_one_component_and_final_batch(self):
        context = host()
        context["currentSchema"]["fields"].append({"id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone"}})
        context["nodePolicies"]["existing"]["canMove"] = True
        responses = [{"plan_items": [
            {"capability": "form.move_component", "slots": {"payload": {"nodeId": "existing", "target": {"kind": "root"}}}},
            {"capability": "form.property.change", "slots": {"node_id": "existing", "property": "label", "operation": "set", "value": "学生姓名"}},
        ]}]
        run = self.runner(plan(item("form_actions", "原姓名", "Input", "existing", ["label"],
            requirements="将姓名移至整个画布最后，并改标题为学生姓名。", capability="form.move_component")), responses, context=context)
        run.step.inputs = "将姓名移至表单最后，并改标题为学生姓名"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["action"] for action in proposal["actions"]], ["form.move_component", "form.apply_property_change"])
        self.assertEqual(context["currentSchema"]["fields"][0]["props"]["label"], "原姓名")
        run.step.clarification.request.assert_not_awaited()

    async def test_unsupported_move_does_not_veto_independent_title_change(self):
        context = saved_dropdown_context()
        context["currentSchema"]["fields"][0]["props"]["label"] = "总体满意度"
        original = deepcopy(context)
        rename = item("property_changes", "总体满意度", "SelectSingle", "existing", ["label"],
            requirements="将字段标题改为满意度，独立于位置调整。",
            confirmed=[{"property": "label", "value": "满意度"}])
        move = item("unsupported", "总体满意度", "SelectSingle", "existing", independent=True,
            requirements="将总体满意度移到表单最后；当前宿主未提供字段顺序调整能力。")
        for items in ((move, rename), (rename, move)):
            with self.subTest(order=[entry["operation"] for entry in items]):
                run = self.runner(plan(*items), [fragment("form.property.change", node_id="existing",
                    property="label", operation="set", value="满意度")], context=context)
                run.step.inputs = "把总体满意度移到表单最后，且标题叫满意度"
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                action, = proposal["actions"]
                self.assertEqual(action["action"], "form.apply_property_change")
                self.assertEqual(action["payload"]["property"], "label")
                self.assertEqual(action["payload"]["value"], "满意度")
                self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": "总体满意度"})
                self.assertIn("字段顺序调整能力", proposal["summary"])
                self.assertIn("未应用或保存", proposal["summary"])
                self.assertTrue(any("字段顺序调整能力" in diagnostic["message"]
                                    for diagnostic in proposal["diagnostics"]))
                self.assertEqual(len(run.calls), 2)
                for call in run.calls:
                    self.assertIn(workflow._INDEPENDENT_REQUIREMENTS_RULE, call["prompt_rules"])
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(context, original)

    async def test_property_group_does_not_reject_independent_move_in_original_request(self):
        rename = item("property_changes", "姓名", "Input", "existing", ["label"],
            requirements="把现有姓名字段的标题改为学生姓名。",
            confirmed=[{"property": "label", "value": "学生姓名"}])
        move = item("unsupported", "姓名", "Input", "existing", independent=True,
            requirements="把姓名字段移到表单最后；当前未授权移动。")
        context = host()
        context["currentSchema"]["fields"][0]["props"]["label"] = "姓名"
        original = deepcopy(context)
        def follow_property_scope_rules(request):
            self.assertEqual(request["input_data"]["user_input"], "把‘姓名’移到表单最后，且标题叫‘学生姓名’")
            self.assertEqual(request["input_data"]["component_work"]["requirements"], rename["requirements"])
            prompts = " ".join(request["prompt_rules"])
            if "若原需求还含新增、删除、移动" in prompts:
                return fragment("proposal.unsupported", code="OUT_OF_SCOPE_FIELD_MOVE",
                    summary="原需求还含移动，按已有属性范围规则整批拒绝，未单独交付标题修改。")
            self.assertIn("independently_unsupported", request["input_data"])
            self.assertEqual(request["input_data"]["independently_unsupported"][0]["requirements"], move["requirements"])
            self.assertIn("component_work", prompts)
            self.assertNotIn("完整变更使用proposal.begin", prompts)
            self.assertNotIn("必须且只能有一个proposal.*状态项目", prompts)
            self.assertNotIn("form.move_component", {entry["capability"] for entry in request["allowed_capabilities"]})
            return fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")
        run = self.runner(plan(rename, move), [follow_property_scope_rules], context=context)
        run.step.inputs = "把‘姓名’移到表单最后，且标题叫‘学生姓名’"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        action, = proposal["actions"]
        self.assertEqual(action["payload"]["value"], "学生姓名")
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": "姓名"})
        self.assertIn("当前未授权移动", proposal["summary"])
        run.step.clarification.request.assert_not_awaited()
        self.assertEqual(context, original)

    async def test_supported_creation_and_property_groups_do_not_inherit_whole_request_refusal(self):
        rename = item("property_changes", "原姓名", "Input", "existing", ["label"],
                      requirements="将标题改为学生姓名")
        def generate_property(request):
            prompts = " ".join(request["prompt_rules"])
            self.assertNotIn("若原需求还含新增、删除、移动", prompts)
            self.assertEqual(request["input_data"]["independently_unsupported"], [])
            return fragment("form.property.change", node_id="existing", property="label",
                            operation="set", value="学生姓名")
        run = self.runner(plan(item(label="备注"), rename), [creation("备注"), generate_property])
        run.step.inputs = "新增备注字段，并将原姓名标题改为学生姓名"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["action"] for action in proposal["actions"]],
                         ["form.add_component", "form.apply_property_change"])
        self.assertEqual(proposal["actions"][1]["payload"]["value"], "学生姓名")
        run.step.clarification.request.assert_not_awaited()

    async def test_independent_refusals_do_not_relax_atomic_or_node_validation(self):
        rename = item("property_changes", "原姓名", "Input", "existing", ["label"],
                      requirements="将标题改为新姓名")
        move = item("unsupported", "原姓名", "Input", "existing", independent=True,
                    requirements="当前未授权移动字段")
        change = fragment("form.property.change", node_id="existing", property="label", operation="set", value="新姓名")
        for scenario in ("all_unsupported", "atomic", "locked", "duplicate_write", "invalid_flag", "unknown_node"):
            with self.subTest(scenario=scenario):
                context = host()
                items, responses = [move, rename], [change]
                if scenario == "all_unsupported":
                    items, responses = [move], []
                elif scenario == "atomic":
                    items, responses = [{**move, "independent": False}], []
                elif scenario == "locked":
                    context["nodePolicies"]["existing"]["lockedProperties"] = ["label"]
                elif scenario == "duplicate_write":
                    items, responses = [move, rename, rename], []
                elif scenario == "invalid_flag":
                    items, responses = [{**rename, "independent": True}], []
                else:
                    items, responses = [{**move, "node_id": "missing"}, rename], []
                run = self.runner(plan(*items), responses, context=context)
                result = await self.finish(run)
                if scenario in {"duplicate_write", "invalid_flag", "unknown_node"}:
                    self.assertEqual(result["status"], "failed", result)
                    self.assertFalse(run.delivered)
                else:
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "unsupported", proposal)
                    self.assertNotIn("actions", proposal)
                    self.assertNotIn("presentation", proposal)
                    if scenario == "locked":
                        self.assertTrue(any(entry["code"] == "PROPERTY_READ_ONLY" for entry in proposal["diagnostics"]))

    async def test_independent_refusal_keeps_completed_work_across_native_wait(self):
        class Waiting(Exception):
            pass
        move = item("unsupported", "原姓名", "Input", "existing", independent=True,
                    requirements="移动暂不支持")
        run = self.runner(plan(move, item(), item(label="性别", component="SelectSingle")),
            [creation(required=True), creation("性别", "SelectSingle")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original = deepcopy(run.step.inputs)
        questions = []
        async def wait(**kwargs):
            questions.append(deepcopy(kwargs))
            raise Waiting()
        run.step.clarification.request.side_effect = wait
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(len(run.calls), 3)
        run.step.inputs = original
        run.step.resume_metadata = {"clarification_key": questions[0]["key"],
                                   "clarification_answer": {"kind": "text", "text": "甲、乙"}}
        run.step.clarification.request.side_effect = None
        run.step.clarification.request.return_value = run.step.resume_metadata["clarification_answer"]
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 2)
        self.assertIn("移动暂不支持", proposal["summary"])
        self.assertEqual(len(run.calls), 3)
        self.assertEqual(len(run.delivered), 1)

    async def test_independent_flag_cannot_discard_attachment_requirements(self):
        from test_excel_requirements import import_template_source
        move = item("unsupported", "原姓名", "Input", "existing", independent=True,
                    requirements="不能省略材料要求")
        run = self.runner(plan(move, intent="form_creation", excel_source=import_template_source()), [])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("附件材料须完整处理", result["summary"])
        self.assertFalse(run.delivered)

    async def test_uncertain_planned_component_does_not_block_independent_fields(self):
        issues = [{"component_index": 2, "reason": "无法确定使用手写签名还是普通文本。<script>alert(1)</script>",
                   "independent": True}]
        run = self.runner(plan(item(label="姓名"), item(label="申请人签字", component=None),
            item(label="联系电话"), component_issues=issues),
            [creation("姓名"), creation("联系电话")])

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         ["姓名", "联系电话"])
        self.assertIn("申请人签字", proposal["summary"])
        self.assertIn('<span style="color: #cf222e;">', proposal["summary"])
        self.assertIn("无法确定使用手写签名还是普通文本。&lt;script&gt;alert(1)&lt;/script&gt;", proposal["summary"])
        self.assertNotIn("<script>", proposal["summary"])
        self.assertTrue(any(issues[0]["reason"] in diagnostic["message"]
                            for diagnostic in proposal["diagnostics"]))
        self.assertEqual(len(run.calls), 3)
        run.step.clarification.request.assert_not_awaited()
        self.assertEqual(len(run.delivered), 1)

    async def test_document_component_uncertainties_are_reported_without_blocking_other_fields(self):
        issues = [
            {"component_index": 2, "reason": "无法确定手写签名还是普通文本。", "independent": True},
            {"component_index": 3, "reason": "未确定拆分哪些交接子字段。", "independent": True},
        ]
        source = {"status": "ready", "coverage_assessment": "complete",
            "fields": [{"field": {"label": label, **({"component_name": "Input"} if index == 0 else {})},
                        "source_text": label} for index, label in enumerate(["姓名", "申请人签字", "工作交接"])],
            "unsupported_requirements": []}
        run = self.runner(plan(intent="form_creation", document_source=source, component_issues=issues), [],
            document_evidence={"status": "ready", "coverage": {"complete": True},
                               "messages": [{"role": "assistant", "content": "姓名、申请人签字、工作交接"}]})
        run.step.inputs = "根据申请单.docx生成表单"

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["姓名"])
        for issue in issues:
            self.assertIn(issue["reason"], proposal["summary"])
        self.assertIn("申请人签字", proposal["summary"])
        self.assertIn("工作交接", proposal["summary"])
        run.step.clarification.request.assert_not_awaited()
        self.assertEqual(len(run.calls), 1)

    async def test_all_uncertain_components_report_every_reason_without_empty_ready(self):
        issues = [
            {"component_index": 1, "reason": "无法确定签字方式。", "independent": True},
            {"component_index": 2, "reason": "当前未登记此组件类型。", "independent": True},
        ]
        run = self.runner(plan(item(label="签字", component=None),
                               item(label="特殊标记", component="UnknownWidget"), component_issues=issues), [])

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", result)
        self.assertNotIn("actions", proposal)
        for issue in issues:
            self.assertIn(issue["reason"], proposal["summary"])
        self.assertEqual(len(run.calls), 1)
        run.step.clarification.request.assert_not_awaited()

    async def test_planning_issue_cannot_split_required_batch_or_bypass_existing_node(self):
        for extra in ({"require_all_components": True}, {"independent": False}, {"node": "existing"},
                      {"component_index": 3}, {"reason": "   "}):
            with self.subTest(extra=extra):
                issue = {"component_index": extra.get("component_index", 2),
                         "reason": extra.get("reason", "无法确定组件类型。"),
                         "independent": extra.get("independent", True)}
                run = self.runner(plan(item(label="姓名"),
                    item(label="签字", component=None, node=extra.get("node")),
                    component_issues=[issue], **({"require_all_components": True}
                                                if extra.get("require_all_components") else {})), [])

                result = await self.finish(run)

                if "node" in extra or "component_index" in extra or "reason" in extra:
                    self.assertEqual(result["status"], "failed", result)
                else:
                    self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
                    self.assertIn("不可拆分", result["output"]["form_proposal"]["summary"])
                self.assertFalse(result.get("output", {}).get("form_proposal", {}).get("actions"))
                self.assertEqual(len(run.calls), 1)

    async def test_xlsx_unknown_component_keeps_other_tables_and_original_material(self):
        from test_excel_requirements import import_template_source
        material = import_template_source()
        material["tables"][1]["rows"][1][3] = "未知专用组件"
        before = deepcopy(material)
        run = self.runner(plan(intent="form_creation", excel_source=material), [])
        run.step.inputs = {"excel_source": material}

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         ["示例：姓名", "性别", "公司名称", "示例：确认"])
        self.assertIn("工作内容", proposal["summary"])
        self.assertIn("未知专用组件", proposal["summary"])
        self.assertEqual(material, before)
        run.step.clarification.request.assert_not_awaited()

    async def test_json_unknown_component_does_not_allow_unsupported_configuration_or_missing_material(self):
        from test_json_requirements import source
        for gap in (None, "configuration", "incomplete"):
            with self.subTest(gap=gap):
                fields = [
                    {"componentName": "Input", "props": {"label": "姓名", "name": "person_name"}},
                    {"componentName": "UnknownWidget", "props": {"label": "专用标记", "name": "special"}},
                ]
                if gap == "configuration":
                    fields[1]["props"]["unknown_setting"] = True
                material = source({"fields": fields}, complete=gap != "incomplete")
                run = self.runner(plan(intent="form_creation", json_source=material), [])
                run.step.inputs = {"json_source": material}

                result = await self.finish(run)

                proposal = result["output"]["form_proposal"]
                if gap is None:
                    self.assertEqual(proposal["status"], "ready", result)
                    self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["姓名"])
                    self.assertIn("专用标记", proposal["summary"])
                    self.assertIn("UnknownWidget", proposal["summary"])
                else:
                    self.assertEqual(proposal["status"], "unsupported", result)
                    self.assertNotIn("actions", proposal)
                run.step.clarification.request.assert_not_awaited()

    async def test_component_issue_remains_frozen_across_an_unrelated_business_answer(self):
        issues = [{"component_index": 2, "reason": "未确定签字方式。", "independent": True}]
        items = [item(label="姓名"), item(label="签字", component=None)]
        run = self.runner(plan(*items, component_issues=issues, question="是否用于内部登记？"),
            [plan(*items, component_issues=issues), creation("姓名")],
            answers=[{"kind": "text", "text": "用于内部登记"}])

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["姓名"])
        self.assertIn(issues[0]["reason"], proposal["summary"])
        run.step.clarification.request.assert_awaited_once()

    async def test_json_flattening_answer_keeps_component_diagnostics_and_scope_authority(self):
        from test_json_requirements import source
        material = source({"fields": [
            {"componentName": "UnknownWidget", "props": {"label": "专用标记", "name": "special"}},
            {"componentName": "SectionGroup", "componentCategory": "container", "children": [
                {"componentName": "Input", "props": {"label": "姓名", "name": "person_name"}},
            ]},
        ]})
        confirmed = {**deepcopy(material), "flatten_nested": True}
        for allow in (False, True):
            with self.subTest(allow=allow):
                run = self.runner(plan(intent="form_creation", json_source=material),
                    [plan(intent="form_creation", json_source=confirmed)],
                    answers=[{"kind": "text", "text": "同意平级提取" if allow else "不同意，保留原结构"}])
                run.step.inputs = {"json_source": material}

                result = await self.finish(run)

                proposal = result["output"]["form_proposal"]
                if allow:
                    self.assertEqual(proposal["status"], "ready", result)
                    self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["姓名"])
                    self.assertIn("专用标记", proposal["summary"])
                    self.assertIn("UnknownWidget", proposal["summary"])
                else:
                    self.assertEqual(proposal["status"], "unsupported", result)
                    self.assertNotIn("actions", proposal)
                    self.assertEqual(proposal["diagnostics"][0]["code"], "JSON_FLATTEN_NOT_CONFIRMED")
                    self.assertEqual(len(run.calls), 1)
                run.step.clarification.request.assert_awaited_once()

    async def test_all_components_requirement_survives_business_and_json_scope_answers(self):
        from test_json_requirements import source
        for attachment in (False, True):
            with self.subTest(attachment=attachment):
                issue = {"component_index": 2, "reason": "未确定签字方式。", "independent": True}
                if attachment:
                    material = source({"fields": [{
                        "componentName": "SectionGroup", "componentCategory": "container", "children": [
                            {"componentName": "Input", "props": {"label": "姓名", "name": "person_name"}},
                            {"componentName": "UnknownWidget", "props": {"label": "签字", "name": "signature"}},
                        ],
                    }]})
                    initial = plan(intent="form_creation", json_source=material, require_all_components=True)
                    answer = "同意平级提取"
                    updated = plan(intent="form_creation", json_source={
                        **deepcopy(material), "flatten_nested": True,
                    })
                else:
                    items = [item(label="姓名"), item(label="签字", component=None)]
                    initial = plan(*items, require_all_components=True, question="是否用于内部登记？")
                    answer = "用于内部登记"
                    updated = plan(*items, component_issues=[issue])
                run = self.runner(initial, [updated], answers=[{"kind": "text", "text": answer}])
                if attachment:
                    run.step.inputs = {"json_source": material}

                result = await self.finish(run)

                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", result)
                self.assertNotIn("actions", proposal)
                self.assertIn("不可拆分", proposal["summary"])
                self.assertEqual(len(run.calls), 2)
                run.step.clarification.request.assert_awaited_once()

    async def test_independent_refusal_survives_business_clarification(self):
        move = item("unsupported", "原姓名", "Input", "existing", independent=True,
                    requirements="移动暂不支持")
        rename = item("property_changes", "原姓名", "Input", "existing", ["label"],
                      requirements="将标题改为新姓名")
        run = self.runner(plan(move, rename, question="标题是否改为新姓名？"),
            [plan(move, rename), fragment("form.property.change", node_id="existing", property="label",
                                        operation="set", value="新姓名")],
            answers=[{"kind": "text", "text": "是，改为新姓名"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertIn("移动暂不支持", proposal["summary"])
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_registered_pipeline_processes_only_requested_tasks_without_reserved_slots(self):
        run = self.runner(plan(item()), [creation()])
        self.assertEqual(run.keys, ["form_work_plan", "form_work_process", "form_work_assemble",
                                    "form.proposal.generate"])
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 1)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(len(run.delivered), 1)

    async def test_document_evidence_becomes_seeded_fields_and_reuses_the_existing_compiler(self):
        run = self.runner({
            "capability": "form.work.plan",
            "slots": {
                "summary": "依据请假申请单整理字段。",
                "request_intent": "field_change",
                "mode": "append",
                "items": [],
                "clarification_required": False,
                "document_source": {
                    "status": "ready",
                    "coverage_assessment": "complete",
                    "fields": [{
                        "field": {"label": "姓名", "component_name": "Input", "required": True},
                        "source_text": "姓名（必填）",
                        "location": "第1页表格第1行",
                    }],
                    "unsupported_requirements": [],
                },
            },
        }, [], document_evidence={
            "status": "complete",
            "reason_code": None,
            "coverage": {"complete": True},
            "messages": [{"role": "assistant", "content": "姓名（必填）"}],
        })
        run.step.context["nodePolicies"]["existing"]["canMove"] = True
        run.step.inputs = "根据上传的请假申请单.docx生成字段"
        result = await self.finish(run)

        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 1)
        self.assertEqual(run.step.document_evidence.read.await_count, 1)
        self.assertEqual(run.step.document_evidence.read.await_args.kwargs["question"],
                         "读取当前任务指定的全部字段、选项和明确配置，保留原始来源与完整范围。")
        self.assertEqual(len(run.evidence_calls), 1)
        plan_call = next(call for call in run.calls
                         if call["allowed_capabilities"][0]["capability"] == "form.work.plan")
        self.assertEqual(plan_call["input_data"]["document_evidence"]["coverage"], {"complete": True})
        self.assertFalse(plan_call.get("examples"))
        plan_schema = plan_call["allowed_capabilities"][0]["slots_schema"]
        self.assertIn("document_source", plan_schema["properties"])
        self.assertIn("document_source", plan_schema["required"])
        self.assertIn(workflow._MOVEMENT_RULE, plan_call["prompt_rules"])
        self.assertEqual(
            result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["label"], "姓名")

    async def test_parse_referenced_form_reads_evidence_without_repeating_the_filename(self):
        fields = [
            {"field": {"label": "姓名", "component_name": "Input", "required": True},
             "source_text": "姓名（必填）"},
            {"field": {"label": "请假原因", "component_name": "Input.TextArea"},
             "source_text": "请假原因"},
        ]
        source = {"status": "ready", "coverage_assessment": "complete",
                  "fields": fields, "unsupported_requirements": []}
        evidence = {"status": "complete", "reason_code": None, "coverage": {"complete": True},
                    "messages": [{"role": "assistant", "content": "姓名（必填）\n请假原因"}]}
        request = "解析当前 表单中的字段数据，生成表单"
        for user_input in (
            request,
            "解析当前\n表单中的字段数据，生成表单",
            "提取这张表格中的字段，创建表单",
            {"user_input": request, "task_plan": {"steps": ["解析附件并规划字段"]}},
        ):
            with self.subTest(user_input=user_input):
                run = self.runner(plan(intent="form_creation", document_source=source), [],
                                  document_evidence=evidence)
                run.step.inputs = deepcopy(user_input)
                original = deepcopy(run.step.context)
                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                                 ["姓名", "请假原因"])
                self.assertEqual(len(run.delivered), 1)
                self.assertEqual(len(run.calls), 1)
                self.assertEqual(run.calls[0]["input_data"]["document_evidence"], evidence)
                run.step.document_evidence.read.assert_awaited_once()
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(run.step.context, original)

    async def test_incomplete_document_evidence_compiles_verified_fields_as_partial_proposal(self):
        source = {"status": "ready", "coverage_assessment": "complete",
                  "fields": [
                      {"field": {"label": "姓名", "component_name": "Input"},
                       "source_text": "姓名"},
                      {"field": {"label": "联系电话", "component_name": "Input"},
                       "source_text": "联系电话"},
                  ], "unsupported_requirements": []}
        evidence = {"status": "ready", "reason_code": None,
                    "coverage": {"source_read_complete": False},
                    "messages": [{"role": "assistant", "content": "姓名\n联系电话"}]}
        run = self.runner(plan(intent="form_creation", document_source=source), [],
                          document_evidence=evidence)
        run.step.inputs = "解析报名文档并生成表单"

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(
            [action["payload"]["props"]["label"] for action in proposal["actions"]],
            ["姓名", "联系电话"])
        self.assertIn("可能不完整", proposal["summary"])
        self.assertIn("DOCUMENT_EVIDENCE_PARTIAL",
                      {diagnostic["code"] for diagnostic in proposal["diagnostics"]})

    async def test_parse_referenced_form_without_evidence_returns_material_diagnostic(self):
        for evidence in (None, {"status": "unavailable", "messages": []}):
            with self.subTest(evidence=evidence):
                run = self.runner(plan(), [], document_evidence=evidence)
                run.step.inputs = "解析当前 表单中的字段数据，生成表单"
                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)
                self.assertEqual(proposal["diagnostics"][0]["code"], "DOCUMENT_EVIDENCE_UNAVAILABLE")
                self.assertFalse(run.calls)
                run.step.clarification.request.assert_not_awaited()

    async def test_ordinary_requests_do_not_read_or_offer_document_sources(self):
        for request in ("新增姓名字段", "创建一个含姓名的学生表",
                        "分析当前画布的字段，生成表单配置建议",
                        "解析当前画布中的字段数据，生成表单"):
            with self.subTest(request=request):
                run = self.runner(plan(item()), [creation()],
                                  document_evidence={"status": "unavailable", "messages": []})
                run.step.inputs = {
                    "user_input": request,
                    "task_plan": {"steps": ["解析上传的请假申请单.docx并生成字段"]},
                    "tool_requirement_summary": {"document": "请假申请单.docx"},
                }
                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
                schema = run.calls[0]["allowed_capabilities"][0]["slots_schema"]
                self.assertNotIn("document_source", schema["properties"])
                self.assertNotIn("document_source", schema["required"])
                run.step.document_evidence.read.assert_not_awaited()

    async def test_plain_text_append_ignores_applied_run_attachment_context(self):
        fields = [item(label="交接人"), item(label="联系电话")]
        run = self.runner(plan(*fields), [creation("交接人"), creation("联系电话")],
                          document_evidence={"status": "partial", "messages": []})
        run.step.inputs = {
            "user_input": "追加交接人和联系电话",
            "intent_context": {},
            "task_plan": {"steps": ["解析请假申请单.docx并生成字段"]},
            "attachments": [{"filename": "请假申请单.docx"}],
            "document_evidence": {
                "status": "partial",
                "coverage": {"complete": False},
                "messages": [{"role": "assistant", "content": "上一轮请假申请单字段"}],
            },
        }

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal_result = result["output"]["form_proposal"]
        self.assertEqual(proposal_result["status"], "ready", proposal_result)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal_result["actions"]],
                         ["交接人", "联系电话"])
        self.assertEqual(len(run.evidence_calls), 0)
        self.assertEqual(len(run.delivered), 1)
        run.step.document_evidence.read.assert_not_awaited()

    async def test_model_document_source_does_not_authorize_evidence_reading(self):
        run = self.runner(plan(document_source={
            "status": "ready", "coverage_assessment": "complete",
            "fields": [{"field": {"label": "姓名", "component_name": "Input"},
                        "source_text": "模型自行声称的材料"}],
            "unsupported_requirements": [],
        }), [], document_evidence={"status": "complete", "messages": ["姓名"]})
        run.step.inputs = "新增姓名字段"

        result = await self.run_step(run, workflow.WORK_PLAN_STEP)

        self.assertEqual(result["status"], "failed", result)
        self.assertIn("本轮平台授权读取", result["summary"])
        run.step.document_evidence.read.assert_not_awaited()
        self.assertFalse(run.delivered)

    async def test_parsed_image_data_uses_plan_question_then_compiles_one_complete_proposal(self):
        parsed = {
            "表单名称": "设备报修单",
            "报修单号": None,
            "报修信息": [{"报修人": None, "联系电话": None}],
            "故障现象描述": None,
            "紧急程度": {"选项": ["一般", "紧急", "停机影响业务"], "已选": []},
            "维修记录": {"维修结果": {"选项": ["已修复", "待采购配件", "无法维修", "其他"], "已选": []}},
            "报修人签字": None,
        }
        question = "报修人签字作为普通文本填写，还是需要手写签名？"
        fields = [
            {"field": {"label": label, "component_name": component}, "source_text": label}
            for label, component in (
                ("报修单号", "Input"), ("报修人", "Input"), ("联系电话", "Input"),
                ("故障现象描述", "Input.TextArea"), ("紧急程度", "Radio.Group"),
                ("维修结果", "SelectSingle"), ("报修人签字", "Input"),
            )
        ]
        for entry, labels in ((fields[4], parsed["紧急程度"]["选项"]),
                              (fields[5], parsed["维修记录"]["维修结果"]["选项"])):
            entry["field"]["options"] = [{"label": label, "value": str(index)}
                                         for index, label in enumerate(labels, 1)]
            entry["source_text"] += "：" + "、".join(labels)
        initial = {"status": "needs_clarification", "coverage_assessment": "complete",
                   "fields": fields, "unsupported_requirements": [], "form_title": "设备报修单"}
        completed = {**deepcopy(initial), "status": "ready"}
        evidence = {"status": "complete", "reason_code": None, "coverage": {"complete": True},
                    "messages": [{"role": "assistant", "content": json.dumps(parsed, ensure_ascii=False)}]}
        for blank in (False, True):
            with self.subTest(blank=blank):
                context = host()
                if blank:
                    context["canvas"]["isBlank"] = True
                    context["currentSchema"]["fields"] = []
                    context["nodePolicies"] = {}
                    context["selection"] = {}
                original = deepcopy(context)
                mode = "replace_empty_form" if blank else "append"
                run = self.runner(plan(intent="form_creation", mode=mode,
                    document_source=initial, question=question, choices=["普通文本", "手写签名"]),
                    [plan(intent="form_creation", mode=mode, document_source=completed)],
                    context=context, answers=[{"kind": "selected", "selected_option_id": "choice-1"}],
                    document_evidence=evidence)
                run.step.inputs = "根据设备报修单.png的解析结果生成表单，只提取填写项，不还原纸张版式"

                planned = await self.run_step(run, workflow.WORK_PLAN_STEP)
                self.assertEqual(planned["status"], "completed", planned)
                self.assertEqual(planned["output"]["documentSource"]["question"], question)
                for key in run.keys[1:]:
                    result = await self.run_step(run, key)
                    self.assertEqual(result["status"], "completed", result)

                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["mode"], mode)
                self.assertEqual(proposal["presentation"]["title"], "设备报修单")
                actions = proposal["actions"]
                self.assertEqual([action["payload"]["props"]["label"] for action in actions],
                                 [entry["field"]["label"] for entry in fields])
                self.assertTrue(all(action["action"] == "form.add_component" for action in actions))
                for action in actions:
                    self.assertNotIn("required", action["payload"]["props"])
                    self.assertNotIn("defaultValue", action["payload"]["props"])
                for index in (4, 5):
                    self.assertEqual(actions[index]["payload"]["props"]["options"],
                                     fields[index]["field"]["options"])
                run.step.document_evidence.read.assert_awaited_once()
                run.step.clarification.request.assert_awaited_once()
                asked = run.step.clarification.request.await_args.kwargs
                self.assertEqual(asked["question"], question)
                self.assertEqual([choice["label"] for choice in asked["options"]], ["普通文本", "手写签名"])
                self.assertEqual(len(run.calls), 2)
                self.assertEqual(run.calls[0]["input_data"]["document_evidence"], evidence)
                replan = run.calls[1]["input_data"]
                self.assertEqual(replan["document_evidence"], evidence)
                self.assertEqual(replan["user_input"]["previous_plan"]["document_source"]["fields"], fields)
                self.assertEqual(replan["user_input"]["clarification_answer"]["text"], "普通文本")
                self.assertEqual(len(run.delivered), 1)
                self.assertEqual(run.step.context, original)

    async def test_complete_image_fields_skip_scope_questions_but_preserve_host_authorization(self):
        source = {"status": "ready", "coverage_assessment": "complete", "fields": [
            {"field": {"label": "报修人", "component_name": "Input"}, "source_text": "报修人："},
            {"field": {"label": "故障现象描述", "component_name": "Input.TextArea"},
             "source_text": "故障现象描述："},
        ], "unsupported_requirements": [], "form_title": "设备报修单"}
        for allowed in (True, False):
            with self.subTest(allowed=allowed):
                context = host()
                if not allowed:
                    restrict(context, {"actions": []})
                run = self.runner(plan(intent="form_creation", document_source=source), [],
                    context=context, document_evidence={"status": "complete", "coverage": {"complete": True},
                    "messages": [{"role": "assistant", "content": "报修人：\n故障现象描述："}]})
                run.step.inputs = "根据设备报修单.png生成表单，只提取填写项"

                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready" if allowed else "unsupported", proposal)
                if allowed:
                    self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                                     ["报修人", "故障现象描述"])
                else:
                    self.assertNotIn("actions", proposal)
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(len(run.calls), 1)
                self.assertEqual(len(run.delivered), 1)

    async def test_document_clarification_requires_a_real_nonblank_question(self):
        for question in (None, " \n\t"):
            with self.subTest(question=question):
                source = {"status": "needs_clarification", "coverage_assessment": "complete",
                          "fields": [], "unsupported_requirements": []}
                if question is not None:
                    source["question"] = question
                run = self.runner(plan(intent="form_creation", document_source=source), [],
                    document_evidence={"status": "complete", "coverage": {"complete": True},
                                       "messages": [{"role": "assistant", "content": "报修人签字："}]})
                run.step.inputs = "根据设备报修单.png生成表单"

                result = await self.run_step(run, workflow.WORK_PLAN_STEP)

                self.assertEqual(result["status"], "failed", result)
                self.assertIn("业务澄清问题", result["summary"])
                run.step.clarification.request.assert_not_awaited()
                self.assertFalse(run.delivered)

    async def test_incomplete_image_material_cannot_be_replaced_by_scope_clarification(self):
        question = "报修人签字作为普通文本填写吗？"
        source = {"status": "needs_clarification", "coverage_assessment": "complete",
                  "fields": [], "unsupported_requirements": []}
        run = self.runner(plan(intent="form_creation", document_source=source, question=question,
                               choices=["普通文本", "手写签名"]), [],
            document_evidence={"status": "partial", "coverage": {"complete": False},
                               "messages": [{"role": "assistant", "content": "报修人签字："}]})
        run.step.inputs = "根据设备报修单.png生成表单"

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertIn("不完整", proposal["summary"])
        self.assertNotIn("actions", proposal)
        run.step.clarification.request.assert_not_awaited()

    async def test_partial_document_evidence_with_verified_fields_generates_partial_proposal(self):
        run = self.runner({
            "capability": "form.work.plan",
            "slots": {
                "summary": "依据文档整理字段。",
                "request_intent": "field_change",
                "mode": "append",
                "items": [],
                "clarification_required": False,
                "document_source": {
                    "status": "ready",
                    "coverage_assessment": "complete",
                    "fields": [{
                        "field": {"label": "姓名", "component_name": "Input"},
                        "source_text": "姓名",
                    }],
                    "unsupported_requirements": [],
                },
            },
        }, [], document_evidence={
            "status": "partial",
            "reason_code": "coverage_incomplete",
            "coverage": {"complete": False},
            "messages": [{"role": "assistant", "content": "姓名"}],
        })
        run.step.inputs = "根据上传的申请单.docx生成字段"
        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["姓名"])
        self.assertIn("可能不完整", proposal["summary"])
        self.assertIn("DOCUMENT_EVIDENCE_PARTIAL",
                      {diagnostic["code"] for diagnostic in proposal["diagnostics"]})
        self.assertEqual(run.step.document_evidence.read.await_count, 1)

    async def test_document_refusal_names_each_blocking_requirement_in_final_answer(self):
        blockers = ["申请人签字：当前材料无法确定是手写签名还是普通文本。",
                    "工作交接：未确定是否拆分交接人和联系电话。"]
        for status in ("ready", "unsupported"):
            with self.subTest(status=status):
                reason = "仍需明确下列配置，不能按当前解释生成。"
                source = {"status": status, "coverage_assessment": "complete", "fields": [{
                    "field": {"label": "姓名", "component_name": "Input"}, "source_text": "姓名",
                }], "unsupported_requirements": blockers, "reason": reason}
                run = self.runner(plan(intent="form_creation", document_source=source), [],
                    document_evidence={"status": "complete", "coverage": {"complete": True},
                                       "messages": [{"role": "assistant", "content": "姓名、申请人签字、工作交接"}]})
                run.step.inputs = "解析请假申请单.docx并追加字段数据"

                result = await self.finish(run)

                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", result)
                self.assertNotIn("actions", proposal)
                for detail in [reason, *blockers]:
                    self.assertIn(detail, proposal["summary"])
                    self.assertTrue(any(detail in diagnostic["message"] for diagnostic in proposal["diagnostics"]))

    async def test_document_scope_answer_excludes_confirmed_requirements_not_selected_fields(self):
        labels = ["姓名", "工号", "部门", "职务", "联系电话", "入职日期", "请假类型",
                  "请假事由", "开始时间", "结束时间", "备注", "申请日期"]
        extra_labels = ["请假天数", "工作交接", "申请人签字"]
        blocker = "申请人签字：无法确定手写签名还是普通文本。"
        fields = [{"field": {"label": label, "component_name": "Input", "required": False},
                   "source_text": label + "（非必填）"}
                  for label in labels + extra_labels]
        source = {"status": "needs_clarification", "coverage_assessment": "complete", "fields": fields,
                  "unsupported_requirements": [blocker], "question": "是否只导入无歧义基础字段，其余暂不导入？"}
        answer = "只导入无歧义基础字段：" + "、".join(labels) + "；其余暂不导入"
        selected = deepcopy(source)
        selected.update(status="ready", fields=fields[:len(labels)],
                        excluded_requirements=[{"requirement": requirement, "clarification_answer": answer}
                                               for requirement in [*extra_labels, blocker]])
        selected.pop("question")
        for blank, initially_ready in ((False, False), (True, False), (False, True)):
            with self.subTest(blank=blank, initially_ready=initially_ready):
                context = host()
                if blank:
                    context["canvas"]["isBlank"] = True
                    context["currentSchema"]["fields"] = []
                    context["nodePolicies"] = {}
                    context["selection"] = {}
                initial = deepcopy(source)
                selected_source = deepcopy(selected)
                if initially_ready:
                    initial["status"] = "ready"
                    initial["unsupported_requirements"] = []
                    selected_source["unsupported_requirements"] = []
                    selected_source["excluded_requirements"].pop()
                mode = "replace_empty_form" if blank else "append"
                run = self.runner(plan(intent="form_creation", mode=mode,
                    document_source=initial, question=source["question"]),
                    [plan(intent="form_creation", mode=mode, document_source=selected_source)],
                    context=context, answers=[{"kind": "text", "text": answer}],
                    document_evidence={"status": "complete", "coverage": {"complete": True}, "messages": [
                        {"role": "assistant", "content": "请假申请单\n" + "\n".join(labels + extra_labels)}]})
                run.step.inputs = "解析请假申请单.docx并追加字段数据"

                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], labels)
                self.assertIn("暂不导入", proposal["summary"])
                for label in extra_labels:
                    self.assertIn(label, proposal["summary"])
                self.assertEqual(run.step.document_evidence.read.await_count, 1)
                self.assertEqual(len(run.calls), 2)
                self.assertEqual(len(run.delivered), 1)
                previous = run.calls[1]["input_data"]["user_input"]["previous_plan"]["document_source"]
                self.assertEqual(previous["unsupported_requirements"], initial["unsupported_requirements"])

    async def test_failed_generation_followup_is_readonly_without_reopening_document(self):
        for summary in ("申请人签字：当前不支持手写签名，未生成这批字段。",
                        "上一条结果仅记录有1项未支持，没有保留具体项，当前无法确定是哪一项。"):
            with self.subTest(summary=summary):
                run = self.runner(plan(item("no_change", None, None, requirements=summary), intent="other"),
                    [], document_evidence={"status": "complete", "messages": []})
                run.step.inputs = "是哪一项无法完整表达"

                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "no_change", proposal)
                self.assertEqual(proposal["summary"], summary)
                self.assertNotIn("actions", proposal)
                self.assertNotIn("baseProposalId", proposal)
                run.step.document_evidence.read.assert_not_awaited()
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(len(run.calls), 1)
                self.assertTrue(run.calls[0]["include_conversation_context"])
                prompts = " ".join(run.calls[0]["prompt_rules"])
                self.assertIn("上一轮表单结果解释", prompts)
                self.assertIn("当前无法确定", prompts)

    async def test_document_scope_exclusion_requires_real_answer_and_cannot_hide_missing_fields(self):
        for invalid in ("no_answer", "unknown_requirement", "omitted_field", "intermediate_omission",
                        "reintroduced"):
            with self.subTest(invalid=invalid):
                source = {"status": "needs_clarification", "coverage_assessment": "complete",
                    "fields": [{"field": {"label": label, "component_name": "Input"}, "source_text": label}
                               for label in ("姓名", "工号")],
                    "unsupported_requirements": ["申请人签字：不支持手写签名。"],
                    "question": "是否保留基础字段？"}
                updated = deepcopy(source)
                updated.update(status="ready", excluded_requirements=[{
                    "requirement": source["unsupported_requirements"][0], "clarification_answer": "基础字段保留"}])
                updated.pop("question")
                if invalid == "no_answer":
                    updated["excluded_requirements"][0]["clarification_answer"] = "伪造的回答"
                elif invalid == "unknown_requirement":
                    updated["excluded_requirements"][0]["requirement"] = "不存在的要求"
                elif invalid in {"omitted_field", "intermediate_omission"}:
                    updated["fields"].pop()
                    if invalid == "intermediate_omission":
                        updated.update(status="needs_clarification", question="姓名是否必填？")
                elif invalid == "reintroduced":
                    updated["excluded_requirements"][0]["requirement"] = "姓名"
                run = self.runner(plan(intent="form_creation", document_source=source),
                    [plan(intent="form_creation", document_source=updated)],
                    answers=[{"kind": "text", "text": "基础字段保留"}], document_evidence={
                        "status": "complete", "coverage": {"complete": True},
                        "messages": [{"role": "assistant", "content": "姓名、工号、申请人签字"}]})
                run.step.inputs = "解析请假申请单.docx并追加字段数据"
                result = await self.finish(run)
                if result["status"] == "completed":
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "unsupported", proposal)
                    self.assertNotIn("actions", proposal)
                else:
                    self.assertFalse(run.delivered)

    async def test_document_scope_answer_preserves_verified_fields_with_partial_coverage(self):
        source = {"status": "needs_clarification", "coverage_assessment": "complete",
            "fields": [{"field": {"label": label, "component_name": "Input"}, "source_text": label}
                       for label in ("姓名", "工号")],
            "unsupported_requirements": ["申请人签字：不支持手写签名。"],
            "question": "是否保留基础字段？"}
        updated = deepcopy(source)
        updated.update(status="ready", coverage_assessment="incomplete", excluded_requirements=[{
            "requirement": source["unsupported_requirements"][0], "clarification_answer": "基础字段保留"}])
        updated.pop("question")
        run = self.runner(plan(intent="form_creation", document_source=source),
            [plan(intent="form_creation", document_source=updated)],
            answers=[{"kind": "text", "text": "基础字段保留"}], document_evidence={
                "status": "complete", "coverage": {"complete": True},
                "messages": [{"role": "assistant", "content": "姓名、工号、申请人签字"}]})
        run.step.inputs = "解析请假申请单.docx并追加字段数据"

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["姓名", "工号"])
        self.assertIn("可能不完整", proposal["summary"])
        self.assertIn("暂不导入", proposal["summary"])
        self.assertIn("DOCUMENT_EVIDENCE_PARTIAL", {entry["code"] for entry in proposal["diagnostics"]})
        run.step.document_evidence.read.assert_awaited_once()
        run.step.clarification.request.assert_awaited_once()

    async def test_document_scope_exclusions_survive_pause_and_later_configuration_answer(self):
        blocker = "申请人签字：无法确定手写签名还是普通文本。"
        answer = "只保留姓名，申请人签字暂不导入"
        source = {"status": "needs_clarification", "coverage_assessment": "complete",
            "fields": [{"field": {"label": label, "component_name": "Input"}, "source_text": label}
                       for label in ("姓名", "申请人签字")],
            "unsupported_requirements": [blocker], "question": "是否暂不导入签字？"}
        narrowed = deepcopy(source)
        narrowed.update(fields=source["fields"][:1], unsupported_requirements=[],
            question="姓名是否必填？", excluded_requirements=[
                {"requirement": requirement, "clarification_answer": answer}
                for requirement in ("申请人签字", blocker)])
        run = self.runner(plan(intent="form_creation", document_source=source),
            [plan(intent="form_creation", document_source=narrowed)],
            answers=[{"kind": "text", "text": answer}, {"kind": "exhausted"}], document_evidence={
                "status": "complete", "coverage": {"complete": True},
                "messages": [{"role": "assistant", "content": "姓名、申请人签字"}]})
        run.step.inputs = "解析请假申请单.docx，追加字段"

        paused = await self.finish(run)

        proposal = paused["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "needs_clarification", paused)
        checkpoint = proposal["componentWork"]
        self.assertEqual(checkpoint["documentSource"]["excluded_requirements"], narrowed["excluded_requirements"])
        self.assertEqual(len(checkpoint["clarificationHistory"]), 1)
        final_source = deepcopy(narrowed)
        final_source.update(status="ready")
        final_source["fields"][0]["field"]["required"] = True
        final_source.pop("excluded_requirements")
        final_source.pop("question")
        resumed = self.runner(plan(intent="form_creation", document_source=final_source), [],
            answers=[{"kind": "text", "text": "姓名必填"}])
        resumed.step.inputs = {"resume_component_workflow": checkpoint}

        result = await self.finish(resumed)

        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        action, = result["output"]["form_proposal"]["actions"]
        self.assertEqual(action["payload"]["props"]["label"], "姓名")
        self.assertTrue(action["payload"]["props"]["required"])
        self.assertIn("申请人签字", result["output"]["form_proposal"]["summary"])
        self.assertEqual(len(resumed.calls), 1)
        self.assertEqual(len(resumed.calls[0]["input_data"]["user_input"]["clarification_history"]), 2)
        self.assertEqual(run.step.document_evidence.read.await_count, 1)

    async def test_parsed_xlsx_main_table_reads_evidence_and_preserves_excel_adapter(self):
        from test_excel_requirements import import_template_source
        workbook = import_template_source()
        main = workbook["tables"][0]
        main["rows"] = [
            ["回访单", f"主表字段{index}", f"visit_{index}", "单行文本", 200, ""]
            for index in range(1, 14)
        ] + [
            ["回访单", "客户类型", "customer_type", "单选框", "", "01:个人\n02:企业"],
            ["回访单", "回访日期", "visit_date", "日期", "", ""],
        ]
        selected = {**workbook, "tables": [main]}
        for request in ("只处理主表中的字段数据，生成一个表单",
                        "根据上传的表单设计器导入模版.xlsx文件生成表单"):
            with self.subTest(request=request):
                run = self.runner(plan(intent="form_creation", excel_source=selected), [],
                                  document_evidence={"status": "ready", "reason_code": None,
                                      "coverage": {"table_read_complete": True,
                                                   "supported_text_coverage_complete": False},
                                      "messages": [{"role": "assistant",
                                                    "content": json.dumps(workbook, ensure_ascii=False)}]})
                run.step.inputs = request
                original = deepcopy(run.step.context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                actions = proposal["actions"]
                self.assertEqual([action["payload"]["props"]["label"] for action in actions],
                                 [row[1] for row in main["rows"]])
                self.assertEqual([action["payload"]["props"]["name"] for action in actions],
                                 [row[2] for row in main["rows"]])
                self.assertEqual(actions[-2]["payload"]["props"]["options"],
                                 [{"label": "个人", "value": "01"}, {"label": "企业", "value": "02"}])
                self.assertEqual(actions[-1]["payload"]["componentName"], "DatePicker")
                self.assertEqual(len(run.calls), 1)
                self.assertEqual(len(run.delivered), 1)
                run.step.document_evidence.read.assert_awaited_once()
                self.assertEqual(run.calls[0]["input_data"]["document_evidence"]["coverage"],
                                 {"table_read_complete": True,
                                  "supported_text_coverage_complete": False})
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(run.step.context, original)

    async def test_supported_text_coverage_gap_applies_to_documents_but_not_complete_tables(self):
        attachment_evidence = load_compiler_module("attachment_evidence")
        evidence = {"status": "ready", "reason_code": None,
                    "coverage": {"table_read_complete": True,
                                 "supported_text_coverage_complete": False}}

        self.assertIsNone(attachment_evidence.evidence_source_gap(
            evidence, {"excel_source": {"status": "ready"}}))
        self.assertIsNotNone(attachment_evidence.evidence_source_gap(
            evidence, {"document_source": {"status": "ready"}}))

    async def test_scope_only_document_evidence_keeps_verified_fields_as_partial(self):
        attachment_evidence = load_compiler_module("attachment_evidence")
        evidence = {"status": "ready", "reason_code": None,
                    "coverage": {"status": "selected_scope_only"},
                    "messages": [{"role": "assistant", "content": "原姓名\n工号"}]}
        source = {"status": "ready", "coverage_assessment": "complete", "fields": [{
            "field": {"label": "原姓名", "component_name": "Input"}, "source_text": "原姓名",
        }, {
            "field": {"label": "工号", "component_name": "Input"}, "source_text": "工号",
        }], "unsupported_requirements": []}
        run = self.runner(plan(intent="field_change", document_source=source), [creation("工号")],
                          document_evidence=evidence)
        run.step.inputs = "解析报名文档并追加字段"
        self.conflict_group(run, "keep")

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["工号"])
        self.assertIn("只覆盖文档定位范围", proposal["summary"])
        self.assertIn("DOCUMENT_EVIDENCE_PARTIAL",
                      {diagnostic["code"] for diagnostic in proposal["diagnostics"]})
        run.step.clarification.request_group.assert_awaited_once()
        self.assertIsNotNone(attachment_evidence.evidence_source_gap(
            evidence, {"document_source": {"status": "ready", "fields": []}}))

    async def test_image_without_coverage_marker_yields_only_a_partial_confirmable_proposal(self):
        self.assertTrue(workflow.requests_document_evidence(
            "解析图片中的字段相关数据，并追加到表单中"))
        source = {"status": "ready", "coverage_assessment": "complete", "fields": [{
            "field": {"label": "报修单号", "component_name": "Input"},
            "source_text": "报修单号：________",
        }], "unsupported_requirements": []}
        evidence = {"status": "ready", "reason_code": None, "coverage": None,
                    "messages": [{"role": "assistant", "content": "设备报修单\n报修单号：________"}]}
        requests = (
            "解析这个图片中的字段，并追加到表单中",
            {"original_request": "解析这个文件中的字段，并追加到表单中",
             "attachments": [{"filename": "设备报修单.png"}]},
        )
        for request in requests:
            with self.subTest(request=request):
                run = self.runner(plan(intent="form_creation", document_source=source), [],
                                  document_evidence=evidence)
                run.step.inputs = request

                result = await self.finish(run)

                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", result)
                self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                                 ["报修单号"])
                self.assertIn("可能不完整", proposal["summary"])
                self.assertIn("DOCUMENT_EVIDENCE_PARTIAL",
                              {diagnostic["code"] for diagnostic in proposal["diagnostics"]})
                self.assertEqual(run.delivered[0]["actions"], proposal["actions"])
                plan_call = run.calls[0]
                self.assertFalse(plan_call["include_conversation_context"])
                self.assertNotIn(workflow._MOVEMENT_RULE, plan_call["prompt_rules"])

    async def test_explicit_xlsx_request_cannot_omit_material_or_guess_fields(self):
        for work_plan in (plan(intent="form_creation"), plan(item(), intent="form_creation")):
            with self.subTest(items=work_plan["slots"]["items"]):
                run = self.runner(work_plan, [], document_evidence={
                    "status": "ready", "coverage": {"table_read_complete": True},
                    "messages": [{"role": "assistant", "content": "主表字段：姓名"}]})
                run.step.inputs = "只处理主表中的字段数据，生成一个表单"
                result = await self.run_step(run, workflow.WORK_PLAN_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertIn("XLSX", result["summary"])
                self.assertNotIn("骨架不能为空", result["summary"])
                schema = run.calls[0]["allowed_capabilities"][0]["slots_schema"]
                self.assertIn("excel_source", schema["required"])
                self.assertFalse(run.delivered)

    async def test_unavailable_xlsx_with_empty_items_returns_material_diagnostic(self):
        for complete in (False, None):
            with self.subTest(complete=complete):
                from test_excel_requirements import source
                material = (source(complete=False) if complete is False else
                            {"status": "unavailable", "request_intent": "form_creation",
                             "question": "平台未提供主表的完整原生解析内容，不能提取字段。"})
                run = self.runner(plan(intent="form_creation", excel_source=material), [])
                run.step.inputs = {"original_request": "根据上传的Excel文件，仅处理主表字段生成表单",
                                   "excel_source": material}
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)
                self.assertIn(proposal["diagnostics"][0]["code"],
                              {"EXCEL_CONTENT_INCOMPLETE", "EXCEL_SOURCE_UNAVAILABLE"})
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(len(run.calls), 1)

    async def test_evidence_query_is_model_generated_from_the_task_and_scope(self):
        from test_excel_requirements import source
        request = "根据报名表.xlsx，只导入主表，不处理子表；保留真实必填和选项。"
        query = "报名表.xlsx主表的完整字段定义有哪些？读取全部定义行、选项与必填，排除子表。"
        evidence = {"status": "ready", "reason_code": None,
                    "coverage": {"table_read_complete": True},
                    "messages": [{"role": "assistant", "content": "字段名称：姓名；类型：单行文本"}]}
        run = self.runner(plan(intent="form_creation", excel_source=source()), [],
            document_evidence=evidence, evidence_plan={"decision": "read_attachment", "question": query})
        run.step.inputs = request

        result = await self.finish(run)

        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(run.evidence_calls[0]["input_data"]["user_request"], request)
        self.assertTrue(run.evidence_calls[0]["include_conversation_context"])
        run.step.document_evidence.read.assert_awaited_once_with(question=query)
        self.assertEqual(run.calls[0]["input_data"]["document_evidence"], evidence)
        self.assertTrue(run.calls[0]["include_conversation_context"])
        self.assertEqual(run.step.native_capability.generate.await_count, len(run.calls) + 1)

    async def test_generic_request_with_current_xlsx_attachment_reads_excel_evidence(self):
        from test_excel_requirements import source
        evidence = {"status": "ready", "reason_code": None,
                    "coverage": {"table_read_complete": True},
                    "messages": [{"role": "assistant", "content": "字段名称：姓名；类型：单行文本"}]}
        run = self.runner(plan(intent="form_creation", excel_source=source()), [],
            document_evidence=evidence,
            evidence_plan={"decision": "read_attachment", "question": "读取本轮xlsx附件中的完整工作表和表格内容。"})
        run.step.inputs = {"user_input": "解析这个文件",
                           "task_plan": {"steps": ["解析附件"]},
                           "attachments": [{"filename": "活动报名表模板.xlsx"}]}

        result = await self.finish(run)

        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.evidence_calls), 1)
        self.assertEqual(
            run.evidence_calls[0]["allowed_capabilities"][0]["slots_schema"]["properties"]["decision"]["enum"],
            ["read_attachment"])
        run.step.document_evidence.read.assert_awaited_once()
        self.assertIn("excel_source", run.calls[0]["allowed_capabilities"][0]["slots_schema"]["required"])

    async def test_inline_material_decision_skips_attachment_read_but_keeps_compilation(self):
        for user_input in (
            "根据文件里的字段生成表单，完整内容已粘贴：姓名，单行文本。",
            {"text": "根据文件里的字段生成表单，完整内容已粘贴。",
             "content": [{"type": "text", "text": "姓名，单行文本。"}]},
        ):
            with self.subTest(user_input=user_input):
                run = self.runner(plan(item()), [creation()],
                    document_evidence={"status": "unavailable", "messages": []},
                    evidence_plan={"decision": "use_inline", "inline_text": "姓名，单行文本。"})
                run.step.inputs = user_input

                result = await self.finish(run)

                self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
                self.assertEqual(len(run.evidence_calls), 1)
                run.step.document_evidence.read.assert_not_awaited()

    async def test_leave_docx_inline_misclassification_reads_authorized_evidence_before_planning(self):
        leave_types = ["事假", "病假", "年休假", "调休", "婚假", "产假／陪产假", "丧假", "其他"]
        originals = [
            ("编号", "Input", "编号："),
            ("姓名", "Input", "姓　　名"),
            ("工号", "Input", "工　　号"),
            ("部门", "Input", "部　　门"),
            ("职务", "Input", "职　　务"),
            ("联系电话", "Input", "联系电话"),
            ("入职日期", "DatePicker", "入职日期"),
            ("请假类型", "SelectSingle", "请假类型 " + " ".join("□ " + name for name in leave_types)),
            ("请假事由", "Input.TextArea", "请假事由"),
            ("开始时间", "DatePicker", "开始时间 年 月 日"),
            ("结束时间", "DatePicker", "结束时间 年 月 日"),
            ("请假天数", "NumberPicker", "请假天数 共计 天"),
            ("交接人", "Input", "工作交接 交接人： 联系电话："),
            ("交接联系电话", "Input", "工作交接 交接人： 联系电话："),
            ("备注", "Input.TextArea", "备　　注"),
        ]
        source = {"status": "ready", "coverage_assessment": "complete", "form_title": "请假申请单",
                  "fields": [{"field": {"label": label, "component_name": component},
                              "source_text": text} for label, component, text in originals],
                  "unsupported_requirements": []}
        source["fields"][7]["field"]["options"] = [
            {"label": name, "value": str(index)} for index, name in enumerate(leave_types, 1)]
        evidence = {"status": "ready", "reason_code": None, "coverage": {"source_read_complete": True},
                    "messages": [{"role": "assistant", "content": "请假申请单\n" +
                                  "\n".join(text for _, _, text in originals)}]}
        question = "读取请假申请单.docx的完整填写项、8个请假类型选项及工作交接中的交接人和联系电话，保留顺序和来源。"
        for inline in (None, "从历史附件摘要看到的内容"):
            with self.subTest(inline=inline):
                def evidence_plan(request):
                    if request["input_data"]["require_attachment"]:
                        return {"decision": "read_attachment", "question": question}
                    return {"decision": "use_inline", **({"inline_text": inline} if inline else {})}
                run = self.runner(plan(intent="form_creation", document_source=source), [],
                                  document_evidence=evidence, evidence_plan=evidence_plan)
                run.step.inputs = "解析该文档，并生成表单数据"
                original_context = deepcopy(run.step.context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                                 [label for label, _, _ in originals])
                self.assertEqual(proposal["actions"][7]["payload"]["props"]["options"],
                                 source["fields"][7]["field"]["options"])
                self.assertTrue(all("required" not in action["payload"]["props"] for action in proposal["actions"]))
                self.assertEqual(len(run.evidence_calls), 2)
                self.assertEqual(len(run.calls), 1)
                self.assertEqual(len(run.delivered), 1)
                run.step.document_evidence.read.assert_awaited_once_with(question=question)
                self.assertEqual(run.calls[0]["input_data"]["document_evidence"], evidence)
                self.assertEqual(run.step.context, original_context)
                run.step.clarification.request.assert_not_awaited()

    async def test_unverified_inline_document_requires_read_and_compiles_partial_evidence(self):
        for evidence in (None, {"status": "unavailable", "reason_code": "DOCUMENT_EVIDENCE_NO_CANDIDATE",
                                "coverage": None, "messages": []},
                         {"status": "ready", "coverage": {"source_read_complete": False},
                          "messages": [{"role": "assistant", "content": "姓名"}]}):
            with self.subTest(evidence=evidence):
                def evidence_plan(request):
                    return ({"decision": "read_attachment", "question": "读取请假申请单.docx的全部填写项。"}
                            if request["input_data"]["require_attachment"] else {"decision": "use_inline"})
                source = {"status": "ready", "coverage_assessment": "complete",
                          "fields": [{"field": {"label": "姓名", "component_name": "Input"}, "source_text": "姓名"}],
                          "unsupported_requirements": []}
                run = self.runner(plan(intent="form_creation", document_source=source), [],
                                  document_evidence=evidence, evidence_plan=evidence_plan)
                run.step.inputs = "解析该文档，并生成表单数据"
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                if evidence and evidence.get("status") == "ready":
                    self.assertEqual(proposal["status"], "ready", proposal)
                    self.assertEqual(len(proposal["actions"]), 1)
                    self.assertIn("可能不完整", proposal["summary"])
                else:
                    self.assertEqual(proposal["status"], "unsupported", proposal)
                    self.assertNotIn("actions", proposal)
                self.assertEqual(len(run.evidence_calls), 2)
                run.step.clarification.request.assert_not_awaited()

    async def test_inline_document_proof_does_not_accept_an_internal_plan_or_a_filename(self):
        inputs = [
            {"user_input": "解析该文档，并生成表单数据",
             "task_plan": {"content": "姓名，单行文本。"},
             "attachments": [{"filename": "请假申请单.docx"}]},
            {"text": "解析该文档，并生成表单数据",
             "messages": [{"role": "assistant", "content": "姓名，单行文本。"}]},
            "解析请假申请单.docx，并生成表单数据",
            "解析请假 申请单.docx，并生成表单数据",
            {"content": [{"role": "assistant", "content": "姓名，单行文本。"}],
             "text": "解析该文档，并生成表单数据"},
            {"content": [{"type": "file", "text": "姓名，单行文本。"}],
             "text": "解析该文档，并生成表单数据"},
        ]
        for user_input, inline in ((inputs[0], "姓名，单行文本。"),
                                  (inputs[1], "姓名，单行文本。"),
                                  (inputs[2], "请假申请单.docx"),
                                  (inputs[3], "请假 申请单.docx"),
                                  (inputs[4], "姓名，单行文本。"),
                                  (inputs[5], "姓名，单行文本。")):
            with self.subTest(user_input=user_input, inline=inline):
                def evidence_plan(request):
                    return ({"decision": "read_attachment", "question": "读取请假申请单.docx的完整填写项。"}
                            if request["input_data"]["require_attachment"] else
                            {"decision": "use_inline", "inline_text": inline})
                run = self.runner(plan(item()), [], document_evidence={"status": "unavailable", "messages": []},
                                  evidence_plan=evidence_plan)
                run.step.inputs = user_input
                result = await self.finish(run)
                self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
                self.assertEqual(len(run.evidence_calls), 2)
                run.step.document_evidence.read.assert_awaited_once()
                self.assertFalse(run.calls)

    async def test_inline_evidence_correction_is_bounded_and_does_not_ignore_invalid_queries(self):
        invalid = [
            {"decision": "use_inline", "inline_text": "姓名，单行文本。"},
            {"decision": "read_attachment"},
            {"decision": "read_attachment", "question": "   "},
            {"decision": "read_attachment", "question": "问" * 4001},
        ]
        for correction in invalid:
            with self.subTest(correction=correction["decision"], question=correction.get("question", "")[:10]):
                def evidence_plan(request):
                    return correction if request["input_data"]["require_attachment"] else {"decision": "use_inline"}
                run = self.runner(plan(item()), [], document_evidence={"status": "ready", "messages": []},
                                  evidence_plan=evidence_plan)
                run.step.inputs = "解析请假申请单.docx，并生成表单数据"

                result = await self.finish(run)

                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "form_evidence_plan_invalid")
                self.assertEqual(len(run.evidence_calls), 2)
                run.step.document_evidence.read.assert_not_awaited()
                self.assertFalse(run.calls)
                self.assertFalse(run.delivered)

    async def test_inline_evidence_correction_rechecks_context_before_reading(self):
        for change_on_attempt in (1, 2):
            with self.subTest(change_on_attempt=change_on_attempt):
                def evidence_plan(request):
                    if len(run.evidence_calls) == change_on_attempt:
                        run.step.context["target"]["revision"] = "changed"
                    return ({"decision": "read_attachment", "question": "读取请假申请单.docx的全部填写项。"}
                            if request["input_data"]["require_attachment"] else {"decision": "use_inline"})
                run = self.runner(plan(item()), [], document_evidence={"status": "ready", "messages": []},
                                  evidence_plan=evidence_plan)
                run.step.inputs = "解析请假申请单.docx，并生成表单数据"

                result = await self.finish(run)

                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "document_evidence_context_stale")
                self.assertEqual(len(run.evidence_calls), change_on_attempt)
                run.step.document_evidence.read.assert_not_awaited()
                self.assertFalse(run.calls)
                self.assertFalse(run.delivered)

    async def test_invalid_evidence_query_stops_before_reading_or_form_planning(self):
        for query in ("   ", "问" * 4001):
            with self.subTest(length=len(query)):
                run = self.runner(plan(item()), [], document_evidence={"status": "ready", "messages": []},
                    evidence_plan={"decision": "read_attachment", "question": query})
                run.step.inputs = "根据报名表.xlsx生成表单"

                result = await self.run_step(run, workflow.WORK_PLAN_STEP)

                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "form_evidence_plan_invalid")
                run.step.document_evidence.read.assert_not_awaited()
                self.assertFalse(run.calls)
                self.assertFalse(run.delivered)

    async def test_evidence_plan_failure_preserves_error_without_reading_or_generating(self):
        run = self.runner(plan(item()), [], document_evidence={"status": "ready", "messages": []})
        run.step.inputs = "根据报名表.xlsx生成表单"
        run.step.native_capability.generate.side_effect = None
        run.step.native_capability.generate.return_value = {
            "status": "failed", "error_code": "NATIVE_GENERATION_FAILED", "summary": "证据规划失败。",
        }

        result = await self.finish(run)

        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "NATIVE_GENERATION_FAILED")
        self.assertTrue(result["abort_run"])
        run.step.document_evidence.read.assert_not_awaited()
        self.assertFalse(run.calls)
        self.assertFalse(run.delivered)

    async def test_evidence_read_error_or_cancellation_is_not_a_generation_fallback(self):
        from asyncio import CancelledError
        for error in (RuntimeError("附件读取失败"), CancelledError()):
            with self.subTest(error=type(error).__name__):
                run = self.runner(plan(item()), [], document_evidence={})
                run.step.inputs = "根据报名表.xlsx生成表单"
                run.step.document_evidence.read.side_effect = error

                with self.assertRaises(type(error)):
                    await self.run_step(run, workflow.WORK_PLAN_STEP)

                self.assertFalse(run.calls)
                self.assertFalse(run.delivered)

    async def test_real_table_coverage_cannot_be_overridden_by_model_complete_flag(self):
        from test_excel_requirements import source
        for coverage in (
            {"table_read_complete": False},
            {"table_read_complete": True, "source_parse_truncated": True},
            {"table_read_complete": True, "table_structure_truncated": True},
            {"table_read_complete": True, "table_sample_only": True},
            {"future_coverage_state": "unknown"},
        ):
            with self.subTest(coverage=coverage):
                run = self.runner(plan(intent="form_creation", excel_source=source()), [],
                    document_evidence={"status": "ready", "reason_code": None,
                        "coverage": coverage,
                        "messages": [{"role": "assistant", "content": "姓名，单行文本"}]})
                run.step.inputs = "根据字段说明.xlsx生成表单"

                result = await self.finish(run)

                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", result)
                self.assertNotIn("actions", proposal)
                run.step.clarification.request.assert_not_awaited()
                run.step.document_evidence.read.assert_awaited_once()
                self.assertEqual(run.calls[0]["input_data"]["document_evidence"]["coverage"], coverage)

    async def test_table_samples_only_supply_types_for_a_complete_data_table_header(self):
        from test_excel_requirements import data_source
        run = self.runner(plan(intent="form_creation", excel_source=data_source()), [],
            document_evidence={"status": "ready", "reason_code": None,
                "coverage": {"table_read_complete": True, "table_sample_only": True},
                "messages": [{"role": "assistant", "content": "完整表头：姓名、年龄；记录仅供类型参考"}]})
        run.step.inputs = "根据数据表.xlsx的完整表头生成字段"

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        for action in proposal["actions"]:
            for key in ("required", "options", "defaultValue"):
                self.assertNotIn(key, action["payload"]["props"])

    async def test_json_attachment_uses_evidence_and_the_existing_json_compiler(self):
        from test_json_requirements import source
        material = source({"fields": [{"componentName": "Input",
                                      "props": {"label": "姓名", "name": "person_name"}}]})
        run = self.runner(plan(intent="form_creation", json_source=material), [],
            document_evidence={"status": "ready", "reason_code": None,
                "coverage": {"source_read_complete": True},
                "messages": [{"role": "assistant", "content": [{
                    "type": "text", "text": "字段.json\n```json\n" + material["content"] + "\n```",
                }]}]})
        run.step.inputs = "根据上传的字段.json生成表单"

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["name"], "person_name")
        run.step.document_evidence.read.assert_awaited_once()
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(len(run.delivered), 1)

    async def test_json_evidence_cannot_be_rewritten_or_reduced_to_a_nested_object(self):
        from test_json_requirements import source
        material = source({"fields": [{"componentName": "Input",
                                      "props": {"label": "姓名", "name": "person_name"}}]})
        for text in (
            material["content"].replace("姓名", "电话"),
            json.dumps({"data": json.loads(material["content"])}, ensure_ascii=False),
            "[" + material["content"] + "]",
        ):
            with self.subTest(text=text):
                run = self.runner(plan(intent="form_creation", json_source=material), [],
                    document_evidence={"status": "ready", "reason_code": None,
                        "coverage": {"source_read_complete": True},
                        "messages": [{"role": "assistant", "content": text}]})
                run.step.inputs = "根据上传的字段.json生成表单"

                result = await self.finish(run)

                self.assertEqual(result["status"], "failed", result)
                self.assertIn("完整原文不一致", result["summary"])
                self.assertFalse(run.delivered)

    async def test_table_limit_reason_cannot_be_overridden_by_complete_coverage(self):
        from test_excel_requirements import source
        for reason in ("TABLE_READ_FIELD_SPEC_TOO_LARGE", "TABLE_READ_LIMIT_EXCEEDED",
                       "DOCUMENT_EVIDENCE_NO_CANDIDATE"):
            with self.subTest(reason=reason):
                run = self.runner(plan(intent="form_creation", excel_source=source()), [],
                    document_evidence={"status": "ready", "reason_code": reason,
                        "coverage": {"table_read_complete": True},
                        "messages": [{"role": "assistant", "content": "姓名，单行文本"}]})
                run.step.inputs = "根据字段说明.xlsx生成表单"

                result = await self.finish(run)

                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", result)
                self.assertNotIn("actions", proposal)
                run.step.clarification.request.assert_not_awaited()

    async def test_sheet_ambiguity_asks_then_rereads_once_with_the_real_answer(self):
        from test_excel_requirements import import_template_source
        material = import_template_source()
        material["tables"] = material["tables"][:1]
        evidence = {"status": "ready", "reason_code": None,
            "coverage": {"table_read_complete": True},
            "messages": [{"role": "assistant", "content": json.dumps(material, ensure_ascii=False)}]}
        run = self.runner(plan(intent="form_creation", excel_source=material), [],
            document_evidence=evidence, answers=[{"kind": "text", "text": "仅导入主表"}])
        run.step.inputs = "根据导入表.xlsx生成表单"
        run.step.document_evidence.read.side_effect = [
            {"status": "unavailable", "reason_code": "TABLE_READ_SHEET_SELECTION_REQUIRED",
             "coverage": {"available_sheet_names": ["主表", "明细表"]}, "messages": [],
             "references": ["attachment-1"], "artifact_identities": [{"file_name": "导入表.xlsx"}]},
            evidence,
        ]

        result = await self.finish(run)

        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        run.step.clarification.request.assert_awaited_once()
        self.assertIn("主表", run.step.clarification.request.await_args.kwargs["question"])
        self.assertIn("明细表", run.step.clarification.request.await_args.kwargs["question"])
        question = run.step.clarification.request.await_args.kwargs["question"]
        self.assertNotIn("上传", question)
        self.assertEqual(run.step.document_evidence.read.await_count, 2)
        self.assertEqual(len(run.evidence_calls), 2)
        resumed = run.evidence_calls[1]
        self.assertTrue(resumed["input_data"]["require_attachment"])
        scope_context = resumed["input_data"]["user_request"]["attachment_scope_context"]
        self.assertEqual(scope_context["references"], ["attachment-1"])
        self.assertEqual(scope_context["artifact_identities"], [{"file_name": "导入表.xlsx"}])
        self.assertEqual(resumed["input_data"]["user_request"]["clarification_answer"]["text"], "仅导入主表")
        self.assertEqual(resumed["allowed_capabilities"][0]["slots_schema"]["properties"]["decision"]["enum"],
                         ["read_attachment"])
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(len(run.delivered), 1)

    async def test_sheet_scope_resume_keeps_xlsx_source_for_generic_document_request(self):
        from test_excel_requirements import import_template_source
        material = import_template_source()
        material["tables"] = material["tables"][:1]
        run = self.runner(plan(intent="form_creation", excel_source=material), [],
            document_evidence={"status": "ready", "reason_code": None,
                "coverage": {"table_read_complete": True},
                "messages": [{"role": "assistant", "content": json.dumps(material, ensure_ascii=False)}]})
        run.step.inputs = {
            "original_request": "解析当前文档中的数据，并追加到表单中",
            "evidence_scope_pending": True,
            "attachment_scope_context": {
                "references": ["attachment-1"],
                "artifact_identities": [{"file_name": "调整版-表单设计器导入模版.xlsx"}],
            },
            "attachment_scope_question": "请选择工作表范围。",
            "clarification_answer": {"question": "请选择工作表范围。", "text": "主表"},
        }

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        schema = run.calls[0]["allowed_capabilities"][0]["slots_schema"]
        self.assertIn("excel_source", schema["required"])
        self.assertIn("excel_source", schema["properties"])
        self.assertNotIn("json_source", schema["properties"])
        self.assertNotIn("document_source", schema["properties"])

    async def test_sheet_ambiguity_without_visible_sheets_explains_file_issue_without_empty_choices(self):
        run = self.runner(plan(item()), [], document_evidence={})
        run.step.inputs = "解析导入表.xlsx并生成表单"
        run.step.document_evidence.read.return_value = {
            "status": "unavailable", "reason_code": "TABLE_READ_SHEET_SELECTION_REQUIRED",
            "coverage": {"available_sheet_names": []}, "messages": [],
            "references": ["attachment-1"],
            "artifact_identities": [{"file_name": "导入表.xlsx"}],
        }

        result = await self.run_step(run, workflow.WORK_PLAN_STEP)

        self.assertEqual(result["status"], "completed", result)
        question = result["output"]["question"]
        self.assertIn("没有可读取的可见工作表", question)
        self.assertNotIn("请选择", question)
        self.assertNotIn("上传", question)
        self.assertEqual(result["output"]["attachmentEvidence"]["artifact_identities"],
                         [{"file_name": "导入表.xlsx"}])
        self.assertFalse(run.delivered)

    async def test_sheet_scope_reread_failure_never_uses_the_old_evidence(self):
        run = self.runner(plan(item()), [], document_evidence={}, answers=[{"kind": "text", "text": "主表"}])
        run.step.inputs = "根据导入表.xlsx生成表单"
        run.step.document_evidence.read.side_effect = [
            {"status": "unavailable", "reason_code": "TABLE_READ_SHEET_SELECTION_REQUIRED",
             "coverage": {"available_sheet_names": ["主表", "明细表"]}, "messages": []},
            {"status": "failed", "reason_code": "DOCUMENT_EVIDENCE_DENIED", "coverage": {}, "messages": []},
        ]

        result = await self.finish(run)

        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", result)
        self.assertNotIn("actions", proposal)
        self.assertFalse(run.calls)
        self.assertEqual(run.step.document_evidence.read.await_count, 2)

    async def test_empty_business_plan_asks_original_question_before_generating_fields(self):
        question = "这份表单用于哪类登记？"
        def planning(request):
            user_input = request["input_data"]["user_input"]
            return (plan(item(), intent="form_creation") if isinstance(user_input, dict)
                    and "clarification_answer" in user_input else
                    plan(intent="form_creation", question=question, choices=["回访登记", "员工登记"]))
        run = self.runner(planning, [creation()], answers=[{"kind": "text", "text": "回访登记"}])
        run.step.inputs = "生成一个登记表单"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(run.step.clarification.request.await_args.kwargs["question"], question)
        run.step.clarification.request.assert_awaited_once()
        self.assertEqual(len(run.calls), 3)
        self.assertEqual(len(run.delivered), 1)

    async def test_excel_upload_component_is_not_an_xlsx_requirement_source(self):
        run = self.runner(plan(item(label="资料", component="Upload")),
                          [creation("资料", "Upload")],
                          document_evidence={"status": "unavailable", "messages": []})
        run.step.inputs = "新增上传附件字段，允许上传Excel文件"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        run.step.document_evidence.read.assert_not_awaited()
        run.step.clarification.request.assert_not_awaited()

    async def test_previous_plan_cannot_authorize_xlsx_material_or_an_empty_new_plan(self):
        for work_plan, expected in ((plan(item()), "ready"), (plan(), None)):
            with self.subTest(items=work_plan["slots"]["items"]):
                run = self.runner(work_plan, [creation()] if expected else [])
                run.step.inputs = {
                    "original_request": "新增姓名字段",
                    "previous_plan": {"summary": "根据Excel字段说明生成表单",
                                      "excel_source": {"status": "ready"}},
                }
                result = await self.finish(run)
                if expected:
                    self.assertEqual(result["output"]["form_proposal"]["status"], expected, result)
                else:
                    self.assertEqual(result["status"], "failed", result)
                    self.assertFalse(run.delivered)

    async def test_number_range_plan_loads_the_authorized_compound_property(self):
        for case in ("authorized", "read_only", "changed_bound"):
            with self.subTest(case=case):
                context = host()
                node = context["currentSchema"]["fields"][0]
                node.update(componentName="NumberPicker", props={"label": "年龄", "name": "age"})
                context["nodePolicies"]["existing"] = policy("NumberPicker")
                if case == "changed_bound":
                    context["currentSchema"]["fields"][0]["saved"] = True
                    context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-number"
                    context["nodePolicies"]["existing"]["saved"] = True
                if case == "read_only":
                    context["nodePolicies"]["existing"]["allowedProperties"].remove("numericRange")
                context["resolvedProperties"] = {"existing": {"numericRange": {
                    "stored": {"exists": False}, "resolvedValue": {}, "source": "default"}}}
                leaves = {"maxEnable": True, "max": 20, "minEnable": True, "min": 12}
                value = {"min": {"value": 12}, "max": {"value": 20}}

                def generate(kwargs):
                    request = kwargs["input_data"]
                    menu = next(entry["slots_schema"] for entry in kwargs["allowed_capabilities"]
                                if entry["capability"] == "form.property.change")
                    props = request["host_context"]["capabilities"]["components"]["NumberPicker"]["properties"]
                    if "numericRange" not in props or "numericRange" not in menu["properties"]["property"]["enum"]:
                        return fragment("proposal.unsupported", code="UNSUPPORTED_PROPERTY",
                                        summary="当前宿主未授权年龄的最小值、最大值相关属性。")
                    self.assertEqual(menu["properties"]["property"]["enum"], ["numericRange"])
                    self.assertFalse(request["host_context"]["unavailableRequirements"])
                    generated = {**value, "min": {"value": 13}} if case == "changed_bound" else value
                    return fragment("form.property.change", node_id="existing", property="numericRange",
                                    operation="set", value=generated)

                run = self.runner(plan(item("property_changes", "年龄", "NumberPicker", "existing", leaves,
                    requirements="将年龄设置最大值为20,最小值为12",
                    confirmed=[{"property": prop, "value": val} for prop, val in leaves.items()])),
                    [generate], context=context)
                run.step.inputs = "将年龄设置最大值为20,最小值为12"
                result = await self.finish(run)
                if case == "changed_bound":
                    self.assertEqual(result["status"], "failed", result)
                    self.assertIn("生成片段改写已保存字段中冻结的明确值", result["summary"])
                    self.assertFalse(run.delivered)
                else:
                    proposal = result["output"]["form_proposal"]
                    if case == "authorized":
                        self.assertEqual(proposal["status"], "ready", proposal)
                        action, = proposal["actions"]
                        self.assertEqual(action["action"], "form.apply_property_change")
                        self.assertEqual(action["payload"]["nodeId"], "existing")
                        self.assertEqual(action["payload"]["property"], "numericRange")
                        self.assertEqual(action["payload"]["value"], value)
                        self.assertEqual(action["preconditions"]["before"], {"exists": False})
                    else:
                        self.assertEqual(proposal["status"], "unsupported", proposal)
                        self.assertEqual(proposal["diagnostics"][0]["code"], "PROPERTY_READ_ONLY")
                        self.assertNotIn("actions", proposal)
                self.assertEqual(run.step.context, context)
                run.step.clarification.request.assert_not_awaited()

    async def test_serial_native_wait_restores_generated_fragment_without_regenerating(self):
        class Waiting(Exception):
            pass
        run = self.runner(plan(item(), item(label="性别", component="SelectSingle")),
            [creation(required=True), creation("性别", "SelectSingle")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original = deepcopy(run.step.inputs)
        questions = []
        async def wait(**kwargs):
            questions.append(deepcopy(kwargs))
            raise Waiting()
        run.step.clarification.request.side_effect = wait
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(len(run.calls), 3)
        self.assertEqual(len(questions), 1)
        self.assertIn("性别", questions[0]["question"])
        self.assertFalse(questions[0].get("options"))
        run.step.inputs = original
        run.step.resume_metadata = {"clarification_key": questions[0]["key"],
                                    "clarification_answer": {"kind": "text", "text": "男、女"}}
        async def answer(**kwargs):
            self.assertEqual(kwargs, questions[0])
            return run.step.resume_metadata["clarification_answer"]
        run.step.clarification.request.side_effect = answer
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(run.calls), 3)
        self.assertTrue(all(value["status"] == "complete" for value in run.step.inputs["items"]))
        for key in run.keys[2:]:
            result = await self.run_step(run, key)
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 2)
        self.assertEqual(len(run.delivered), 1)

    async def test_serial_group_wait_replays_prior_answers_without_regenerating(self):
        class Waiting(Exception): pass
        run = self.runner(plan(item(label=None, component=None)), [creation("访客姓名", "Input")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        prompt = None
        async def pause_group(**kwargs):
            nonlocal prompt
            prompt = deepcopy(kwargs)
            raise Waiting()
        run.step.clarification.request_group = AsyncMock(side_effect=pause_group)
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(len(run.calls), 1)
        run.step.resume_metadata = {"clarification_key": prompt["key"]}
        async def answer_group(**kwargs):
            self.assertEqual(kwargs, prompt)
            question = kwargs["questions"][0]
            leaf = next(option for option in question["options"][0]["children"] if option["label"] == "单行文本")
            value = {"schema": "form_field.custom.v1", "title": "访客姓名", "typeOptionId": leaf["id"]}
            return {"kind": "group", "answers": {question["id"]: {"kind": "text", "text": json.dumps(value)}}}
        run.step.clarification.request_group.side_effect = answer_group
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(run.calls), 2)

    async def test_missing_checkpoint_store_fails_before_any_component_generation(self):
        run = self.runner(plan(item()), [creation()])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.checkpoint_store = None
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(len(run.calls), 1)
        self.assertFalse(run.delivered)

    async def test_serial_wait_replays_multiple_answers_in_the_same_task(self):
        class Waiting(Exception): pass
        run = self.runner(plan(item(label="性别", component="SelectSingle")), [creation("性别", "SelectSingle")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original = deepcopy(run.step.inputs)
        prompts = []
        async def answer(**kwargs):
            prompts.append(deepcopy(kwargs))
            if len(prompts) == 1:
                return {"kind": "text", "text": "不确定"}
            raise Waiting()
        run.step.clarification.request.side_effect = answer
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(len(run.calls), 2)
        prompt = prompts[-1]
        run.step.inputs = original
        run.step.resume_metadata = {"clarification_key": prompt["key"]}
        async def finish(**kwargs):
            self.assertEqual(kwargs, prompt)
            return {"kind": "text", "text": "男、女"}
        run.step.clarification.request.side_effect = finish
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(result["output"]["items"][0]["status"], "complete")

    async def test_serial_checkpoint_includes_native_answers_in_its_byte_budget(self):
        class Waiting(Exception): pass
        run = self.runner(plan(item(properties=["required"])), [creation()])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        sizes = []
        save = run.step.checkpoint_store.save
        async def record(**kwargs):
            sizes.append(len(json.dumps(kwargs["output"], ensure_ascii=False).encode()))
            return await save(**kwargs)
        run.step.checkpoint_store.save = record
        run.step.clarification.request.side_effect = [
            {"kind": "text", "text": "不确定" * 600000}, Waiting()]
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertTrue(all(size <= 4 * 1024 * 1024 for size in sizes), sizes)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("4 MiB", result["summary"])
        self.assertEqual(run.step.clarification.request.await_count, 1)
        self.assertEqual(len(run.calls), 2)
        self.assertFalse(run.delivered)

    async def test_checkpoint_reference_is_bound_to_run_and_rejects_corrupt_storage(self):
        class Waiting(Exception): pass
        for failure in ("other-run", "missing", "invalid-key"):
            with self.subTest(failure=failure):
                run = self.runner(plan(item(label="性别", component="SelectSingle")), [creation("性别", "SelectSingle")])
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                run.step.clarification.request.side_effect = Waiting()
                with self.assertRaises(Waiting):
                    await self.run_step(run, workflow.PROCESS_STEP)
                prompt = run.step.clarification.request.await_args.kwargs
                run.step.resume_metadata = {"clarification_key": prompt["key"]}
                if failure == "other-run":
                    run.step.run_id = "different-run"
                elif failure == "missing":
                    run.step.checkpoint_store.load = AsyncMock(return_value=None)
                else:
                    run.step.resume_metadata["clarification_key"] = "form-work.v3.invalid"
                result = await self.run_step(run, workflow.PROCESS_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(len(run.calls), 2)
                self.assertFalse(run.delivered)

    async def test_resume_without_reference_fails_instead_of_repeating_generation(self):
        run = self.runner(plan(item()), [creation()])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.resume_metadata = {"clarification_answer": {"kind": "text", "text": "已回答"}}
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(len(run.calls), 1)
        self.assertFalse(run.delivered)

    async def test_student_fields_finish_without_empty_scheduler_steps(self):
        fields = [("姓名", "Input", {}), ("年龄", "NumberPicker", {}),
                  ("性别", "Radio.Group", {"options": [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}]}),
                  ("兴趣", "Input.TextArea", {}), ("学科", "Input", {})]
        for count in (1, 5):
            with self.subTest(count=count):
                run = self.runner(plan(*(item(label=label, component=component) for label, component, _ in fields[:count])),
                    [creation(label, component, **props) for label, component, props in fields[:count]])
                seconds = 0
                for key in run.keys:
                    before = len(run.calls)
                    result = await self.run_step(run, key)
                    seconds += 1 + 6 * (len(run.calls) - before)
                    self.assertEqual(result["status"], "completed", result)
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
                self.assertEqual(len(result["output"]["form_proposal"]["actions"]), count)
                self.assertEqual(len(run.calls), count + 1)
                self.assertEqual(len(run.delivered), 1)
                self.assertEqual(len(run.keys), 4)

    async def test_twenty_components_finish_in_one_static_processing_stage(self):
        run = self.runner(plan(*(item(label=f"字段{index}") for index in range(1, 21))),
            [creation(f"字段{index}") for index in range(1, 21)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 20)
        self.assertEqual(len(run.calls), 21)
        self.assertEqual(len(run.keys), 4)
        self.assertEqual(len(run.delivered), 1)

    async def test_work_queue_handles_ten_answers_without_reserved_interpretation_steps(self):
        question = fragment("proposal.needs_clarification", summary="需要业务范围", question="本表单用于哪类登记？")
        run = self.runner(plan(item()), [deepcopy(question) for _ in range(10)] + [creation()],
            answers=[{"kind": "text", "text": f"第{index}轮补充业务范围"} for index in range(1, 11)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(run.step.clarification.request.await_count, 10)
        self.assertEqual(len(run.delivered), 1)
        self.assertEqual(len(run.calls[-1]["input_data"]["clarification_history"]), 10)

    async def test_saved_pending_work_rejects_changed_snapshot_before_regeneration(self):
        class Waiting(Exception): pass
        run = self.runner(plan(item(label="性别", component="SelectSingle")), [creation("性别", "SelectSingle")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.clarification.request.side_effect = Waiting()
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        prompt = run.step.clarification.request.await_args.kwargs
        run.step.resume_metadata = {"clarification_key": prompt["key"], "clarification_answer": {"kind": "text", "text": "男、女"}}
        run.step.context["target"]["revision"] = "changed-before-native-completion"
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(len(run.calls), 2)

    def test_registration_is_finite_stable_internal_and_previous_checkpoint(self):
        run = self.runner(plan(item()), [creation()])
        self.assertEqual(run.keys, [workflow.WORK_PLAN_STEP, workflow.PROCESS_STEP,
                                   workflow.ASSEMBLE_STEP, "form.proposal.generate"])
        for index, key in enumerate(run.keys):
            config = run.registrations[key]
            self.assertEqual(config["input_from"], "original_input" if index == 0 else "previous_step")
            self.assertEqual(config["timeout_ms"], 0 if key in {
                workflow.WORK_PLAN_STEP, workflow.PROCESS_STEP, workflow.ASSEMBLE_STEP
            } else 120000)
            self.assertEqual(config["reasoning_visibility"],
                             "visible" if key in {workflow.WORK_PLAN_STEP, workflow.PROCESS_STEP} else "trace_only")
            if index == len(run.keys) - 1:
                self.assertEqual(config["output_contract"], "form_agent_proposal.v1")
                self.assertEqual(config["output_visibility"], "final_artifact")
            else:
                self.assertEqual(config["output_type"], "internal")
                self.assertEqual(config["output_visibility"], "internal")
                self.assertNotIn("output_contract", config)

    async def test_registered_model_steps_checkpoint_before_simulated_idle_budget(self):
        response = fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["label"])), [response])
        generate = run.step.native_capability.generate.side_effect
        clock, progress = 0, 0

        async def timed_generate(**kwargs):
            nonlocal clock
            clock += 28 if not run.calls else 35
            self.assertLess(clock - progress, 60, "模型调用之间必须有真实步骤完成检查点")
            return await generate(**kwargs)

        run.step.native_capability.generate.side_effect = timed_generate
        for key in run.keys:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
            progress = clock
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(run.step.inputs["form_proposal"]["status"], "ready")

    async def test_two_components_only_gender_questions_preserve_name_and_single_final_card(self):
        run = self.runner(plan(item(), item(label="性别", component="SelectSingle")),
            [creation(required=True, placeholder="请输入姓名"), creation("性别", "SelectSingle")],
            answers=[{"kind": "text", "text": "男、女"}])
        original = deepcopy(run.step.context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 2)
        fields = [action["payload"] for action in proposal["actions"]]
        self.assertEqual([field["clientRef"] for field in fields], ["component_01", "component_02"])
        self.assertEqual([field["props"]["label"] for field in fields], ["姓名", "性别"])
        self.assertTrue(fields[0]["props"]["required"])
        self.assertEqual(fields[0]["props"]["placeholder"], "请输入姓名")
        self.assertEqual(fields[1]["props"]["options"], [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])
        self.assertEqual(len(run.calls), 3)
        self.assertEqual(len(run.delivered), 1)
        self.assertEqual(run.step.context, original)
        question = run.step.clarification.request.await_args.kwargs
        self.assertIn("性别", question["question"])
        self.assertNotIn("姓名", question["question"])
        self.assertNotIn("JSON", question["question"])
        run.step.event_publisher.assert_awaited_once()

    def conflict_group(self, run, *choices):
        async def group(**kwargs):
            self.assertNotIn(":inline", kwargs["key"])
            self.assertGreater(kwargs["max_rounds"], 1)
            self.assertEqual(len(kwargs["questions"]), len(choices))
            answers = []
            for question, choice in zip(kwargs["questions"], choices):
                self.assertEqual(question["options_mode"], "flat")
                self.assertEqual(question["selection_mode"], "single")
                self.assertTrue(question["allow_free_text"] and question["input_enabled"])
                self.assertEqual([o["id"] for o in question["options"]], ["keep", "update", "add"])
                answers.append({"question_id": question["id"], **(choice if isinstance(choice, dict) else
                                {"kind": "selected", "selected_option_id": choice})})
            return {"kind": "group", "group_key": kwargs["key"], "round": 1, "answers": answers[::-1]}
        run.step.clarification.request_group = AsyncMock(side_effect=group)

    async def test_duplicate_group_updates_keeps_and_adds_in_one_proposal(self):
        context = host()
        for label in ("班级", "年级"):
            context["currentSchema"]["fields"].append({"id": label, "componentName": "Input",
                "props": {"label": label, "name": "class_name" if label == "班级" else "grade_name"}})
            context["nodePolicies"][label] = policy("Input")
        for intent in ("field_change", "form_creation"):
            run = self.runner(plan(item(label="原姓名", confirmed=[{"property": "required", "value": True}]),
                item(label="班级"), item(label="年级"), item(label="学号"), intent=intent),
                [creation("年级"), creation("学号")], context=context)
            self.conflict_group(run, "update", "keep", "add")
            result = await self.finish(run)
            run.step.clarification.request_group.assert_awaited_once()
            self.assertEqual(result["status"], "completed", result)
            proposal, = run.delivered
            self.assertEqual(proposal["status"], "ready", proposal)
            self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm" if intent == "form_creation" else "shared.form-change-confirm")
            update, duplicate, new = proposal["actions"]
            self.assertEqual(update["payload"]["nodeId"], "existing")
            self.assertEqual(update["payload"]["property"], "required")
            self.assertIs(update["payload"]["value"], True)
            self.assertEqual(duplicate["payload"]["props"]["label"], "年级")
            self.assertNotEqual(duplicate["payload"]["props"]["name"], "grade_name")
            self.assertEqual(new["payload"]["props"]["label"], "学号")

    async def test_duplicate_text_renames_original_and_adds_new(self):
        for intent in ("field_change", "form_creation"):
            custom = {"capability": "form.conflict.resolve", "slots": {"choice": "add", "new_label": "学生姓名",
                      "existing_changes": [{"property": "label", "value": "家长姓名"}]}}
            run = self.runner(plan(item(label="原姓名", confirmed=[{"property": "required", "value": True}]),
                                   intent=intent), [custom, creation("学生姓名")])
            self.conflict_group(run, {"kind": "text", "text": "把原姓名改为家长姓名，再新增学生姓名。"})
            result = await self.finish(run)
            self.assertEqual(result["status"], "completed", result)
            proposal, = run.delivered
            self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm" if intent == "form_creation" else "shared.form-change-confirm")
            edit, add = proposal["actions"]
            self.assertEqual(edit["payload"]["nodeId"], "existing")
            self.assertEqual(edit["payload"]["property"], "label")
            self.assertEqual(edit["payload"]["value"], "家长姓名")
            self.assertEqual(add["payload"]["props"]["label"], "学生姓名")
            self.assertTrue(add["payload"]["props"]["required"])
            run.step.clarification.request_group.assert_awaited_once()

    async def test_duplicate_rename_followups_share_business_round_limit(self):
        from unittest.mock import patch
        context = host()
        context["currentSchema"]["fields"].append({"id": "second", "componentName": "Input",
            "props": {"label": "学生姓名", "name": "student"}})
        context["nodePolicies"]["second"] = policy("Input")
        responses = [{"capability": "form.conflict.resolve", "slots": {"choice": "add", "new_label": title}}
                     for title in ("学生姓名", "原姓名")] + [{"capability": "form.conflict.resolve", "slots": {"choice": "keep"}}]
        run = self.runner(plan(item(label="原姓名")), responses, context=context)
        self.conflict_group(run, {"kind": "text", "text": "改用另一个标题"})
        with patch.object(workflow, "MAX_REQUIREMENT_ROUNDS", 1):
            result = await self.finish(run)
        self.assertEqual(run.step.clarification.request_group.await_count, 2)
        self.assertEqual(result.get("error_code"), "form_guidance_round_limit", result)
        self.assertFalse(run.delivered)

    async def test_duplicate_noop_and_keep_do_not_block_independent_additions(self):
        for choice in ("keep", "update"):
            context = host()
            context["currentSchema"]["fields"][0]["props"].update(required=True, access={
                "visible": True, "editable": True, "required": True, "forbidManualInput": False})
            duplicate = item(label="原姓名", confirmed=[{"property": "required", "value": True}])
            run = self.runner(plan(duplicate, item(label="学号")), [creation("学号")], context=context)
            self.conflict_group(run, choice)
            result = await self.finish(run)
            self.assertEqual(result["status"], "completed", result)
            proposal, = run.delivered
            self.assertEqual(proposal["status"], "ready", proposal)
            action, = proposal["actions"]
            self.assertEqual(action["payload"]["props"]["label"], "学号")

    async def test_duplicate_resume_target_or_custom_followup_does_not_repeat_group_or_model(self):
        class Waiting(Exception): pass
        for custom in (False, True):
            with self.subTest(custom=custom):
                context = host()
                if not custom:
                    context["currentSchema"]["fields"].append({"id": "other", "componentName": "Input",
                        "props": {"name": "other_name", "label": "原姓名"}})
                    context["nodePolicies"]["other"] = policy("Input")
                responses = [{"capability": "form.conflict.resolve", "slots": slots} for slots in (
                    {"choice": "clarify", "question": "要更新原字段还是另增？"}, {"choice": "update"})] if custom else []
                run = self.runner(plan(item(label="原姓名", confirmed=[{"property": "required", "value": True}])),
                                  responses, context=context)
                self.conflict_group(run, {"kind": "text", "text": "调整一下"} if custom else "update")
                run.step.clarification.request.side_effect = Waiting()
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                with self.assertRaises(Waiting):
                    await self.run_step(run, workflow.PROCESS_STEP)
                prompt = run.step.clarification.request.await_args.kwargs
                self.assertEqual(len(run.calls), 2 if custom else 1)
                if not custom:
                    self.assertEqual([x["id"] for x in prompt["options"]], ["existing", "other"])
                run.step.resume_metadata = {"clarification_key": prompt["key"]}
                run.step.clarification.request.side_effect = [({"kind": "text", "text": "更新原字段"} if custom
                    else {"kind": "selected", "selected_option_id": "other"})]
                for key in run.keys[run.keys.index(workflow.PROCESS_STEP):]:
                    result = await self.run_step(run, key)
                    self.assertEqual(result["status"], "completed", result)
                self.assertEqual(run.step.clarification.request.await_args.kwargs, prompt)
                run.step.clarification.request_group.assert_awaited_once()
                self.assertEqual(len(run.calls), 3 if custom else 1)
                action, = run.delivered[0]["actions"]
                self.assertEqual(action["payload"]["nodeId"], "existing" if custom else "other")
                run.step.event_publisher.assert_awaited_once()

    async def test_duplicate_group_rejects_invalid_native_answers(self):
        for invalid in ("key", "round", "group_key", "missing_round", "last_text", "duplicate", "unknown"):
            with self.subTest(invalid=invalid):
                run = self.runner(plan(item(label="原姓名")), [])
                async def answer(**kwargs):
                    child = {"question_id": "unknown" if invalid == "unknown" else kwargs["questions"][0]["id"],
                             "kind": "text", "text": "保留"}
                    response = {"kind": "group", "group_key": "stale" if invalid == "key" else kwargs["key"],
                                "round": kwargs["max_rounds"] if invalid == "last_text" else (0 if invalid == "round" else 1),
                                "answers": [child, child] if invalid == "duplicate" else [child]}
                    if invalid in ("group_key", "missing_round"):
                        response.pop("round" if invalid == "missing_round" else "group_key")
                    return response
                run.step.clarification.request_group = AsyncMock(side_effect=answer)
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(len(run.calls), 1)
                run.step.event_publisher.assert_not_awaited()

    async def test_duplicate_update_preserves_option_ids_and_respects_node_policy(self):
        for scenario in ("valid", "different_value", "foreign_key", "locked", "different_type"):
            with self.subTest(scenario=scenario):
                context = saved_dropdown_context()
                options = [{"label": "甲类", "value": "1"}, {"label": "乙类", "value": "2"}]
                if scenario == "different_value":
                    options.reverse()
                if scenario == "foreign_key":
                    options[0]["primaryKey"] = "foreign"
                if scenario == "locked":
                    context["nodePolicies"]["existing"]["lockedProperties"] = ["options"]
                component = "Radio.Group" if scenario == "different_type" else "SelectSingle"
                run = self.runner(plan(item(label="原姓名", component=component,
                    confirmed=[{"property": "options", "value": options}])), [], context=context)
                self.conflict_group(run, "update")
                result = await self.finish(run)
                run.step.clarification.request_group.assert_awaited_once()
                if scenario != "valid":
                    self.assertFalse(any(p.get("actions") for p in run.delivered), result)
                    continue
                self.assertEqual(result["status"], "completed", result)
                action, = run.delivered[0]["actions"]
                self.assertEqual(action["action"], "form.apply_property_change")
                self.assertEqual(action["payload"]["value"], [{"primaryKey": "pk-a", "label": "甲类"},
                                                           {"primaryKey": "pk-b", "label": "乙类"}])

    async def test_duplicate_update_only_retains_creation_card(self):
        run = self.runner(plan(item(label="原姓名", confirmed=[{"property": "required", "value": True}]),
                               intent="form_creation"), [])
        self.conflict_group(run, "update")
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal, = run.delivered
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
        self.assertEqual(proposal["mode"], "append")
        self.assertEqual(proposal["actions"][0]["action"], "form.apply_property_change")

    async def test_confirmation_card_follows_request_not_canvas(self):
        for empty in (True, False):
            for intent in ("field_change", "form_creation"):
                with self.subTest(empty=empty, intent=intent):
                    context = host()
                    if empty:
                        context["canvas"]["isBlank"] = True
                        context["currentSchema"]["fields"] = []
                        context["nodePolicies"] = context["selection"] = {}
                    run = self.runner(plan(item(), intent=intent), [creation()], context=context,
                                      answers=[{"kind": "cancelled"}])
                    result = await self.finish(run)
                    run.step.clarification.request.assert_not_awaited()
                    self.assertEqual(result["status"], "completed", result)
                    proposal = run.delivered[0]
                    self.assertEqual(proposal["status"], "ready", proposal)
                    self.assertEqual(proposal["mode"], "replace_empty_form" if empty and intent == "form_creation" else "append")
                    self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm" if intent == "form_creation" else "shared.form-change-confirm")

    async def test_blank_missing_selection_asks_only_about_the_target(self):
        context = host()
        context["canvas"]["isBlank"] = True
        context["currentSchema"]["fields"] = []
        context["nodePolicies"] = context["selection"] = {}
        question = "请先选择要修改的单行文本字段。"
        run = self.runner(plan(item("unsupported"), question=question), [], context=context,
                          answers=[{"kind": "cancelled"}])
        await self.finish(run)
        self.assertEqual(run.step.clarification.request.await_args.kwargs["question"], question)
        self.assertNotIn("actions", run.delivered[0])

    async def test_planning_requires_consistent_explicit_clarification_decision(self):
        for changes in ({}, {"clarification_required": True},
                        {"clarification_required": False, "question": "会话是指绘画吗？"},
                        {"clarification_required": True, "question": "  "},
                        {"clarification_required": False, "question": "  "},
                        {"clarification_required": False, "choices": ["是", "不是"]}):
            with self.subTest(changes=changes):
                work_plan = plan(item("unsupported"))
                work_plan["slots"].pop("clarification_required")
                work_plan["slots"].update(changes)
                run = self.runner(work_plan, [])
                result = await self.run_step(run, workflow.WORK_PLAN_STEP)
                self.assertEqual(result["status"], "failed", result)
                run.step.clarification.request.assert_not_awaited()
                self.assertFalse(run.delivered)

    async def test_planned_unsupported_waits_for_business_confirmation_then_keeps_capability_refusal(self):
        context = host()
        context["currentSchema"]["fields"][0].update(componentName="CheckboxGroup",
            props={"label": "兴趣", "name": "hobbies", "options": [
                {"primaryKey": "music", "label": "音乐", "value": "1"}]})
        original = deepcopy(context)
        requirement = "新增唱歌、跳舞，删除音乐；会话是否指绘画待确认，保留必填和默认值。"
        work = item("unsupported", label="兴趣", component="CheckboxGroup", node="existing",
                    properties=["options"], requirements=requirement)
        rejected = plan({**work, "requirements": "选项新增、删除和排序暂不支持；保留全部原要求。"})
        run = self.runner(plan(work, question="会话是指绘画吗？", choices=["是，指绘画", "不是，保留会话"]),
            [rejected], context=context, answers=[{"kind": "selected", "selected_option_id": "choice-1"}])
        run.step.inputs = requirement
        self.assertEqual((await self.run_step(run, workflow.WORK_PLAN_STEP))["status"], "completed")
        self.assertEqual(run.step.clarification.request.await_count, 0)
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(run.calls), 2)
        question = run.step.clarification.request.await_args.kwargs
        self.assertEqual(question["question"], "会话是指绘画吗？")
        self.assertEqual(question["options"][0], {"id": "choice-1", "label": "是，指绘画"})
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(run.calls[1]["input_data"]["user_input"]["original_request"], requirement)
        self.assertEqual(run.calls[1]["input_data"]["user_input"]["clarification_answer"]["text"], "是，指绘画")
        self.assertEqual(run.step.context, original)
        run.step.clarification.request.assert_awaited_once()

    async def test_terminal_state_with_business_question_is_routed_through_native_clarification(self):
        for capability in ("proposal.unsupported", "proposal.no_change"):
            with self.subTest(capability=capability):
                state = {"summary": "仍需确认业务含义。", "question": "会话是指绘画吗？", "choices": ["是", "不是"]}
                if capability == "proposal.unsupported":
                    state["code"] = "UNSUPPORTED_PROPERTY"
                run = self.runner(plan(item("property_changes", node="existing", properties=["label"])),
                    [fragment(capability, **state),
                     fragment("proposal.unsupported", summary="仍不支持原请求中的选项增删。", code="UNSUPPORTED_PROPERTY")],
                    answers=[{"kind": "selected", "selected_option_id": "choice-1"}])
                original = deepcopy(run.step.context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)
                run.step.clarification.request.assert_awaited_once()
                self.assertEqual(run.calls[-1]["input_data"]["clarification_answer"]["text"], "是")
                self.assertEqual(run.step.context, original)

    async def test_terminal_state_rejects_empty_question_or_choices_without_question(self):
        for capability in ("proposal.unsupported", "proposal.no_change"):
            for question in ({"question": "  "}, {"choices": ["是", "不是"]}):
                with self.subTest(capability=capability, question=question):
                    state = {"summary": "需要确认业务含义。", **question}
                    if capability == "proposal.unsupported":
                        state["code"] = "UNSUPPORTED_PROPERTY"
                    run = self.runner(plan(item("property_changes", node="existing", properties=["label"])),
                        [fragment(capability, **state)])
                    result = await self.finish(run)
                    self.assertEqual(result["status"], "failed", result)
                    run.step.clarification.request.assert_not_awaited()
                    self.assertFalse(run.delivered)

    async def test_unanswered_plan_question_cannot_skip_to_generation_or_delivery(self):
        run = self.runner(plan(item("unsupported"), question="会话是指绘画吗？"), [],
                          answers=[{"kind": "exhausted"}])
        self.assertEqual((await self.run_step(run, workflow.WORK_PLAN_STEP))["status"], "completed")
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["halt"], "paused")
        self.assertEqual(len(run.calls), 1)
        self.assertFalse(run.delivered)

    async def test_pending_business_confirmation_can_pause_or_cancel_before_unsupported(self):
        for answer, expected in (({"kind": "cancelled"}, "no_change"),
                                 ({"kind": "selected", "selected_option_id": "workflow:pause"}, "needs_clarification")):
            with self.subTest(expected=expected):
                run = self.runner(plan(item("unsupported"), question="会话是指绘画吗？"), [], answers=[answer])
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], expected, proposal)
                self.assertNotIn("actions", proposal)
                self.assertEqual(len(run.calls), 1)
                if expected == "needs_clarification":
                    self.assertEqual(proposal["question"], "会话是指绘画吗？")

    async def test_native_questions_forward_only_supplied_business_options(self):
        context = SimpleNamespace(context=host(),
            clarification=SimpleNamespace(request=AsyncMock(return_value={"kind": "text", "text": "保留"})))
        question = {"key": "business-question", "question": "是否保留这个配置？",
                    "options": [{"id": "keep", "label": "保留配置"}], "allow_free_text": True}
        facade = workflow._Questions(context, workflow._fingerprint(context))

        await facade.request(**question)

        context.clarification.request.assert_awaited_once_with(**question)
        self.assertEqual([option["label"] for option in question["options"]], ["保留配置"])
        self.assertNotIn("暂停并保留草稿", [option["label"] for option in question["options"]])
        self.assertNotIn("取消本次需求", [option["label"] for option in question["options"]])

    async def test_real_23_properties_grouped_with_dependencies_and_no_unrelated_nodes(self):
        values = {
            "label": "采购审批关联流程", "enableCustomTitle": True, "customTitle": "请选择采购审批流程",
            "description": "关联采购审批流程", "descriptionDisplay": "text", "required": True,
            "requiredMessage": "请选择关联流程", "edit": True, "display": True,
            "disableManualEdit": False, "titleHidden": False, "readOnlyDisplay": True,
            "titleAlign": "right", "titlePosition": "left", "size": "large", "multiple": True,
            "multipleContentDisplay": "wrap", "enableCreate": False, "enableDataHyperlink": True,
            "enableDefaultValue": False, "defaultValue": [],
            "displayColumnConfig": {"columns": [{"fieldId": key, "tableName": "", "tableType": ""}
                                                 for key in ("flowName", "flowTitle", "startTime")]},
            "sortConfig": [{"fieldId": "startTime", "sortOrder": 0, "sortOrderBy": "DESC"}],
        }
        context = host()
        context["currentSchema"]["fields"][0].update(componentName="AssociateProcess", props={
            "name": "process", "label": "流程", "associateProcess": {"processDefId": "fixture-process"}, "multiple": True})
        context["nodePolicies"]["existing"] = policy("AssociateProcess")
        context["currentSchema"]["fields"].append({"id": "untouched", "componentName": "Input", "props": {"name": "untouched", "label": "无关字段", "placeholder": "不能发送给本组模型"}})
        context["nodePolicies"]["untouched"] = policy("Input")

        def response(kwargs):
            current = kwargs["input_data"]["component_work"]
            visible = kwargs["input_data"]["host_context"]
            self.assertEqual([node["id"] for node in visible["currentSchema"]["fields"]], ["existing"])
            self.assertNotIn("不能发送给本组模型", json.dumps(kwargs, default=str))
            self.assertNotIn("proposal.begin", [entry["capability"] for entry in kwargs["allowed_capabilities"]])
            return {"plan_items": [{"capability": "form.property.change", "slots": {
                "node_id": "existing", "property": prop, "operation": "set", "value": values[prop]}}
                for prop in current["properties"]]}

        run = self.runner(plan(item("property_changes", "流程", "AssociateProcess", "existing", values)), [response] * 8, context=context)
        original = deepcopy(run.step.context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 23)
        self.assertEqual({action["payload"]["nodeId"] for action in proposal["actions"]}, {"existing"})
        actions = {action["payload"]["property"]: action for action in proposal["actions"]}
        self.assertIn(actions["enableCustomTitle"]["actionId"], actions["customTitle"]["dependsOn"])
        groups = [call["input_data"]["component_work"]["properties"] for call in run.calls[1:]]
        self.assertTrue(any({"enableCustomTitle", "customTitle"} <= set(group) for group in groups))
        self.assertEqual(set().union(*(set(group) for group in groups)), set(values))
        self.assertGreater(len(groups), 1)
        self.assertEqual(run.step.context, original)

    async def test_stale_revision_unsaved_value_and_node_policy_fail_closed(self):
        for change in (lambda context: context["target"].update(revision="r2"),
                       lambda context: context["currentSchema"]["fields"][0]["props"].update(placeholder="changed"),
                       lambda context: context["nodePolicies"]["existing"].update(lockedProperties=["label"])):
            with self.subTest(change=change):
                run = self.runner(plan(item()), [creation()])
                await self.run_step(run, workflow.WORK_PLAN_STEP)
                change(run.step.context)
                result = await self.run_step(run, workflow.PROCESS_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(len(run.calls), 1)
                self.assertFalse(run.delivered)

    async def test_out_of_scope_target_property_and_creation_are_rejected(self):
        for bad in (
            fragment("form.property.change", node_id="other", property="label", operation="set", value="坏"),
            fragment("form.property.change", node_id="existing", property="placeholder", operation="set", value="坏"),
            creation(),
        ):
            with self.subTest(bad=bad):
                run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["label"])), [bad])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)

    async def test_attachment_field_count_is_not_limited_by_old_pipeline_slots(self):
        from test_excel_requirements import source
        attachment = source(rows=[[f"字段{index}", "单行文本", "", "", ""] for index in range(1, 26)])
        run = self.runner(plan(item(), excel_source=attachment), [])
        run.step.inputs = {"original_request": "按附件新增全部字段。", "excel_source": attachment}
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 25)
        self.assertEqual(len(run.calls), 1)

    async def test_more_than_twenty_components_complete_without_truncation(self):
        run = self.runner(plan(*(item(label=f"字段{index}") for index in range(1, 26))),
            [creation(f"字段{index}") for index in range(1, 26)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         [f"字段{index}" for index in range(1, 26)])
        self.assertEqual(len(run.calls), 26)
        self.assertEqual(len(run.delivered), 1)

    async def test_real_static_grant_and_explicit_lock_refuse_whole_final_batch(self):
        for blocked in ("grant", "lock"):
            context = host()
            if blocked == "grant":
                restrict(context, {"components": {"Input": {"properties": {"label": None}}}})
            else:
                context["nodePolicies"]["existing"]["lockedProperties"] = ["label"]
            run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["label"])),
                [fragment("form.property.change", node_id="existing", property="label", operation="set", value="新姓名")], context=context)
            result = await self.finish(run)
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
            self.assertNotIn("actions", result["output"]["form_proposal"])

    async def test_clarification_replay_preserves_key_and_does_not_rerun_model(self):
        class Waiting(Exception): pass
        run = self.runner(plan(item(label="性别", component="SelectSingle")), [creation("性别", "SelectSingle")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.clarification.request.side_effect = Waiting()
        with self.assertRaises(Waiting): await self.run_step(run, workflow.PROCESS_STEP)
        prompt = deepcopy(run.step.clarification.request.await_args.kwargs)
        run.step.resume_metadata = {"clarification_key": prompt["key"]}
        with self.assertRaises(Waiting): await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(prompt, run.step.clarification.request.await_args.kwargs)
        self.assertEqual(len(run.calls), 2)
        run.step.clarification.request.side_effect = [{"kind": "text", "text": "男、女"}]
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["items"][0]["status"], "complete")
        self.assertEqual(len(run.calls), 2)

    async def test_followup_wait_replay_keeps_original_run_and_accumulated_answers(self):
        questions = [fragment("proposal.needs_clarification", summary="补充业务范围", question=question)
                     for question in ("用于哪类登记？", "需要保留哪些要求？")]
        run = self.runner(plan(item()), [*questions, creation()])
        run.step.run_id = "original-run"
        original = deepcopy(run.step.inputs)
        resolved, requests, position = {}, [], 0

        class Waiting(RuntimeError):
            pass

        async def request(**kwargs):
            requests.append(deepcopy(kwargs))
            if kwargs["key"] not in resolved:
                raise Waiting()
            return resolved[kwargs["key"]]

        run.step.clarification.request = AsyncMock(side_effect=request)

        async def advance():
            nonlocal position
            while position < len(run.keys):
                result = await self.run_step(run, run.keys[position])
                self.assertEqual(result["status"], "completed", result)
                position += 1

        for answer in ("学生登记", "保留姓名字段"):
            with self.assertRaises(Waiting):
                await advance()
            checkpoint, prompt, calls = deepcopy(run.step.inputs), deepcopy(requests[-1]), len(run.calls)
            run.step.resume_metadata = {"clarification_key": prompt["key"]}
            with self.assertRaises(Waiting):
                await advance()
            self.assertEqual(requests[-1], prompt)
            self.assertEqual(run.step.inputs, checkpoint)
            self.assertEqual(len(run.calls), calls)
            self.assertFalse(run.delivered)
            resolved[prompt["key"]] = {"kind": "text", "text": answer}
        await advance()
        self.assertEqual(run.step.run_id, "original-run")
        self.assertEqual(run.calls[-1]["input_data"]["original_request"], original)
        self.assertEqual([entry["text"] for entry in run.calls[-1]["input_data"]["clarification_history"]],
                         ["学生登记", "保留姓名字段"])
        self.assertTrue(all(call["include_conversation_context"] for call in run.calls))
        self.assertEqual(run.step.inputs["form_proposal"]["status"], "ready")
        self.assertEqual(len(run.delivered), 1)

    async def test_ten_round_budget_is_shared_by_plan_and_component_questions(self):
        question = fragment("proposal.needs_clarification", summary="补充业务范围", question="还需哪些业务要求？")
        run = self.runner(plan(item(), question="用于什么业务？"),
            [plan(item()), *[deepcopy(question) for _ in range(11)]],
            answers=[{"kind": "text", "text": "补充业务要求"} for _ in range(10)])
        result = await self.finish(run)
        self.assertEqual(result["error_code"], "form_guidance_round_limit", result)
        self.assertTrue(result["abort_run"])
        self.assertEqual(run.step.clarification.request.await_count, 10)
        self.assertFalse(run.delivered)

    async def test_tenth_plan_answer_still_incomplete_never_publishes_eleventh_question(self):
        run = self.runner(plan(item(), question="请补充业务范围"),
            [plan(item(), question="请继续补充业务范围") for _ in range(10)],
            answers=[{"kind": "text", "text": "尚不明确"} for _ in range(10)])
        result = await self.finish(run)
        self.assertEqual(result["error_code"], "form_guidance_round_limit", result)
        self.assertEqual(run.step.clarification.request.await_count, 10)
        self.assertFalse(run.delivered)

    async def test_tenth_component_answer_can_complete_without_reinvoke(self):
        question = fragment("proposal.needs_clarification", summary="需要明确范围", question="请补充业务范围")
        run = self.runner(plan(item()), [*[deepcopy(question) for _ in range(10)], creation()],
            answers=[{"kind": "text", "text": "业务补充"} for _ in range(10)])
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(run.step.clarification.request.await_count, 10)
        self.assertEqual(len(run.delivered), 1)

    async def test_repeated_plan_questions_continue_in_original_pipeline_until_ready(self):
        run = self.runner(plan(item(), question="用于哪类登记？"),
            [plan(item(), question="是否保留姓名？"), plan(item()), creation()],
            answers=[{"kind": "text", "text": "学生登记"}, {"kind": "text", "text": "保留"}])
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(run.step.clarification.request.await_count, 2)
        self.assertEqual([entry["text"] for entry in run.calls[-1]["input_data"]["clarification_history"]],
                         ["学生登记", "保留"])

    async def test_property_followup_retains_history_trace_and_scope(self):
        question = fragment("proposal.needs_clarification", summary="需要补充", question="希望怎样调整？")
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["label"],
                                    confirmed=[{"property": "label", "value": "学生姓名"}])),
            [question, question, fragment("form.property.change", node_id="existing", property="label",
                                        operation="set", value="学生姓名")],
            answers=[{"kind": "text", "text": "按学生信息调整"}, {"kind": "text", "text": "学生姓名"}])
        before = deepcopy(run.step.context)
        profiles = []
        for key in run.keys:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
            records = [entry for entry in result.get("diagnostics", []) if entry.get("code") == "FORM_GENERATION_TRACE"]
            profiles.extend(entry["generationProfile"] for entry in records if "generationProfile" in entry)
        self.assertIn("existing_properties", profiles)
        self.assertEqual(run.step.context, before)
        self.assertEqual([entry["text"] for entry in run.calls[-1]["input_data"]["clarification_history"]],
                         ["按学生信息调整", "学生姓名"])
        self.assertEqual(run.step.inputs["form_proposal"]["actions"][0]["payload"]["value"], "学生姓名")
        self.assertEqual(len(run.delivered), 1)

    async def test_cancel_and_pause_do_not_publish_partial_ready(self):
        for answer, expected in (({"kind": "cancelled"}, "no_change"),
                                 ({"kind": "selected", "selected_option_id": "workflow:pause"}, "needs_clarification")):
            run = self.runner(plan(item(), item(label="性别", component="SelectSingle")),
                [creation(required=True), creation("性别", "SelectSingle")], answers=[answer])
            result = await self.finish(run)
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(result["output"]["form_proposal"]["status"], expected, result)
            self.assertNotIn("actions", result["output"]["form_proposal"])
            self.assertEqual(len(run.calls), 3)
            run.step.clarification.request.assert_awaited_once()

    async def test_user_envelope_is_projected_without_platform_task_plan(self):
        run = self.runner(plan(item()), [creation()])
        run.step.inputs = {"user_input": "只新增姓名", "task_plan": {"title": "造另一个表"}, "intent_context": {}}
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(run.calls[0]["input_data"]["user_input"], "只新增姓名")
        self.assertNotIn("造另一个表", json.dumps(result))

    async def test_unknown_old_resume_data_rejected(self):
        run = self.runner(plan(item()), [])
        run.step.inputs = {"resume_field_clarification": {}}
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(len(run.calls), 0)

    async def test_duplicate_existing_target_is_rejected_during_planning(self):
        work = item("property_changes", "原姓名", "Input", "existing", ["label"])
        run = self.runner(plan(work, deepcopy(work)), [])
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("同一", result["summary"])

    async def test_component_model_cannot_complete_after_snapshot_changes(self):
        run = self.runner(plan(item()), [])
        for key in run.keys[:run.keys.index(workflow.PROCESS_STEP)]:
            self.assertEqual((await self.run_step(run, key))["status"], "completed")
        async def mutate(**kwargs):
            run.step.context["target"]["revision"] = "changed"
            return kwargs["compiler"](creation(), None)
        run.step.native_capability.generate.side_effect = mutate
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "failed", result)

    async def test_generic_second_answer_uses_later_slot_instead_of_halting(self):
        question = fragment("proposal.needs_clarification", summary="需要明确", question="性别有哪些真实选项？")
        run = self.runner(plan(item(label="性别", component="SelectSingle")),
            [question, question, creation("性别", "SelectSingle", options=[{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])],
            answers=[{"kind": "text", "text": "常用的"}, {"kind": "text", "text": "男、女"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(run.step.clarification.request.await_count, 2)

    async def test_later_creation_completion_keeps_only_group_delta(self):
        run = self.runner(plan(item(label="性别", component="SelectSingle", properties=["size"])), [])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        data = run.step.inputs
        target = data["items"][0]
        target.update(groups=[["description"], ["size"]], completedGroups=1,
            field={"label": "性别", "component_name": "SelectSingle", "name": "gender", "client_ref": "component_01",
                   "properties": {"description": "已确认说明"}})
        data["pending"] = {"component": 0, "group": 1,
            "entries": [{"capability": "form.field.define", "slots": {"properties": {"size": "large"}}}]}
        run.step.clarification.request.side_effect = [{"kind": "text", "text": "男、女"}]
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        field = result["output"]["items"][0]["field"]
        self.assertEqual(field["properties"], {"description": "已确认说明", "size": "large"})
        self.assertEqual(len(field["options"]), 2)

    def gender_default_run(self, component, planned, generated, *, context=None, node="existing"):
        context = context or saved_dropdown_context(component)
        props = context["currentSchema"]["fields"][0]["props"]
        props["label"] = "性别"
        run = self.runner(plan(item("property_changes", "性别", component, node, ["defaultValue"],
                                    confirmed=[{"property": "defaultValue", "value": planned}])),
            [fragment("form.property.change", node_id="existing", property="defaultValue", operation="set", value=generated)],
            context=context)
        run.step.inputs = "将画布里的性别字段默认值设置成女"
        return run

    async def test_existing_gender_default_accepts_frozen_label_and_real_value(self):
        cases = (("Radio.Group", "女", "2", "2", "existing"),
                 ("SelectSingle", "女", "女", "02", None),
                 ("CheckboxGroup", ["女"], ["女"], ["02"], "existing"),
                 ("SelectMulti", ["女"], ["female"], ["female"], "existing"))
        for component, planned, generated, expected, node in cases:
            with self.subTest(component=component):
                context = saved_dropdown_context(component)
                props = context["currentSchema"]["fields"][0]["props"]
                second_value = expected[0] if isinstance(expected, list) else expected
                first, second = props["options"]["dataSource"]
                first.update(label="男")
                second.update(label="女", value=second_value)
                if component == "SelectSingle":
                    props["options"] = [first, second]
                run = self.gender_default_run(component, planned, generated, context=context, node=node)
                before = deepcopy(run.step.context)
                result = await self.finish(run)
                self.assertNotIn("生成片段改写已冻结的明确值：defaultValue。", result.get("summary", ""), result)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(proposal["actions"]), 1)
                action = proposal["actions"][0]
                self.assertEqual(action["payload"], {"nodeId": "existing", "componentName": component,
                    "property": "defaultValue", "operation": "set", "value": expected})
                self.assertEqual(run.calls[-1]["input_data"]["component_work"]["confirmed"],
                                 [{"property": "defaultValue", "value": expected}])
                self.assertEqual(run.step.context, before)
                run.step.clarification.request.assert_not_awaited()

    async def test_existing_choice_default_does_not_guess_or_bypass_authorization(self):
        for case, message in (("wrong_choice", "改写已保存字段中冻结的明确值"), ("unknown_label", "未匹配到当前字段的选项"),
                              ("duplicate_label", "匹配了多个选项"), ("label_value_collision", "匹配了多个选项"),
                              ("locked", "")):
            with self.subTest(case=case):
                context = saved_dropdown_context("Radio.Group")
                first, second = context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"]
                first.update(label="女" if case == "duplicate_label" else "男")
                second.update(label="女")
                if case == "label_value_collision":
                    first["value"] = "女"
                if case == "locked":
                    context["nodePolicies"]["existing"]["lockedProperties"] = ["defaultValue"]
                run = self.gender_default_run("Radio.Group", "其他" if case == "unknown_label" else "女",
                    "1" if case == "wrong_choice" else "2", context=context)
                result = await self.finish(run)
                if case == "locked":
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "unsupported", result)
                    self.assertNotIn("actions", proposal)
                    self.assertTrue(any(diag["code"] == "PROPERTY_READ_ONLY" for diag in proposal["diagnostics"]), proposal)
                else:
                    self.assertEqual(result["status"], "failed", result)
                    self.assertIn(message, result["summary"])
                    self.assertFalse(run.delivered)

    async def test_option_edit_with_default_keeps_value_and_dependency(self):
        context = saved_dropdown_context()
        context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"][0]["label"] = "2"
        patches = [{"primaryKey": "pk-b", "label": "女"}]
        default = {"property": "defaultValue", "value": "2"}
        run = self.runner(plan(item("property_changes", "原姓名", "SelectSingle", "existing", ["options", "defaultValue"],
                                    confirmed=[{"property": "options", "value": patches}, default])),
            [{"plan_items": [
                {"capability": "form.property.change", "slots": {"node_id": "existing", "property": "options", "operation": "set", "value": patches}},
                {"capability": "form.property.change", "slots": {"node_id": "existing", "operation": "set", **default}},
            ]}], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        options, default = proposal["actions"]
        self.assertEqual(options["payload"]["value"], patches)
        self.assertEqual(default["payload"]["value"], "2")
        self.assertEqual(default["dependsOn"], [options["actionId"]])

    async def test_saved_field_confirmed_values_reject_model_rewrites(self):
        known = [{"property": "required", "value": True}]
        context = host()
        context["currentSchema"]["fields"][0]["saved"] = True
        context["currentSchema"]["fields"][0]["props"].update(required=True, sourceFieldId="stored-name")
        context["nodePolicies"]["existing"]["saved"] = True
        run = self.runner(
            plan(item("property_changes", "原姓名", "Input", "existing", ["required"], confirmed=known)),
            [fragment("form.property.change", node_id="existing", property="required",
                      operation="set", value=False)],
            context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)

    async def test_unsaved_creation_confirmed_values_can_be_updated(self):
        known = [{"property": "required", "value": True}, {"property": "description", "value": "原始要求"}]
        run = self.runner(plan(item(properties=["required", "description"], confirmed=known)),
            [creation(required=False, properties={"description": "调整后的说明"})])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertFalse(proposal["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["description"], "调整后的说明")
        self.assertTrue(run.delivered)

    async def test_explicit_property_gap_reasks_naturally_without_answer_model(self):
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["required"])),
            [fragment("proposal.needs_clarification", summary="需要必填设置", question="姓名必填吗？")],
            answers=[{"kind": "text", "text": "看情况"}, {"kind": "text", "text": "必填"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(run.step.clarification.request.await_count, 2)
        self.assertTrue(result["output"]["form_proposal"]["actions"][0]["payload"]["value"])

    async def test_explicit_pause_resumes_same_snapshot_with_new_request_id(self):
        run = self.runner(plan(item(label="性别", component="SelectSingle")), [creation("性别", "SelectSingle")],
            answers=[{"kind": "selected", "selected_option_id": "workflow:pause"}])
        first = await self.finish(run)
        self.assertEqual(first["output"]["form_proposal"]["status"], "needs_clarification", first)
        checkpoint = first["output"]["form_proposal"]["componentWork"]
        next_context = deepcopy(run.step.context)
        next_context["requestId"] = "resume-round-2"
        resumed = self.runner(None, [], context=next_context, answers=[{"kind": "text", "text": "男、女"}])
        resumed.step.inputs = {"resume_component_workflow": checkpoint}
        result = await self.finish(resumed)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["requestId"], "resume-round-2")
        self.assertEqual(resumed.calls, [])
        changed = self.runner(None, [], context=next_context)
        changed.step.context["currentSchema"]["fields"][0]["props"]["placeholder"] = "changed"
        changed.step.inputs = {"resume_component_workflow": checkpoint}
        self.assertEqual((await self.run_step(changed, workflow.WORK_PLAN_STEP))["status"], "failed")

    async def test_explicit_pause_returns_checkpoint_and_resume_next_answer(self):
        question = fragment("proposal.needs_clarification", summary="需要明确范围", question="请明确当前业务范围？")
        run = self.runner(plan(item()), [deepcopy(question) for _ in range(9)],
            answers=[{"kind": "text", "text": "还不确定"} for _ in range(8)] + [
                {"kind": "selected", "selected_option_id": "workflow:pause"}])
        first = await self.finish(run)
        self.assertEqual(first["status"], "completed", first)
        proposal = first["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "needs_clarification", proposal)
        self.assertNotIn("actions", proposal)
        checkpoint = proposal["componentWork"]
        self.assertEqual(checkpoint["items"][0]["completedGroups"], 0)
        self.assertEqual(len(checkpoint["clarificationHistory"]), 8)
        resumed = self.runner(plan(item()), [creation()], answers=[{"kind": "text", "text": "姓名"}])
        resumed.step.inputs = {"resume_component_workflow": checkpoint}
        result = await self.finish(resumed)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(resumed.calls), 1)
        self.assertEqual(len(resumed.calls[0]["input_data"]["clarification_history"]), 9)

    async def test_scene_three_recommendations_and_other_preserved(self):
        choices = [{"label": name, "description": name + "登记字段"} for name in ("入职", "采购", "学生")]
        run = self.runner(plan(item(), question="要准备哪种表单？", scenario_options=choices),
            [plan(item()), creation()], answers=[{"kind": "selected", "selected_option_id": "other"},
                {"kind": "text", "text": "仅登记访客姓名"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        options = run.step.clarification.request.await_args_list[0].kwargs["options"]
        self.assertEqual([option["label"] for option in options[:4]], ["入职", "采购", "学生", "其他"])
        self.assertIn("仅登记访客姓名", json.dumps(run.calls[1]["input_data"], ensure_ascii=False))

    async def test_inline_unknown_field_collects_title_and_type_in_one_native_group(self):
        run = self.runner(plan(item(label=None, component=None)), [creation("访客姓名", "Input")])
        async def group(**kwargs):
            question = kwargs["questions"][0]
            leaf = next(option for option in question["options"][0]["children"] if option["label"] == "单行文本")
            value = {"schema": "form_field.custom.v1", "title": "访客姓名", "typeOptionId": leaf["id"]}
            return {"kind": "group", "answers": {question["id"]: {"kind": "text", "text": json.dumps(value)}}}
        run.step.clarification.request_group = AsyncMock(side_effect=group)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        run.step.clarification.request_group.assert_awaited_once()
        run.step.clarification.request.assert_not_awaited()

    async def test_xlsx_scope_question_answer_reextracts_in_independent_plan_step(self):
        from test_excel_requirements import source
        raw = source(status="needs_clarification", question="请确认只导入字段说明工作表吗？",
                     rows=[["姓名", "单行文本", "是", "", ""]])
        fixed = source(rows=[["姓名", "单行文本", "是", "", ""]])
        run = self.runner(plan(item(), intent="form_creation", excel_source=raw),
            [plan(item(), intent="form_creation", excel_source=fixed)], answers=[{"kind": "text", "text": "只导入字段说明"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_no_authorization_query_copy_and_undo_never_publish_actions(self):
        cases = [
            (item("property_query", "原姓名", "Input", "existing", ["label"]), fragment("form.property.query", node_id="existing", property="label")),
            (item("property_undo", None, None), fragment("form.property.undo", transaction_id="not-real"))]
        for work, response in cases:
            run = self.runner(plan(work, intent="other"), [response])
            result = await self.finish(run)
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
            self.assertNotIn("actions", result["output"]["form_proposal"])

    async def test_eight_real_groups_complete_in_all_eight_round_slots(self):
        values = {"label": "采购流程", "description": "用途", "descriptionDisplay": "text", "required": True,
                  "edit": True, "display": True, "disableManualEdit": False, "titleHidden": False}
        context = host()
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", list(values))), [], context=context)
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.inputs["items"][0]["groups"] = [[prop] for prop in values]
        async def generate(**kwargs):
            prop = kwargs["input_data"]["component_work"]["properties"][0]
            run.calls.append(kwargs)
            return kwargs["compiler"](fragment("form.property.change", node_id="existing", property=prop,
                                               operation="set", value=values[prop]), None)
        run.step.native_capability.generate.side_effect = generate
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(result["output"]["form_proposal"]["actions"]), 8)
        self.assertEqual(len(run.calls), 9)

    async def test_final_compile_completion_resumes_without_regenerating_components(self):
        class Waiting(Exception): pass
        run = self.runner(plan(item(), item(label="性别", component="SelectSingle")), [])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        for index, target in enumerate(run.step.inputs["items"]):
            target.update(status="complete", completedGroups=len(target["groups"]), field={
                "label": target["label"], "component_name": target["component_name"],
                "name": f"field_{index}", "client_ref": target["itemId"]})
        run.step.inputs["items"][0]["field"]["required"] = True
        original = deepcopy(run.step.inputs)
        run.step.clarification.request.side_effect = Waiting()
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.ASSEMBLE_STEP)
        prompt = run.step.clarification.request.await_args.kwargs
        run.step.inputs = original
        run.step.resume_metadata = {"clarification_key": prompt["key"]}
        async def answer(**kwargs):
            self.assertEqual(kwargs, prompt)
            return {"kind": "text", "text": "男、女"}
        run.step.clarification.request.side_effect = answer
        result = await self.run_step(run, workflow.ASSEMBLE_STEP)
        self.assertEqual(result["status"], "completed", result)
        result = await self.run_step(run, "form.proposal.generate")
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertTrue(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(run.step.clarification.request.await_count, 2)
        self.assertIn("性别", run.step.clarification.request.await_args.kwargs["question"])
        self.assertEqual(len(run.calls), 1)

    async def test_property_prerequisite_is_asked_and_not_guessed(self):
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["customTitle"])),
            [fragment("form.property.change", node_id="existing", property="customTitle", operation="set", value="明确标题")])
        async def answer(**kwargs):
            self.assertIn("自定义标题", kwargs["question"])
            return {"kind": "selected", "selected_option_id": kwargs["options"][0]["id"]}
        run.step.clarification.request.side_effect = answer
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 2)
        self.assertEqual(run.step.clarification.request.await_count, 1)
        props = {action["payload"]["property"]: action for action in proposal["actions"]}
        self.assertIn(props["enableCustomTitle"]["actionId"], props["customTitle"]["dependsOn"])

    async def test_partial_candidate_values_can_change_before_save_and_omitted_values_survive(self):
        partial = {"plan_items": [
            {"capability": "proposal.needs_clarification", "slots": {"summary": "缺少范围", "question": "请明确业务范围？"}},
            {"capability": "form.field.define", "slots": {"label": "姓名", "component_name": "Input", "required": True}}]}
        run = self.runner(plan(item()), [partial, creation(required=False)], answers=[{"kind": "text", "text": "只需要姓名"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertFalse(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])
        run = self.runner(plan(item()), [partial, creation(placeholder="请输入姓名")], answers=[{"kind": "text", "text": "只需要姓名"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertTrue(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])

    async def test_conversion_confirmation_pause_and_new_request_resume_keeps_decision(self):
        from test_conversion_guidance import conversion_context
        context = conversion_context("Radio.Group")
        context["currentSchema"]["fields"][0]["props"]["options"] = [
            {"primaryKey": "a", "label": "甲", "value": "1"}, {"primaryKey": "b", "label": "乙", "value": "2"}]
        run = self.runner(plan(item("form_actions", "申请说明", "Radio.Group", "existing", capability="form.convert_component")),
            [fragment("form.convert_component", payload={"nodeId": "existing", "componentName": "Input.TextArea", "props": {}})], context=context,
            answers=[{"kind": "selected", "selected_option_id": "continue"}, {"kind": "selected", "selected_option_id": "workflow:pause"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        checkpoint = result["output"]["form_proposal"]["componentWork"]
        context["requestId"] = "conversion-resume"
        resumed = self.runner(None, [], context=context, answers=[{"kind": "text", "text": "6"}])
        resumed.step.inputs = {"resume_component_workflow": checkpoint}
        result = await self.finish(resumed)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(resumed.step.clarification.request.await_count, 1)
        self.assertEqual(resumed.calls, [])

    async def test_conversion_binds_missing_target_to_frozen_work_item(self):
        from test_conversion_guidance import conversion_context
        context = conversion_context("Input")
        work = item("form_actions", "工作交接说明", "Input", "existing", ["rows"],
                    capability="form.convert_component", target_component_name="Input.TextArea",
                    confirmed=[{"property": "rows", "value": 3}])
        run = self.runner(plan(work), [
            fragment("form.convert_component", payload={
                "componentName": "Input.TextArea", "props": {"rows": 3},
            }),
        ], context=context)

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["nodeId"], "existing")
        self.assertEqual(proposal["actions"][0]["payload"]["componentName"], "Input.TextArea")
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["rows"], 3)

    async def test_conversion_normalizes_registered_chinese_target_label(self):
        from test_conversion_guidance import conversion_context
        context = conversion_context("Input")
        work = item("form_actions", "工作交接说明", "Input", "existing", ["rows"],
                    capability="form.convert_component", target_component_name="Input.TextArea",
                    confirmed=[{"property": "rows", "value": 3}])
        run = self.runner(plan(work), [
            fragment("form.convert_component", payload={
                "nodeId": "existing", "componentName": "多行文本", "props": {"rows": 3},
            }),
        ], context=context)

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["componentName"], "Input.TextArea")

    async def test_conversion_binds_source_component_echo_to_frozen_choice_target(self):
        from test_conversion_guidance import conversion_context
        for payload in (
            {"componentName": "Radio.Group", "props": {}},
            {"componentName": "Radio.Group", "targetComponentName": "下拉单选", "props": {}},
        ):
            with self.subTest(payload=payload):
                context = conversion_context("Radio.Group")
                context["currentSchema"]["fields"][0]["props"]["options"] = [
                    {"primaryKey": "a", "label": "电话", "value": "1"},
                    {"primaryKey": "b", "label": "上门", "value": "2"},
                ]
                work = item("form_actions", "回访方式", "Radio.Group", "existing", [],
                            capability="form.convert_component", target_component_name="SelectSingle")
                run = self.runner(plan(work), [fragment("form.convert_component", payload=payload)],
                    context=context,
                    answers=[{"kind": "selected", "selected_option_id": "continue"}])

                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["actions"][0]["payload"]["componentName"], "SelectSingle")

    async def test_conversion_still_rejects_a_different_target_component(self):
        from test_conversion_guidance import conversion_context
        context = conversion_context("Input")
        work = item("form_actions", "工作交接说明", "Input", "existing", ["rows"],
                    capability="form.convert_component", target_component_name="Input.TextArea")
        run = self.runner(plan(work), [
            fragment("form.convert_component", payload={
                "nodeId": "existing", "componentName": "NumberPicker", "props": {"rows": 3},
            }),
        ], context=context)

        result = await self.finish(run)

        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "component_fragment_scope_mismatch")
        self.assertFalse(run.delivered)

    async def test_xlsx_range_answer_cannot_replace_real_material(self):
        from test_excel_requirements import source
        raw = source(status="needs_clarification", question="请明确范围")
        altered = source(rows=[["被改写", "单行文本", "", "", ""]])
        run = self.runner(plan(item(), intent="form_creation", excel_source=raw),
            [plan(item(), intent="form_creation", excel_source=altered)], answers=[{"kind": "text", "text": "只导入字段说明"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("原始", result["summary"])

    async def test_final_only_gap_reopens_one_component_without_regenerating_others(self):
        run = self.runner(plan(item(), item(label="性别", component="SelectSingle")),
            [creation(required=True), creation("性别", "SelectSingle", options=[{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])])
        for key in run.keys[:run.keys.index(workflow.ASSEMBLE_STEP)]:
            self.assertEqual((await self.run_step(run, key))["status"], "completed")
        frozen = deepcopy(run.step.inputs["items"][0])
        original = workflow.compile_form_proposal
        def gap(ir, host, **kwargs):
            if len(ir["plan_items"]) == 3:
                return original({"plan_items": [{"capability": "proposal.needs_clarification", "slots": {
                    "summary": "请补充第二组件的业务范围。", "question": "性别字段适用哪类登记？"}}]}, host)
            return original(ir, host, **kwargs)
        run.step.clarification.request.side_effect = [{"kind": "selected", "selected_option_id": "component_02"}]
        with patch.object(workflow, "compile_form_proposal", side_effect=gap):
            self.assertEqual((await self.run_step(run, workflow.ASSEMBLE_STEP))["status"], "completed")
        result = await self.run_step(run, "form.proposal.generate")
        checkpoint = result["output"]["form_proposal"]["componentWork"]
        self.assertEqual(checkpoint["items"][0], frozen)
        self.assertEqual(checkpoint["pending"]["component"], 1)
        self.assertEqual(checkpoint["items"][1]["status"], "pending")
        response = creation("性别", "SelectSingle", options=[{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])
        resumed = self.runner(plan(item()), [response], answers=[{"kind": "text", "text": "学生登记"}])
        resumed.step.inputs = {"resume_component_workflow": checkpoint}
        result = await self.finish(resumed)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(resumed.calls), 1)
        self.assertEqual(resumed.calls[0]["input_data"]["component_work"]["itemId"], "component_02")
        self.assertTrue(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])

    async def test_eight_groups_with_generic_followup_finish_in_same_run(self):
        values = {"label": "采购流程", "description": "用途", "descriptionDisplay": "text", "required": True,
                  "edit": True, "display": True, "disableManualEdit": False, "titleHidden": False}
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", list(values),
                                    confirmed=[{"property": "label", "value": "采购流程"}])), [])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.inputs["items"][0]["groups"] = [[prop] for prop in values]
        count = 0
        async def generate(**kwargs):
            nonlocal count
            run.calls.append(kwargs)
            count += 1
            if count == 1:
                response = fragment("proposal.needs_clarification", summary="范围未明", question="本字段用于哪种登记？")
            else:
                work = kwargs["input_data"]["component_work"]
                prop = work["groups"][0][0] if "groups" in work else work["properties"][0]
                response = fragment("form.property.change", node_id="existing", property=prop, operation="set", value=values[prop])
            return kwargs["compiler"](response, None)
        run.step.native_capability.generate.side_effect = generate
        run.step.clarification.request.side_effect = [{"kind": "text", "text": "采购登记"}]
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 8)
        self.assertEqual(count, 9)
        self.assertEqual(run.calls[-1]["input_data"]["component_work"]["properties"], ["titleHidden"])
        self.assertEqual([entry["text"] for entry in run.calls[-1]["input_data"]["clarification_history"]], ["采购登记"])
        self.assertEqual(len(run.delivered), 1)

    async def test_unavailable_and_unsupported_xlsx_do_not_ask_business_values(self):
        from test_excel_requirements import source
        for status in ("unsupported", "unavailable"):
            attachment = source(status=status, question="本材料暂不支持")
            run = self.runner(plan(item(), excel_source=attachment), [])
            run.step.inputs = {"original_request": "根据附件整理字段。", "excel_source": attachment}
            result = await self.finish(run)
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
            run.step.clarification.request.assert_not_awaited()
            self.assertEqual(len(run.calls), 1)

    async def test_composite_property_pause_reuses_answered_members_without_model(self):
        response = fragment("proposal.needs_clarification", summary="请补充选择限制", question="最多允许选择几项及提示？")
        context = host()
        context["currentSchema"]["fields"][0]["componentName"] = "SelectMulti"
        context["nodePolicies"]["existing"] = policy("SelectMulti")
        run = self.runner(plan(item("property_changes", "原姓名", "SelectMulti", "existing", ["selectionLimit"])), [response], context=context)
        async def answer(**kwargs):
            if "需要设置提示内容" in kwargs["question"]:
                return {"kind": "selected", "selected_option_id": kwargs["options"][0]["id"]}
            if "提示内容是什么" in kwargs["question"]:
                return {"kind": "selected", "selected_option_id": "workflow:pause"}
            return {"kind": "text", "text": "3"}
        run.step.clarification.request.side_effect = answer
        result = await self.finish(run)
        checkpoint = result["output"]["form_proposal"]["componentWork"]
        self.assertEqual(len(checkpoint["pending"]["nativeAnswers"]), 2)
        resumed = self.runner(None, [], context=context, answers=[{"kind": "text", "text": "最多选择三项"}])
        resumed.step.inputs = {"resume_component_workflow": checkpoint}
        result = await self.finish(resumed)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["value"], {"count": 3, "message": "最多选择三项"})
        self.assertEqual(resumed.step.clarification.request.await_count, 1)
        self.assertEqual(resumed.calls, [])

    async def test_known_value_cannot_be_replaced_by_clear_after_generic_answer(self):
        partial = {"plan_items": [
            {"capability": "proposal.needs_clarification", "slots": {"summary": "范围未明", "question": "请明确用途"}},
            {"capability": "form.property.change", "slots": {"node_id": "existing", "property": "description", "operation": "set", "value": "原要求"}}]}
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["description"])),
            [fragment("form.property.change", node_id="existing", property="description", operation="clear")],
            answers=[{"kind": "text", "text": "采购登记"}])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        run.step.inputs["pending"] = {"component": 0, "group": 0, "entries": partial["plan_items"], "needsInterpretation": True}
        run.step.inputs["items"][0]["confirmed"] = [{"property": "description", "value": "原要求"}]
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("冻结", result["summary"])

    async def test_answer_model_post_callback_snapshot_change_is_rejected(self):
        question = fragment("proposal.needs_clarification", summary="需要范围", question="用于哪类登记？")
        run = self.runner(plan(item()), [question], answers=[{"kind": "text", "text": "学生登记"}])
        generate = run.step.native_capability.generate.side_effect
        async def after(**kwargs):
            if "clarification_answer" not in kwargs.get("input_data", {}):
                return await generate(**kwargs)
            result = kwargs["compiler"](creation(), None)
            run.step.context["target"]["revision"] = "changed-after-compiler"
            return result
        run.step.native_capability.generate.side_effect = after
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)

    async def test_checkpoint_excludes_host_credentials_and_respects_runtime_budget(self):
        run = self.runner(plan(item()), [creation()])
        run.step.context.update(request_token="secret-request-token", service_config={"base_url": "private-service"})
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        serialized = json.dumps(run.step.inputs, ensure_ascii=False)
        for excluded in ("secret-request-token", "private-service", "currentSchema", "capabilities", "nodePolicies"):
            self.assertNotIn(excluded, serialized)
        self.assertLess(len(serialized.encode()), 64000)
        run = self.runner(plan(item()), [creation()])
        run.step.inputs = "完整需求" * (400 * 1024)
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("未截断", result["summary"])

    async def test_unsupported_component_is_not_marked_complete(self):
        context = host()
        context["nodePolicies"]["existing"]["lockedProperties"] = ["label"]
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["label"])),
            [fragment("form.property.change", node_id="existing", property="label", operation="set", value="新姓名")], context=context)
        end = run.keys.index(workflow.PROCESS_STEP)
        for key in run.keys[:end + 1]:
            self.assertEqual((await self.run_step(run, key))["status"], "completed")
        self.assertIn("terminalIR", run.step.inputs)
        self.assertEqual(run.step.inputs["items"][0]["completedGroups"], 0)
        self.assertEqual(run.step.inputs["items"][0]["status"], "pending")

    async def test_form_title_and_frozen_values_reach_component_generation_and_final(self):
        run = self.runner(plan(item(confirmed=[{"property": "required", "value": True}]),
                               intent="form_creation", title="访客登记"), [creation(required=True)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["presentation"]["title"], "访客登记")
        self.assertEqual(run.calls[1]["input_data"]["component_work"]["confirmed"], [{"property": "required", "value": True}])
        malformed = item()
        malformed.pop("confirmed")
        rejected = self.runner(plan(malformed), [])
        self.assertEqual((await self.run_step(rejected, workflow.WORK_PLAN_STEP))["status"], "failed")

    async def test_scope_replan_preserves_known_name_type_and_explicit_values(self):
        initial = item(confirmed=[{"property": "required", "value": True}], name="applicant_name")
        run = self.runner(plan(initial, question="用于哪类登记？"),
            [plan(item()), creation(required=True)], answers=[{"kind": "text", "text": "采购登记"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        props = result["output"]["form_proposal"]["actions"][0]["payload"]["props"]
        self.assertTrue(props["required"])
        self.assertEqual(props["name"], "applicant_name")
        self.assertEqual(props["label"], "姓名")
        self.assertEqual(run.calls[2]["input_data"]["component_work"]["component_name"], "Input")

    async def test_scope_answer_can_change_a_planned_creation_type(self):
        initial = item(label="请假天数", component="NumberPicker", name="leave_days",
                       confirmed=[{"property": "required", "value": True}])
        run = self.runner(plan(initial, question="请假天数保留原表文本还是改为数字？"),
            [plan(item(label="请假天数", component="Input")), creation("请假天数")],
            answers=[{"kind": "text", "text": "保留原表文本"}])

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        action, = proposal["actions"]
        self.assertEqual(action["payload"]["componentName"], "Input")
        self.assertEqual(action["payload"]["props"]["name"], "leave_days")
        self.assertTrue(action["payload"]["props"]["required"])
        previous = run.calls[1]["input_data"]["user_input"]["previous_plan"]["items"][0]
        self.assertEqual(previous["component_name"], "NumberPicker")
        self.assertEqual(previous["name"], "leave_days")
        run.step.clarification.request.assert_awaited_once()

    async def test_leave_document_scope_answer_preserves_text_fields_and_other_requirements(self):
        fields = [
            {"field": {"label": "姓名", "component_name": "Input"}, "source_text": "姓　　名"},
            {"field": {"label": "请假类型", "component_name": "SelectSingle", "options": [
                {"label": label, "value": str(index)} for index, label in enumerate(
                    ("事假", "病假", "年休假", "调休", "婚假", "产假／陪产假", "丧假", "其他"), 1)
            ]}, "source_text": "□ 事假　□ 病假　□ 年休假　□ 调休　□ 婚假　□ 产假／陪产假　□ 丧假　□ 其他"},
            {"field": {"label": "开始时间", "component_name": "DatePicker"},
             "source_text": "开始时间：年　月　日　时　分"},
            {"field": {"label": "结束时间", "component_name": "DatePicker"},
             "source_text": "结束时间：年　月　日　时　分"},
            {"field": {"label": "请假天数", "component_name": "NumberPicker"},
             "source_text": "请假天数：共计　天（　小时）"},
            {"field": {"label": "工作交接", "component_name": "Input.TextArea"},
             "source_text": "工作交接：交接人：　联系电话："},
            {"field": {"label": "备注", "component_name": "Input.TextArea"}, "source_text": "备　　注"},
        ]
        source = {"status": "ready", "coverage_assessment": "complete", "fields": fields,
                  "unsupported_requirements": [], "form_title": "请假申请单"}
        updated = deepcopy(source)
        for entry in updated["fields"][2:6]:
            entry["field"]["component_name"] = "Input"
        question = "开始/结束时间、请假天数、工作交接保留原表写法，还是拆分为结构化字段？"
        answer = "保留原表写法：开始/结束时间、请假天数、工作交接各作为一个文本字段"
        evidence = {"status": "complete", "coverage": {"complete": True}, "messages": [
            {"role": "assistant", "content": "\n".join(entry["source_text"] for entry in fields)}]}
        for blank in (False, True):
            with self.subTest(blank=blank):
                context = host()
                if blank:
                    context["canvas"]["isBlank"] = True
                    context["currentSchema"]["fields"] = []
                    context["nodePolicies"] = {}
                    context["selection"] = {}
                original = deepcopy(context)
                mode = "replace_empty_form" if blank else "append"
                run = self.runner(plan(intent="form_creation", mode=mode, document_source=source,
                                       question=question),
                    [plan(intent="form_creation", mode=mode, document_source=updated)],
                    context=context, answers=[{"kind": "text", "text": answer}],
                    document_evidence=evidence)
                run.step.inputs = "解析请假申请单.docx的字段数据并生成表单"

                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["mode"], mode)
                self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                                 [entry["field"]["label"] for entry in fields])
                self.assertEqual([action["payload"]["componentName"] for action in proposal["actions"]],
                                 [entry["field"]["component_name"] for entry in updated["fields"]])
                options = proposal["actions"][1]["payload"]["props"]["options"]
                self.assertEqual([(option["label"], option["value"]) for option in options],
                                 [(option["label"], option["value"]) for option in fields[1]["field"]["options"]])
                self.assertEqual(run.step.document_evidence.read.await_count, 1)
                self.assertEqual(len(run.calls), 2)
                self.assertEqual(len(run.delivered), 1)
                run.step.clarification.request.assert_awaited_once()
                self.assertEqual(context, original)

    async def test_scope_replan_cannot_rewrite_creation_name_or_existing_identity(self):
        cases = [
            (item(name="applicant_name"), item(name="different_name")),
            (item("form_actions", "原姓名", "Input"),
             item("form_actions", "原姓名", "Input.TextArea")),
        ]
        for initial, updated in cases:
            with self.subTest(initial=initial):
                run = self.runner(plan(initial, question="是否保留原配置？"), [plan(updated)],
                    answers=[{"kind": "text", "text": "保留"}])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertIn("不能改写", result["summary"])
                self.assertFalse(run.delivered)

    async def test_document_replan_preserves_seed_identity_and_rejects_name_changes(self):
        source = {"status": "ready", "coverage_assessment": "complete", "fields": [{
            "field": {"label": "姓名", "component_name": "Input", "name": "applicant_name"},
            "source_text": "姓名（数据库字段名称：applicant_name）",
        }], "unsupported_requirements": []}
        for changed_name in (False, True):
            with self.subTest(changed_name=changed_name):
                updated = deepcopy(source)
                updated["fields"][0]["field"] = {"label": "姓名"}
                if changed_name:
                    updated["fields"][0]["field"]["name"] = "different_name"
                run = self.runner(plan(intent="form_creation", document_source=source,
                                       question="是否保留姓名字段？"),
                    [plan(intent="form_creation", document_source=updated)],
                    answers=[{"kind": "text", "text": "保留"}], document_evidence={
                        "status": "complete", "coverage": {"complete": True},
                        "messages": [{"role": "assistant", "content": source["fields"][0]["source_text"]}]})
                run.step.inputs = "根据上传的字段说明.docx生成表单"

                result = await self.finish(run)

                if changed_name:
                    self.assertEqual(result["status"], "failed", result)
                    self.assertIn("不能改写", result["summary"])
                    self.assertFalse(run.delivered)
                else:
                    self.assertEqual(result["status"], "completed", result)
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "ready", proposal)
                    action, = proposal["actions"]
                    self.assertEqual(action["payload"]["componentName"], "Input")
                    self.assertEqual(action["payload"]["props"]["name"], "applicant_name")
                    run.step.clarification.request.assert_awaited_once()
                    self.assertEqual(len(run.calls), 2)

    async def test_document_composites_split_before_native_type_question_and_deliver_one_batch(self):
        question = "请假天数含天和小时，工作交接含交接人和联系电话，申请人签字如何处理？"
        answer = "拆分复合项、签字用文本输入"
        fields = [
            {"field": {"label": label, **({"component_name": "Input"} if label == "姓名" else {})},
             "source_text": text, "location": f"第{index}行"}
            for index, (label, text) in enumerate((
                ("姓名", "姓名：____"), ("请假时长", "请假天数：共计__天（__小时）"),
                ("工作交接", "工作交接：交接人__ 联系电话__"), ("申请人签字", "申请人签字：____")), 1)
        ]
        source = {"status": "needs_clarification", "coverage_assessment": "complete",
                  "fields": fields, "unsupported_requirements": [], "question": question}
        updated = {**deepcopy(source), "status": "ready", "fields": [deepcopy(fields[0])]}
        updated.pop("question")
        for parent, children in ((fields[1], (("请假天数", None), ("请假小时数", "NumberPicker"))),
                                 (fields[2], (("交接人", "Input"), ("交接联系电话", "Input")))):
            for label, component in children:
                updated["fields"].append({
                    "field": {"label": label, **({"component_name": component} if component else {})},
                    "source_text": parent["source_text"], "location": parent["location"],
                    "split_from": {"label": parent["field"]["label"], "clarification_answer": answer},
                })
        updated["fields"].append({**deepcopy(fields[-1]),
                                  "field": {"label": "申请人签字", "component_name": "Input"}})
        evidence = {"status": "complete", "coverage": {"complete": True},
                    "messages": [{"role": "assistant", "content": "\n".join(entry["source_text"] for entry in fields)}]}
        for blank in (False, True):
            with self.subTest(blank=blank):
                context = host()
                if blank:
                    context["canvas"]["isBlank"] = True
                    context["currentSchema"]["fields"] = []
                    context["nodePolicies"] = {}
                    context["selection"] = {}
                mode = "replace_empty_form" if blank else "append"
                run = self.runner(plan(intent="form_creation", mode=mode, document_source=source),
                    [plan(intent="form_creation", mode=mode, document_source=updated)],
                    context=context, document_evidence=evidence, answers=[
                        {"kind": "text", "text": answer},
                        {"kind": "group", "answers": {"component_02:identity:control": {
                            "kind": "selected", "selected_option_id": "component:NumberPicker"}}},
                    ])
                run.step.clarification.request_group = run.step.clarification.request
                run.step.inputs = "解析请假申请单.docx，生成表单"

                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                actions = proposal["actions"]
                self.assertEqual([action["payload"]["props"]["label"] for action in actions],
                                 ["姓名", "请假天数", "请假小时数", "交接人", "交接联系电话", "申请人签字"])
                self.assertEqual([action["payload"]["componentName"] for action in actions],
                                 ["Input", "NumberPicker", "NumberPicker", "Input", "Input", "Input"])
                self.assertEqual(len({action["payload"]["props"]["name"] for action in actions}), 6)
                self.assertTrue(all("split_from" not in action["payload"] for action in actions))
                self.assertEqual(run.step.clarification.request.await_count, 2)
                run.step.document_evidence.read.assert_awaited_once()
                self.assertEqual(len(run.calls), 2)
                self.assertEqual(len(run.delivered), 1)
                self.assertEqual(run.step.context, context)

    async def test_document_split_provenance_and_original_requirements_remain_mandatory(self):
        document = load_compiler_module("document_requirements")
        parent = {"field": {"label": "工作交接"}, "source_text": "工作交接：交接人__ 联系电话__",
                  "location": "第3行"}
        previous = {"status": "ready", "coverage_assessment": "complete", "fields": [parent],
                    "unsupported_requirements": []}
        answer = "交接人和联系电话拆成两项"
        source = {**deepcopy(previous), "fields": [
            {"field": {"label": label, "component_name": "Input"}, "source_text": parent["source_text"],
             "location": parent["location"],
             "split_from": {"label": "工作交接", "clarification_answer": answer}}
            for label in ("交接人", "交接联系电话")
        ]}
        history = [{"question": "是否拆分？", "text": answer}]
        validated = document.validate_document_source(source, host(), previous_source=previous,
                                                      clarification_history=history)
        later = deepcopy(validated)
        for entry in later["fields"]:
            entry.pop("split_from")
        restored = document.validate_document_source(later, host(), previous_source=validated,
                                                     clarification_history=history)
        self.assertEqual(restored, validated)
        self.assertFalse(document.document_split_groups(restored, validated))
        for case in ("unanswered", "unknown_parent", "source_changed", "location_changed", "one_child",
                     "duplicate_child", "missing_required", "missing_other_field", "name_lost"):
            with self.subTest(case=case):
                before, after, answers = deepcopy(previous), deepcopy(source), deepcopy(history)
                if case == "unanswered":
                    answers = []
                elif case == "unknown_parent":
                    for entry in after["fields"]:
                        entry["split_from"]["label"] = "不存在的字段"
                elif case == "source_changed":
                    after["fields"][0]["source_text"] = "其他材料"
                elif case == "location_changed":
                    after["fields"][0]["location"] = "第4行"
                elif case == "one_child":
                    after["fields"].pop()
                elif case == "duplicate_child":
                    after["fields"][1]["field"]["label"] = "交接人"
                elif case == "missing_required":
                    before["fields"][0]["field"]["required"] = True
                    after["fields"][0]["field"]["required"] = True
                elif case == "name_lost":
                    before["fields"][0]["field"]["name"] = "handover"
                else:
                    before["fields"].append({"field": {"label": "备注"}, "source_text": "备注__"})
                with self.assertRaises(ValueError):
                    document.validate_document_source(after, host(), previous_source=before,
                                                      clarification_history=answers)

    async def test_document_split_checkpoint_resumes_type_question_without_replanning(self):
        class Waiting(Exception):
            pass
        answer = "拆分交接人和联系电话"
        source = {"status": "needs_clarification", "coverage_assessment": "complete", "fields": [
            {"field": {"label": "工作交接"}, "source_text": "工作交接：交接人__ 联系电话__"}],
            "unsupported_requirements": [], "question": "工作交接是否拆分？"}
        updated = {**deepcopy(source), "status": "ready", "fields": [
            {"field": {"label": "交接人", "component_name": "Input"},
             "source_text": source["fields"][0]["source_text"],
             "split_from": {"label": "工作交接", "clarification_answer": answer}},
            {"field": {"label": "交接联系电话"}, "source_text": source["fields"][0]["source_text"],
             "split_from": {"label": "工作交接", "clarification_answer": answer}},
        ]}
        updated.pop("question")
        run = self.runner(plan(intent="form_creation", document_source=source),
            [plan(intent="form_creation", document_source=updated)],
            answers=[{"kind": "text", "text": answer}], document_evidence={
                "status": "complete", "coverage": {"complete": True},
                "messages": [{"role": "assistant", "content": source["fields"][0]["source_text"]}]})
        run.step.inputs = "从交接单.docx生成字段"
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original = deepcopy(run.step.inputs)
        questions = []
        async def wait(**kwargs):
            questions.append(deepcopy(kwargs))
            raise Waiting()
        run.step.clarification.request_group = AsyncMock(side_effect=wait)
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(len(run.calls), 2)
        run.step.inputs = original
        run.step.resume_metadata = {"clarification_key": questions[0]["key"], "clarification_answer": {
            "kind": "group", "answers": {"component_02:identity:control": {
                "kind": "selected", "selected_option_id": "component:Input"}}}}
        async def resume(**kwargs):
            self.assertEqual(kwargs, questions[0])
            return run.step.resume_metadata["clarification_answer"]
        run.step.clarification.request_group = AsyncMock(side_effect=resume)
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         ["交接人", "交接联系电话"])
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(len(run.delivered), 1)
        run.step.document_evidence.read.assert_awaited_once()

    async def test_same_field_fragments_after_two_business_answers_coalesce_without_extra_field(self):
        work = item(label="请假天数", component="NumberPicker", properties=["precision"])
        question = {"capability": "proposal.needs_clarification", "slots": {
            "summary": "需要确认小数位数。", "question": "请假天数保留几位小数？",
            "clarification_kind": "other"}}
        responses = [
            plan(deepcopy(work)),
            {"plan_items": [question, *creation("请假天数", "NumberPicker")["plan_items"]]},
            {"plan_items": [*creation("请假天数", "NumberPicker")["plan_items"],
                            {"capability": "form.field.define", "slots": {"properties": {"precision": 1}}}]},
        ]
        original = deepcopy(responses)
        run = self.runner(plan(work, question="请假天数使用数字还是文本？"), responses,
                          answers=[{"kind": "text", "text": "数字"}, {"kind": "text", "text": "1位"}])

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        action, = proposal["actions"]
        self.assertEqual(action["payload"]["props"]["label"], "请假天数")
        self.assertEqual(action["payload"]["props"]["precision"], 1)
        self.assertEqual(run.step.clarification.request.await_count, 2)
        self.assertEqual(len(run.delivered), 1)
        self.assertEqual(responses, original)

    async def test_fragment_answer_coalesces_before_merging_previously_generated_configuration(self):
        work = item(label="请假天数", component="NumberPicker", properties=["precision", "innerAfter"])
        question = {"capability": "proposal.needs_clarification", "slots": {
            "summary": "需要确认单位和小数位数。", "question": "请确认请假天数的单位和小数位数。",
            "clarification_kind": "other"}}
        run = self.runner(plan(work), [
            {"plan_items": [question, *creation("请假天数", "NumberPicker",
                                               properties={"precision": 0})["plan_items"]]},
            {"plan_items": [
                *creation("请假天数", "NumberPicker", properties={"innerAfter": "天"})["plan_items"],
                {"capability": "form.field.define", "slots": {"properties": {"precision": 1}}},
            ]},
        ], answers=[{"kind": "text", "text": "单位天，保留1位小数"}])

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        action, = proposal["actions"]
        self.assertEqual(action["payload"]["props"]["precision"], 1)
        self.assertEqual(action["payload"]["props"]["innerAfter"], "天")

    async def test_creation_fragment_coalescing_does_not_allow_other_fields_conflicts_or_unknown_slots(self):
        for extra in (
            {"label": "小时数", "component_name": "NumberPicker"},
            {"label": "请假天数", "component_name": "Input"},
            {"name": "invented"},
            {"properties": {"precision": 2}},
            {"properties": {"unregistered": True}},
            {"properties": {"precision": 1.5}},
        ):
            with self.subTest(extra=extra):
                run = self.runner(plan(item(label="请假天数", component="NumberPicker", properties=["precision"])),
                    [{"plan_items": [
                        *creation("请假天数", "NumberPicker", properties={"precision": 1})["plan_items"],
                        {"capability": "form.field.define", "slots": extra},
                    ]}])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)

    async def test_scope_creation_type_change_still_checks_grants_and_preserved_properties(self):
        for blocked in ("grant", "incompatible_property"):
            with self.subTest(blocked=blocked):
                context = host()
                initial = item(label="请假天数", component="NumberPicker")
                if blocked == "grant":
                    restrict(context, {"components": {"Input": {"create": {"writableProps": ["name"]}}}})
                else:
                    initial["confirmed"] = [{"property": "precision", "value": 2}]
                run = self.runner(plan(initial, question="请假天数是否保留为文本？"),
                    [plan(item(label="请假天数")), creation("请假天数")], context=context,
                    answers=[{"kind": "text", "text": "保留为文本"}])

                result = await self.finish(run)

                self.assertEqual(result["status"], "failed", result)
                if blocked == "incompatible_property":
                    self.assertEqual(result["diagnostics"][0]["code"], "FORM_COMPONENT_PLAN_PROPERTIES_INVALID")
                else:
                    self.assertEqual(result["error_code"], "component_fragment_scope_mismatch")
                self.assertFalse(run.delivered)

    async def test_previous_plan_does_not_authorize_document_reading(self):
        initial = item(label="附件名称", requirements="用文本记录请假申请单.docx的文件名，不解析文件。")
        run = self.runner(plan(initial, question="附件名称保留原文字样吗？"),
            [plan(item(label="附件名称")), creation("附件名称")],
            answers=[{"kind": "text", "text": "保留"}],
            document_evidence={"status": "unavailable", "messages": []})
        run.step.inputs = "新增附件名称字段"

        result = await self.finish(run)

        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        run.step.document_evidence.read.assert_not_awaited()

    async def test_scope_replan_restores_omitted_existing_component_and_keeps_new_work(self):
        existing = item("property_changes", "原姓名", "Input", "existing", ["label"],
                        requirements="将姓名字段标题修改为申请人")
        run = self.runner(
            plan(existing, question="还需要新增哪些表单字段？"),
            [plan(item(label="部门", component="Input")),
             fragment("form.property.change", node_id="existing", property="label",
                      operation="set", value="申请人"),
             creation("部门")],
            answers=[{"kind": "text", "text": "新增部门字段"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["action"] for action in proposal["actions"]],
                         ["form.apply_property_change", "form.add_component"])
        self.assertEqual(proposal["actions"][0]["payload"]["value"], "申请人")
        self.assertEqual(proposal["actions"][1]["payload"]["props"]["label"], "部门")
        self.assertEqual(len(run.delivered), 1)

    async def test_xlsx_scope_answer_selects_real_tables_without_rewriting_cells(self):
        from test_excel_requirements import import_template_source
        raw = import_template_source()
        raw.update(status="needs_clarification", question="是否仅导入主表字段？")
        selected = deepcopy(raw)
        selected.update(status="ready", tables=[deepcopy(raw["tables"][0])])
        selected.pop("question")
        run = self.runner(plan(item(), intent="form_creation", excel_source=raw),
            [plan(item(), intent="form_creation", excel_source=selected)], answers=[{"kind": "text", "text": "仅导入主表"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["name"], "xm")
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(raw["status"], "needs_clarification")

    async def test_malformed_new_resume_checkpoint_fails_closed_without_model(self):
        for value in ([], {"version": "component-work.v1", "snapshotBinding": "x", "items": [None]},
                      {"version": "component-work.v1", "snapshotBinding": "x", "items": [{}]}):
            run = self.runner(None, [])
            run.step.inputs = {"resume_component_workflow": value}
            result = await self.run_step(run, workflow.WORK_PLAN_STEP)
            self.assertEqual(result["status"], "failed", result)
            self.assertEqual(run.calls, [])

    async def test_duplicate_confirmed_boolean_and_number_are_not_equal(self):
        for values in ((True, 1), (False, 0), (1, True)):
            run = self.runner(plan(item(confirmed=[{"property": "required", "value": value} for value in values])), [])
            result = await self.run_step(run, workflow.WORK_PLAN_STEP)
            self.assertEqual(result["status"], "failed", result)
            self.assertIn("冲突", result["summary"])
        run = self.runner(plan(item(confirmed=[{"property": "required", "value": True}] * 2)), [creation(required=True)])
        self.assertEqual((await self.finish(run))["output"]["form_proposal"]["status"], "ready")

    async def test_inline_custom_title_reasks_vague_instruction_and_json(self):
        titles = ["随便", "新增姓名并设置必填", '{"label":"姓名"}', "姓名，必填", "家属联系人（紧急）"]
        run = self.runner(plan(item(label=None, component=None)), [creation(titles[-1])])
        attempts = iter(titles)
        async def group(**kwargs):
            question = kwargs["questions"][0]
            leaf = next(option for option in question["options"][0]["children"] if option["label"] == "单行文本")
            value = {"schema": "form_field.custom.v1", "title": next(attempts), "typeOptionId": leaf["id"]}
            return {"kind": "group", "answers": {question["id"]: {"kind": "text", "text": json.dumps(value)}}}
        run.step.clarification.request_group = AsyncMock(side_effect=group)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["label"], titles[-1])
        self.assertEqual(run.step.clarification.request_group.await_count, len(titles))

    async def test_ordinary_title_question_reasks_instruction_json_and_preserves_valid_name(self):
        titles = ["改为姓名并设置必填", '{"label":"姓名"}', "随便", "联系人（备用）"]
        run = self.runner(plan(item()), [], answers=[{"kind": "text", "text": text} for text in titles])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        target = run.step.inputs["items"][0]
        target["label"] = None
        run.step.inputs["pending"] = {"component": 0, "group": 0, "entries": [
            {"capability": "form.field.define", "slots": {"component_name": "Input"}}]}
        start = run.keys.index(workflow.PROCESS_STEP)
        for key in run.keys[start:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["label"], titles[-1])
        self.assertEqual(run.step.clarification.request.await_count, len(titles))

    async def test_clarification_grant_and_lock_failures_preserve_compiler_unsupported_diagnostics(self):
        for blocked in ("grant", "lock"):
            context = host()
            if blocked == "grant":
                restrict(context, {"components": {"Input": {"properties": {"required": None}}}})
            else:
                context["nodePolicies"]["existing"]["lockedProperties"] = ["required"]
            response = fragment("proposal.needs_clarification", summary="需要必填配置", question="姓名必填吗？")
            run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["required"])), [response], context=context)
            expected = workflow.compile_form_proposal({"plan_items": [
                {"capability": "proposal.begin", "slots": {"summary": "校验", "result_kind": "property_changes"}},
                {"capability": "form.property.change", "slots": {"node_id": "existing", "property": "required", "operation": "set", "value": True}}]}, context)["output"]["form_proposal"]
            result = await self.finish(run)
            self.assertEqual(result["status"], "completed", result)
            proposal = result["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "unsupported", proposal)
            self.assertEqual(proposal["diagnostics"], expected["diagnostics"])
            self.assertNotIn("actions", proposal)
            run.step.clarification.request.assert_not_awaited()

    async def test_creation_title_plan_normalizes_before_grouping_and_freezing(self):
        run = self.runner(plan(item(properties=["title", "字段标题"], confirmed=[
            {"property": "title", "value": "姓名"}, {"property": "label", "value": "姓名"}])), [creation()])
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "completed", result)
        frozen = run.step.inputs["items"][0]
        self.assertEqual(frozen["properties"], ["label"])
        self.assertEqual(frozen["groups"], [["label"]])
        self.assertEqual(frozen["confirmed"], [{"property": "label", "value": "姓名"}])
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "姓名")
        self.assertEqual(run.calls[1]["input_data"]["component_work"]["properties"], ["label"])
        run.step.clarification.request.assert_not_awaited()

    async def test_creation_title_alias_does_not_bypass_frozen_value_checks(self):
        run = self.runner(plan(item(properties=["title"], confirmed=[
            {"property": "title", "value": "姓名"}, {"property": "label", "value": "联系人"}])), [])
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("冲突", result["summary"])
        run = self.runner(plan(item(properties=["title"], confirmed=[
            {"property": "title", "value": "姓名"}])), [creation("联系人")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)

    async def test_creation_title_alias_is_not_a_general_property_write_alias(self):
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["title"])),
            [fragment("form.property.change", node_id="existing", property="label", operation="set", value="联系人")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)
        run = self.runner(plan(item(properties=["unregisteredSetting"])), [creation()])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "component_creation_property_alignment_invalid")
        self.assertEqual(len(run.calls), 2)
        self.assertFalse(run.delivered)

    async def test_unsaved_planned_options_can_be_updated(self):
        options = [{"label": "阅读", "value": "1"}, {"label": "运动", "value": "2"}]
        work = item(label="兴趣", component="CheckboxGroup", properties=["options"],
                    confirmed=[{"property": "options", "value": options}])
        run = self.runner(plan(work), [creation("兴趣", "CheckboxGroup")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["options"], options)
        run.step.clarification.request.assert_not_awaited()
        run = self.runner(plan(work), [creation("兴趣", "CheckboxGroup", options=[{"label": "跳舞", "value": "1"}])])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["options"],
                         [{"label": "跳舞", "value": "1"}])
        self.assertTrue(run.delivered)

    async def test_planned_missing_options_reach_native_clarification_for_all_choice_components(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            with self.subTest(component=component):
                run = self.runner(plan(item(label="兴趣", component=component, properties=["label", "options"],
                    confirmed=[{"property": "label", "value": "兴趣"}])), [creation("兴趣", component)],
                    answers=[{"kind": "text", "text": "阅读、运动"}])
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["actions"][0]["payload"]["props"]["options"],
                    [{"label": "阅读", "value": "1"}, {"label": "运动", "value": "2"}])
                run.step.clarification.request.assert_awaited_once()
                self.assertEqual(len(run.calls), 2)

    async def test_student_form_captured_title_plan_clarifies_only_missing_options(self):
        fields = [("姓名", "Input"), ("年龄", "NumberPicker"), ("性别", "Radio.Group"),
                  ("兴趣", "CheckboxGroup"), ("学科", "SelectSingle")]
        context = host()
        context["canvas"]["isBlank"] = True
        context["currentSchema"]["fields"] = []
        context["nodePolicies"] = {}
        run = self.runner(plan(*(item(label=label, component=component,
            properties=["title"] + (["options"] if index >= 2 else []),
            confirmed=[{"property": "title", "value": label}])
            for index, (label, component) in enumerate(fields)), intent="form_creation", mode="replace_empty_form",
            title="学生信息表"), [creation(label, component) for label, component in fields], context=context,
            answers=[{"kind": "text", "text": text} for text in ("男、女", "阅读、运动", "语文、数学、英语")])
        run.step.inputs = "生成一个简单的学生信息表字段有：姓名、年龄、性别、兴趣，学科"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["presentation"]["title"], "学生信息表")
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
        actions = proposal["actions"]
        self.assertEqual([action["payload"]["props"]["label"] for action in actions], [label for label, _ in fields])
        self.assertEqual([action["payload"]["componentName"] for action in actions], [component for _, component in fields])
        self.assertEqual([[option["label"] for option in action["payload"]["props"]["options"]] for action in actions[2:]],
                         [["男", "女"], ["阅读", "运动"], ["语文", "数学", "英语"]])
        for action in actions:
            self.assertNotIn("required", action["payload"]["props"])
        questions = run.step.clarification.request.await_args_list
        self.assertEqual(len(questions), 3)
        for question, label in zip(questions, ["性别", "兴趣", "学科"]):
            self.assertIn(label, question.kwargs["question"])
        self.assertEqual(len(run.calls), 6)
        self.assertEqual(len(run.delivered), 1)

    async def test_creation_menu_exposes_one_typed_location_per_configuration(self):
        for component, properties in (
            ("Input", ["label", "name", "required", "placeholder", "description", "unregisteredSetting"]),
            ("SelectSingle", ["label", "name", "required", "placeholder", "options", "description", "size"]),
        ):
            with self.subTest(component=component):
                run = self.runner(plan(item(component=component, properties=properties)), [
                    {"capability": "form.work.resolve_properties", "slots": {
                        "mappings": [{"source": "unregisteredSetting", "property": None}]}}])
                result = await self.run_step(run, workflow.WORK_PLAN_STEP)
                if "unregisteredSetting" in properties:
                    self.assertEqual(result["output"]["items"][0]["unresolvedPlanProperties"], ["unregisteredSetting"])
                    result = await self.run_step(run, workflow.PROCESS_STEP)
                    self.assertEqual(result["error_code"], "component_creation_property_alignment_invalid")
                    run = self.runner(plan(item(component=component, properties=[prop for prop in properties
                        if prop != "unregisteredSetting"])), [])
                    result = await self.run_step(run, workflow.WORK_PLAN_STEP)
                self.assertEqual(result["status"], "completed", result)
                work = run.step.inputs["items"][0]
                menu, _ = workflow._menu(work, work["groups"][0], workflow.normalize_host_context(run.step), 0)
                schema = next(entry["slots_schema"] for entry in menu if entry["capability"] == "form.field.define")
                slots = schema["properties"]
                semantic = slots["properties"]["properties"]
                raw = slots["props"]["properties"]
                self.assertFalse(set(semantic) & {"label", "name", "required", "placeholder", "options"}, semantic)
                self.assertNotIn("unregisteredSetting", semantic)
                self.assertFalse(set(semantic) & set(raw), (semantic, raw))
                self.assertFalse(set(raw) & {"label", "name", "required", "placeholder", "options"}, raw)
                self.assertIn("description", semantic)
                self.assertEqual(semantic["description"]["type"], "string")
                self.assertTrue(all(semantic.values()), semantic)
        context = host()
        restrict(context, {"components": {"Input": {"create": {"properties": {"description": {"operations": []}}}}}})
        run = self.runner(plan(item(properties=["description"])), [], context=context)
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        work = run.step.inputs["items"][0]
        menu, _ = workflow._menu(work, work["groups"][0], workflow.normalize_host_context(run.step), 0)
        schema = next(entry["slots_schema"] for entry in menu if entry["capability"] == "form.field.define")
        self.assertNotIn("description", schema["properties"]["properties"]["properties"])

    async def test_creation_menu_keeps_semantic_value_constraints_in_every_group(self):
        run = self.runner(plan(item(properties=["description", "size"])), [])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        work = run.step.inputs["items"][0]
        context = workflow.normalize_host_context(run.step)
        for index in (0, 1):
            with self.subTest(index=index):
                menu, _ = workflow._menu(work, ["description", "size"], context, index)
                schema = next(entry["slots_schema"] for entry in menu if entry["capability"] == "form.field.define")
                semantic = schema["properties"]["properties"]["properties"]
                self.assertEqual(semantic["description"]["type"], "string")
                self.assertEqual(semantic["size"]["enum"], ["small", "medium", "large"])
                if index:
                    self.assertEqual(set(schema["properties"]), {"properties"})
        for values in ({"description": 42}, {"description": "说明", "size": "unregistered-size"}):
            run = self.runner(plan(item(properties=list(values))), [creation(properties=values)])
            result = await self.finish(run)
            self.assertEqual(result["status"], "failed", result)
            self.assertFalse(run.delivered)

    async def test_schema_guided_student_form_does_not_duplicate_frozen_titles(self):
        fields = [("姓名", "Input"), ("年龄", "NumberPicker"), ("性别", "Radio.Group"),
                  ("兴趣", "CheckboxGroup"), ("学科", "SelectSingle")]
        context = host()
        context["canvas"]["isBlank"] = True
        context["currentSchema"]["fields"] = []
        context["nodePolicies"] = {}

        def response(kwargs):
            work = kwargs["input_data"]["component_work"]
            menu = next(entry for entry in kwargs["allowed_capabilities"] if entry["capability"] == "form.field.define")
            slots = menu["slots_schema"]["properties"]
            # Exercise the old valid menu choice, rather than a hand-corrected model response.
            values = ({"properties": {"label": work["label"]}} if "label" in slots["properties"]["properties"]
                      else {"label": work["label"]})
            return fragment("form.field.define", component_name=work["component_name"], **values)

        run = self.runner(plan(*(item(label=label, component=component, properties=["label"] +
            (["options"] if index >= 2 else []), confirmed=[{"property": "label", "value": label}])
            for index, (label, component) in enumerate(fields)), intent="form_creation", mode="replace_empty_form",
            title="学生信息表"), [response] * 5, context=context,
            answers=[{"kind": "text", "text": text} for text in ("男、女", "阅读、运动", "语文、数学")])
        run.step.inputs = "生成一个简单的学生信息表字段有：姓名、年龄、性别、兴趣，学科"
        for key in run.keys:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
            if key != run.keys[-1]:
                self.assertFalse(run.delivered)
                for work in run.step.inputs["items"]:
                    for value in [work.get("field", {}), *[entry["slots"] for entry in work.get("fragments", [])]]:
                        self.assertFalse(set(value.get("properties", {})) & {"label", "required", "placeholder", "options"}, value)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         [label for label, _ in fields])
        self.assertEqual(run.step.clarification.request.await_count, 3)
        self.assertEqual(len(run.calls), 6)
        self.assertEqual(len(run.delivered), 1)

    async def test_conflicting_locations_and_unsupported_extension_basics_remain_rejected(self):
        values = {"label": "姓名", "name": "student_name", "required": True,
                  "placeholder": "请输入姓名", "options": [{"label": "甲", "value": "1"}]}
        conflicts = {"label": "其他姓名", "name": "other_name", "required": False,
                     "placeholder": "其他提示", "options": [{"label": "乙", "value": "2"}]}
        for prop, value in values.items():
            with self.subTest(prop=prop):
                work = item(properties=[prop], **({"name": value} if prop == "name" else {}))
                slots = {"component_name": "Input", "properties": {prop: conflicts[prop]}, prop: value}
                run = self.runner(plan(work), [fragment("form.field.define", **slots)])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)
        run = self.runner(plan(item(properties=["options"])),
            [fragment("form.field.define", component_name="Input", properties={"options": values["options"]})])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)
        for description in ("冲突说明", "另一说明"):
            run = self.runner(plan(item(label="学科", component="SelectSingle", properties=["description"],
                confirmed=[{"property": "description", "value": "保留说明"}])),
                [creation("学科", "SelectSingle", properties={"description": "保留说明"}, props={"description": description})])
            result = await self.finish(run)
            self.assertEqual(result["status"], "failed", result)
            self.assertFalse(run.delivered)

    async def test_basic_and_semantic_creation_values_keep_independent_authority(self):
        context = host()
        restrict(context, {"components": {"Input": {"create": {"writableProps": ["name"]}}}})
        response = fragment("proposal.unsupported", summary="本轮未授权新增字段标题。", code="UNSUPPORTED_CREATION_PROPERTY")
        run = self.runner(plan(item(properties=["label"])), [response], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(proposal["diagnostics"][0]["code"], "UNSUPPORTED_CREATION_PROPERTY")
        self.assertNotIn("form.field.define", [entry["capability"] for entry in run.calls[1]["allowed_capabilities"]])
        self.assertIn(workflow._COMPONENT_IR_STATUS_RULE, run.calls[1]["prompt_rules"])

    async def test_student_form_corrects_false_missing_input_refusal_once(self):
        context = host()
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        context["nodePolicies"] = {}
        restrict(context, {"components": {"Input": {"properties": {"label": None}}}})
        fields = [item(label="姓名"), item(label="年龄", component="NumberPicker")]
        refusal = fragment("proposal.unsupported", summary="平台没有提供姓名所需的Input组件。",
                           code="UNSUPPORTED_COMPONENT", request_intent="form_creation")
        run = self.runner(plan(*fields, intent="form_creation", mode="replace_empty_form", title="学生信息表"),
            [refusal, creation(required=True), creation("年龄", "NumberPicker")], context=context)
        run.step.inputs = "生成一个学生信息表，姓名必填，包含年龄"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]], ["姓名", "年龄"])
        self.assertTrue(proposal["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(len(run.calls), 4)
        request = run.calls[2]
        self.assertTrue(request["input_data"]["creation_refusal_correction"]["supported"])
        self.assertEqual(request["input_data"]["component_work"]["requirements"], fields[0]["requirements"])
        self.assertEqual(request["input_data"]["host_context"]["unavailableRequirements"], [])
        self.assertEqual(run.step.context, context)
        run.step.clarification.request.assert_not_awaited()

    async def test_false_component_refusal_is_bounded_and_real_restriction_is_preserved(self):
        refusal = fragment("proposal.unsupported", summary="本轮没有Input组件。", code="UNSUPPORTED_COMPONENT")
        run = self.runner(plan(item()), [deepcopy(refusal), deepcopy(refusal)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "component_creation_refusal_mismatch")
        self.assertEqual(result["diagnostics"][0]["code"], "FORM_CREATION_REFUSAL_CONTRADICTION")
        self.assertEqual(len(run.calls), 3)
        self.assertFalse(run.delivered)
        context = host()
        restrict(context, {"components": {"Input": {"create": None}}})
        run = self.runner(plan(item()), [deepcopy(refusal)], context=context)
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
        self.assertIn("未开放组件新增", result["output"]["form_proposal"]["summary"])
        self.assertEqual(len(run.calls), 2)
        self.assertNotIn("actions", result["output"]["form_proposal"])

        context = host()
        restrict(context, {"components": {"Input": {"create": {
            "properties": {"description": {"operations": []}}}}}})
        refusal = fragment("proposal.unsupported", summary="本轮未授权设置新增字段描述。",
                           code="UNSUPPORTED_CREATION_PROPERTY")
        run = self.runner(plan(item(properties=["description"])), [refusal], context=context)
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
        self.assertEqual(len(run.calls), 2)
        self.assertNotIn("actions", result["output"]["form_proposal"])

    async def test_profile_failure_is_not_rewritten_as_missing_input(self):
        context = host()
        context["capabilities"]["profileRef"] = "sha256:unknown"
        work = item("unsupported", requirements="平台没有提供姓名所需的Input组件。")
        run = self.runner(plan(work), [], context=context)
        result = await self.finish(run)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertEqual(proposal["diagnostics"][0]["code"], "CAPABILITY_PROFILE_MISMATCH")
        self.assertIn("能力版本", proposal["summary"])
        self.assertNotIn("没有提供", proposal["summary"])
        self.assertEqual(len(run.calls), 1)

    async def test_unsupported_create_component_does_not_block_independent_fields(self):
        run = self.runner(
            plan(item(label="姓名"), item(label="评分", component="Rating")),
            [creation("姓名"), {"plan_items": [
                {"capability": "proposal.unsupported", "slots": {
                    "summary": "评分配置未获授权。", "code": "UNSUPPORTED_PROPERTY"}},
                {"capability": "form.field.define", "slots": {
                    "label": "评分", "component_name": "Rating"}},
            ]}],
        )

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "姓名")
        self.assertIn("评分”未生成", proposal["summary"])
        self.assertIn("评分配置未获授权", proposal["summary"])
        self.assertTrue(any(entry["code"] == "UNSUPPORTED_PROPERTY"
                            for entry in proposal["diagnostics"]))
        self.assertTrue(run.delivered)

    async def test_required_all_components_still_blocks_partial_generation(self):
        run = self.runner(
            plan(item(label="姓名"), item(label="评分", component="Rating"),
                 intent="form_creation", require_all_components=True),
            [creation("姓名"), {"plan_items": [
                {"capability": "proposal.unsupported", "slots": {
                    "summary": "评分配置未获授权。", "code": "UNSUPPORTED_PROPERTY"}},
                {"capability": "form.field.define", "slots": {
                    "label": "评分", "component_name": "Rating"}},
            ]}],
        )

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertIn("评分配置未获授权", proposal["summary"])

    async def test_creation_fragment_restores_frozen_values_before_scope_check(self):
        for prop, value in (("label", "姓名"), ("required", False), ("placeholder", "请输入姓名"),
                            ("description", "学生姓名说明")):
            with self.subTest(prop=prop):
                run = self.runner(plan(item(properties=[prop], confirmed=[{"property": prop, "value": value}]),
                    intent="form_creation"), [fragment("form.field.define")])
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["actions"][0]["payload"]["props"][prop], value)
                self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "姓名")
                run.step.clarification.request.assert_not_awaited()
                self.assertEqual(len(run.delivered), 1)

    async def test_student_form_omitted_frozen_titles_produces_one_complete_draft(self):
        fields = [("姓名", "Input"), ("年龄", "NumberPicker"), ("性别", "Radio.Group"),
                  ("兴趣", "CheckboxGroup"), ("学科", "SelectSingle")]
        suggestions = {"性别": ["男", "女"], "兴趣": ["阅读", "运动"], "学科": ["语文", "数学", "英语"]}
        context = host()
        context["canvas"]["isBlank"] = True
        context["currentSchema"]["fields"] = []
        context["nodePolicies"] = {}
        planned = []
        for label, component in fields:
            confirmed = [{"property": "title", "value": label}]
            if label in suggestions:
                confirmed.append({"property": "options", "value": [
                    {"label": option, "value": str(index)} for index, option in enumerate(suggestions[label], 1)]})
            planned.append(item(label=label, component=component, properties=["title"], confirmed=confirmed))
        run = self.runner(plan(*planned, intent="form_creation", mode="replace_empty_form", title="学生信息表"),
            [fragment("form.field.define") for _ in fields], context=context)
        run.step.inputs = "生成一个简单的学生信息表字段有：姓名、年龄、性别、兴趣，学科"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["presentation"]["title"], "学生信息表")
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         [label for label, _ in fields])
        self.assertEqual([action["payload"]["componentName"] for action in proposal["actions"]],
                         [component for _, component in fields])
        for action in proposal["actions"]:
            props = action["payload"]["props"]
            if props["label"] in suggestions:
                self.assertEqual([option["label"] for option in props["options"]], suggestions[props["label"]])
        run.step.clarification.request.assert_not_awaited()
        self.assertEqual(len(run.calls), 6)
        self.assertEqual(len(run.delivered), 1)

    async def test_creation_restore_preserves_model_input_and_empty_frozen_values(self):
        run = self.runner(plan(item(properties=["placeholder"], confirmed=[
            {"property": "placeholder", "value": ""}]), intent="form_creation"), [])
        self.assertEqual((await self.run_step(run, workflow.WORK_PLAN_STEP))["status"], "completed")
        work = run.step.inputs["items"][0]
        context = workflow.normalize_host_context(run.step)
        menu, _ = workflow._menu(work, work["groups"][0], context, 0)
        ir = fragment("form.field.define")
        entries = workflow._validate_fragment(ir, work, work["groups"][0], context, 0, menu)
        self.assertEqual(ir, fragment("form.field.define"))
        self.assertEqual(entries[0]["slots"]["placeholder"], "")

    async def test_creation_fragment_restores_only_current_group_values(self):
        values = {"description": "学生姓名说明", "extraType": "text", "size": "small",
                  "labelPosition": "top", "textAlign": "left"}
        run = self.runner(plan(item(properties=list(values), confirmed=[
            {"property": prop, "value": value} for prop, value in values.items()]), intent="form_creation"),
            [fragment("form.field.define"), fragment("form.field.define")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        props = proposal["actions"][0]["payload"]["props"]
        rules = workflow.get_component_rules("Input")
        for prop, value in values.items():
            self.assertEqual(props[rules.canonical_property(prop)], value)
        self.assertEqual(len(run.calls), 3)
        run.step.clarification.request.assert_not_awaited()

    def test_input_creation_format_leaves_are_normalized_to_authorized_compound_property(self):
        work = item(component="Input", properties=["formatValidation"])
        slots = {"properties": {"format": "phone", "formatMessage": "请输入正确手机号"}}
        schema = {"properties": {
            "properties": {"properties": {"formatValidation": {}}},
            "props": {"properties": {}},
        }}

        workflow._normalize_creation_slots(slots, work, schema)

        self.assertEqual(slots, {"properties": {
            "formatValidation": {"format": "phone", "message": "请输入正确手机号"}}})

    def test_input_creation_format_normalization_rejects_conflicting_compound_values(self):
        work = item(component="Input", properties=["formatValidation"])
        slots = {"properties": {"format": "phone",
                                "formatValidation": {"format": "email"}}}
        schema = {"properties": {
            "properties": {"properties": {"formatValidation": {}}},
            "props": {"properties": {}},
        }}

        with self.assertRaisesRegex(ValueError, "冲突"):
            workflow._normalize_creation_slots(slots, work, schema)

    def test_input_creation_planning_keeps_format_and_message_in_compound_group(self):
        work = item(component="Input", properties=["format", "formatMessage"], confirmed=[
            {"property": "format", "value": "phone"},
            {"property": "formatMessage", "value": "请输入正确手机号"},
        ])

        workflow._group_item_properties(work)

        self.assertEqual(work["properties"], ["formatValidation"])
        self.assertEqual(work["groups"], [["formatValidation"]])
        self.assertEqual(work["confirmed"], [{"property": "formatValidation",
            "value": {"format": "phone", "message": "请输入正确手机号"}}])

    async def test_input_creation_emits_authorized_format_validation_compound(self):
        work = item(label="联系电话", component="Input", properties=["format", "formatMessage"],
                    confirmed=[{"property": "format", "value": "phone"},
                               {"property": "formatMessage", "value": "请输入正确手机号"}])
        run = self.runner(plan(work, intent="form_creation"), [
            fragment("form.field.define", properties={
                "format": "phone", "formatMessage": "请输入正确手机号"})])

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        props = proposal["actions"][0]["payload"]["props"]
        self.assertEqual(props["formatValidation"], {
            "format": "phone", "message": "请输入正确手机号"})

    async def test_incomplete_creation_fragment_reaches_native_gap_questions(self):
        for properties, confirmed, response, answers in (
            (["label", "required"], [{"property": "label", "value": "姓名"}], creation(), ["必填"]),
            (["label", "description"], [{"property": "label", "value": "姓名"}], creation(), ["用于登记学生姓名"]),
            (["label", "required", "placeholder"], [{"property": "label", "value": "姓名"}],
                creation(required=True), ["请输入姓名"]),
        ):
            with self.subTest(properties=properties):
                run = self.runner(plan(item(properties=properties, confirmed=confirmed), intent="form_creation"),
                    [response], answers=[{"kind": "text", "text": answer} for answer in answers])
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                props = proposal["actions"][0]["payload"]["props"]
                self.assertEqual(props["label"], "姓名")
                if "required" in properties:
                    self.assertTrue(props["required"])
                if "description" in properties:
                    self.assertEqual(props["description"], "用于登记学生姓名")
                if "placeholder" in properties:
                    self.assertEqual(props["placeholder"], "请输入姓名")
                self.assertEqual(len(run.calls), 2)
                self.assertEqual(run.step.clarification.request.await_count, len(answers))
                self.assertEqual(len(run.delivered), 1)

    async def test_incomplete_creation_fragment_cannot_publish_without_answers(self):
        run = self.runner(plan(item(properties=["label", "required"]), intent="form_creation"), [creation()],
            answers=[{"kind": "selected", "selected_option_id": "workflow:pause"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "needs_clarification", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(proposal["componentWork"]["items"][0]["completedGroups"], 0)

    async def test_later_creation_gap_keeps_prior_groups_and_only_asks_current_property(self):
        values = {"description": "已确认说明", "descriptionDisplay": "text", "size": "small", "titlePosition": "top"}
        run = self.runner(plan(item(properties=[*values, "titleAlign"], confirmed=[
            {"property": prop, "value": value} for prop, value in values.items()]), intent="form_creation"),
            [creation(), fragment("form.field.define")], answers=[{"kind": "text", "text": "右对齐"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        props = proposal["actions"][0]["payload"]["props"]
        self.assertEqual({prop: props[prop] for prop in values}, values)
        self.assertEqual(props["titleAlign"], "right")
        self.assertEqual(run.step.clarification.request.await_count, 1)
        self.assertEqual(len(run.calls), 3)

    async def test_student_form_unresolved_first_group_reaches_one_complete_final_draft(self):
        fields = [("姓名", "Input"), ("年龄", "NumberPicker"), ("性别", "Radio.Group"),
                  ("兴趣", "CheckboxGroup"), ("学科", "SelectSingle")]
        run = self.runner(plan(*(item(label=label, component=component,
            properties=["label", "required"] + (["options"] if index >= 2 else []),
            confirmed=[{"property": "label", "value": label}])
            for index, (label, component) in enumerate(fields)), intent="form_creation",
            mode="replace_empty_form", title="学生信息表"),
            [creation(label, component, **({} if index == 0 else {"required": False}))
             for index, (label, component) in enumerate(fields)],
            answers=[{"kind": "text", "text": answer} for answer in ("必填", "男、女", "阅读、运动", "语文、数学、英语")])
        run.step.context["canvas"]["isBlank"] = True
        run.step.context["currentSchema"]["fields"] = []
        run.step.context["nodePolicies"] = {}
        run.step.inputs = "生成一个简单的学生信息表字段有：姓名、年龄、性别、兴趣，学科"
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         [label for label, _ in fields])
        self.assertTrue(proposal["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(run.step.clarification.request.await_count, 4)
        self.assertEqual(len(run.calls), 6)
        self.assertEqual(len(run.delivered), 1)

    async def test_automatic_name_is_not_a_model_or_business_answer_gap(self):
        for properties, answers in ((["label", "name"], []), (["label", "name", "required"], ["必填"])):
            with self.subTest(properties=properties):
                run = self.runner(plan(item(properties=properties,
                    confirmed=[{"property": "label", "value": "姓名"}]), intent="form_creation"), [creation()],
                    answers=[{"kind": "text", "text": answer} for answer in answers])
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                props = proposal["actions"][0]["payload"]["props"]
                self.assertRegex(props["name"], r"^xm_[a-z0-9]{4}$")
                self.assertEqual(run.step.clarification.request.await_count, len(answers))
                if answers:
                    self.assertTrue(props["required"])
                for call in run.step.clarification.request.await_args_list:
                    self.assertNotIn("数据库", call.kwargs["question"])
                    self.assertNotIn("占位提示", call.kwargs["question"])

    async def test_creation_component_type_is_identity_not_a_property_group(self):
        definitions = [("姓名", "Input"), ("年龄", "NumberPicker"), ("性别", "Radio.Group"),
                       ("兴趣", "CheckboxGroup"), ("学科", "SelectSingle")]
        options = [{"label": "选项一", "value": "1"}, {"label": "选项二", "value": "2"}]
        works, responses = [], []
        for index, (label, component) in enumerate(definitions):
            properties = ["component_name", "label", "required"]
            values = {"required": index != 1}
            if index >= 2:
                properties.append("options")
                values["options"] = options
            works.append(item(label=label, component=component, properties=properties,
                confirmed=[{"property": "component_name", "value": component},
                           *[{"property": key, "value": value} for key, value in values.items()]]))
            responses.append(creation(label, component, **values))
        run = self.runner(plan(*works, intent="form_creation"), responses)
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "completed", result)
        for work, (_, component) in zip(run.step.inputs["items"], definitions):
            self.assertEqual(work["component_name"], component)
            self.assertNotIn("component_name", work["properties"])
            self.assertNotIn("component_name", [entry["property"] for entry in work["confirmed"]])
            self.assertNotIn("component_name", [prop for group in work["groups"] for prop in group])
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["componentName"] for action in proposal["actions"]],
                         [component for _, component in definitions])
        self.assertFalse(proposal["actions"][1]["payload"]["props"]["required"])
        self.assertTrue(all("component_name" not in action["payload"]["props"] for action in proposal["actions"]))
        self.assertEqual(len(run.calls), 6)
        self.assertEqual(len(run.delivered), 1)
        run.step.clarification.request.assert_not_awaited()

    async def test_creation_component_type_only_in_properties_uses_identity_clarification(self):
        run = self.runner(plan(item(component=None, properties=["label", "component_name"]),
            intent="form_creation"), [creation()], answers=[{"kind": "group", "answers": {
                "component_01:identity:control": {"kind": "selected", "selected_option_id": "component:Input"}}}])
        run.step.clarification.request_group = run.step.clarification.request
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        self.assertEqual(run.step.clarification.request_group.await_count, 1)
        self.assertEqual(len(run.calls), 2)

    async def test_creation_confirmed_component_type_fills_missing_identity(self):
        run = self.runner(plan(item(component=None, properties=["label"],
            confirmed=[{"property": "component_name", "value": "Input"}]), intent="form_creation"), [creation()])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        run.step.clarification.request.assert_not_awaited()

    async def test_creation_identity_classification_preserves_type_conflict_rejection(self):
        for component, confirmed in (
            ("Input", [{"property": "component_name", "value": "NumberPicker"}]),
            (None, [{"property": "component_name", "value": "Input"},
                    {"property": "component_name", "value": "NumberPicker"}]),
            (None, [{"property": "component_name", "value": None}]),
            (None, [{"property": "component_name", "value": ""}]),
            (None, [{"property": "component_name", "value": {"type": "Input"}}]),
        ):
            with self.subTest(component=component, confirmed=confirmed):
                run = self.runner(plan(item(component=component, properties=["component_name"],
                    confirmed=confirmed)), [])
                result = await self.run_step(run, workflow.WORK_PLAN_STEP)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "component_work_plan_invalid")
                self.assertEqual(len(run.calls), 1)
                self.assertFalse(run.delivered)
                run.step.clarification.request.assert_not_awaited()

    async def test_fragment_missing_diagnostics_do_not_include_business_values(self):
        work = item("property_changes", "私密姓名", "Input", "existing", ["label", "required"])
        run = self.runner(plan(work), [fragment("form.property.change", node_id="existing", property="label",
            operation="set", value="私密新值")] * 2)
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        diagnostic = next(entry for entry in result["diagnostics"] if entry["code"] == "FORM_COMPONENT_FRAGMENT_MISSING")
        self.assertEqual(diagnostic["missingProperties"], ["required"])
        self.assertEqual(diagnostic["providedProperties"], ["label"])
        self.assertEqual(diagnostic["validationRevision"], "creation-gaps.v2")
        self.assertNotIn("私密", json.dumps(diagnostic, ensure_ascii=False))

    async def test_unknown_creation_properties_still_reject_after_targeted_alignment(self):
        unknown = "private-business-key"
        for properties, confirmed in (([unknown], []), ([], [{"property": unknown, "value": "私密内容"}])):
            with self.subTest(properties=properties, confirmed=confirmed):
                run = self.runner(plan(item(properties=properties, confirmed=confirmed)), [
                    {"capability": "form.work.resolve_properties", "slots": {
                        "mappings": [{"source": unknown, "property": None}]}}])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "component_creation_property_alignment_invalid")
                diagnostic = next(entry for entry in result["diagnostics"]
                    if entry["code"] == "FORM_COMPONENT_PLAN_PROPERTIES_INVALID")
                self.assertEqual(diagnostic["unknownPropertyCount"], 1)
                self.assertEqual(diagnostic["validationRevision"], "plan-properties.v3")
                self.assertEqual(diagnostic["reason"], "unmapped")
                self.assertEqual(diagnostic["source"], "component_creation_property_alignment_invalid")
                self.assertNotIn(unknown, json.dumps(diagnostic))
                self.assertNotIn(unknown, result["summary"])
                self.assertNotIn("私密", json.dumps(diagnostic, ensure_ascii=False))
                self.assertEqual(len(run.calls), 2)
                self.assertFalse(run.delivered)
                run.step.clarification.request.assert_not_awaited()

    async def test_creation_property_alignment_cannot_drop_or_rewrite_conflicting_values(self):
        work = item(component="Rating", properties=["starLimit", "halfStars"],
            confirmed=[{"property": "starLimit", "value": 5}, {"property": "halfStars", "value": True}])
        for mappings in (
            [{"source": "starLimit", "property": "count"}],
            [{"source": "starLimit", "property": "count"}, {"source": "starLimit", "property": "allowHalf"}],
            [{"source": "starLimit", "property": "count"}, {"source": "halfStars", "property": "count"}],
            [{"source": "starLimit", "property": "missing"}, {"source": "halfStars", "property": "allowHalf"}],
            [{"source": "starLimit", "property": "count", "value": 10},
             {"source": "halfStars", "property": "allowHalf"}],
        ):
            with self.subTest(mappings=mappings):
                original = deepcopy(work)
                run = self.runner(plan(work, intent="form_creation"), [
                    {"capability": "form.work.resolve_properties", "slots": {"mappings": mappings}}])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(work, original)
                self.assertEqual(len(run.calls), 2)
                self.assertFalse(run.delivered)

    async def test_creation_property_alignment_preserves_host_and_value_rejections(self):
        for blocked in ("grant", "value", "conflict"):
            with self.subTest(blocked=blocked):
                context = host()
                if blocked == "grant":
                    create = workflow.normalize_host_context(context)["capabilities"]["components"]["Rating"]["create"]
                    restrict(context, {"components": {"Rating": {"create": {
                        "properties": {"count": {"operations": []}},
                        "writableProps": [prop for prop in create["writableProps"] if prop != "count"],
                    }}}})
                value = 11 if blocked == "value" else 5
                work = item(component="Rating", properties=["starLimit"],
                    confirmed=[{"property": "starLimit", "value": value}])
                if blocked == "conflict":
                    work["properties"].append("count")
                    work["confirmed"].append({"property": "count", "value": 6})
                run = self.runner(plan(work, intent="form_creation"), [
                    {"capability": "form.work.resolve_properties", "slots": {
                        "mappings": [{"source": "starLimit", "property": "count"}]}},
                    creation(component="Rating", properties={"count": value})], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)
                self.assertLessEqual(len(run.calls), 3)

    async def test_property_alignment_checkpoint_is_not_repeated_after_native_wait(self):
        class Waiting(Exception):
            pass
        run = self.runner(plan(item(component="Rating", properties=["starLimit"],
            confirmed=[{"property": "starLimit", "value": 5}]), item(label="性别", component="Radio.Group"),
            intent="form_creation"), [
                {"capability": "form.work.resolve_properties", "slots": {
                    "mappings": [{"source": "starLimit", "property": "count"}]}},
                creation(component="Rating", required=False), creation("性别", "Radio.Group")])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        original = deepcopy(run.step.inputs)
        questions = []
        async def wait(**kwargs):
            questions.append(deepcopy(kwargs))
            raise Waiting()
        run.step.clarification.request.side_effect = wait
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(len(run.calls), 4)
        run.step.inputs = original
        run.step.resume_metadata = {"clarification_key": questions[0]["key"],
                                   "clarification_answer": {"kind": "text", "text": "男、女"}}
        async def answer(**kwargs):
            self.assertEqual(kwargs, questions[0])
            return run.step.resume_metadata["clarification_answer"]
        run.step.clarification.request.side_effect = answer
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(run.calls), 4)
        self.assertEqual(run.step.inputs["items"][0]["planPropertyAlignment"],
                         [{"source": "starLimit", "property": "count"}])
        for key in run.keys[2:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["count"], 5)
        self.assertEqual(len(run.delivered), 1)

    async def test_survey_planning_normalizes_rating_alias_before_generating_all_ten_questions(self):
        context = host()
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        original = deepcopy(context)
        options = [{"label": "满意", "value": "1"}, {"label": "一般", "value": "2"}]
        definitions = [
            ("总体满意度", "Rating"), ("产品质量", "Rating"), ("服务态度", "Rating"),
            ("响应速度", "Rating"), ("购买渠道", "Radio.Group"), ("再次购买", "Radio.Group"),
            ("推荐意愿", "Radio.Group"), ("满意方面", "CheckboxGroup"),
            ("改进方面", "CheckboxGroup"), ("开放建议", "Input.TextArea"),
        ]
        works, responses = [], []
        for index, (label, component) in enumerate(definitions):
            values = {"count": 5} if component == "Rating" else (
                {"options": options} if component in {"Radio.Group", "CheckboxGroup"} else {})
            planned = {"maxStars": 5, "count": 5} if index == 3 else values
            works.append(item(label=label, component=component, properties=list(planned),
                requirements=f"{label}；评分用1–5星。" if component == "Rating" else label,
                confirmed=[{"property": key, "value": value} for key, value in planned.items()]))
            responses.append(creation(label, component, required=False,
                **({"properties": values} if component == "Rating" else values)))

        run = self.runner(plan(*works, intent="form_creation", mode="replace_empty_form"),
            responses, context=context)
        run.step.inputs = "做一个客户满意度调查问卷，10道题，包含单选、多选、评分和开放式建议，评分用1–5星。"

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         [label for label, _ in definitions])
        self.assertEqual([action["payload"]["componentName"] for action in proposal["actions"]],
                         [component for _, component in definitions])
        self.assertTrue(all(action["payload"]["props"]["count"] == 5 for action in proposal["actions"][:4]))
        self.assertNotIn("maxStars", json.dumps(proposal))
        self.assertEqual(len(run.calls), 11)
        self.assertEqual(len(run.delivered), 1)
        self.assertEqual(run.step.context, original)
        run.step.clarification.request.assert_not_awaited()

    async def test_rating_scale_alias_is_normalized_before_property_alignment(self):
        work = item(label="客户评分", component="Rating", properties=["评分量表"],
                    requirements="客户满意度按1–5星评分。",
                    confirmed=[{"property": "评分量表", "value": 5}])
        run = self.runner(plan(work, intent="form_creation"), [
            creation(label="客户评分", component="Rating", properties={"count": 5}, required=False)])

        result = await self.finish(run)

        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["count"], 5)
        self.assertEqual(len(run.calls), 2)
        self.assertFalse(any(call["allowed_capabilities"][0]["capability"] ==
                             "form.work.resolve_properties" for call in run.calls))
        run.step.clarification.request.assert_not_awaited()

    async def test_unknown_creation_property_rechecked_when_identity_is_resolved(self):
        run = self.runner(plan(item(component=None, properties=["private-business-key"]),
            intent="form_creation"), [{"capability": "form.work.resolve_properties", "slots": {
                "mappings": [{"source": "private-business-key", "property": None}]}}],
            answers=[{"kind": "group", "answers": {
                "component_01:identity:control": {"kind": "selected", "selected_option_id": "component:Input"}}}])
        run.step.clarification.request_group = run.step.clarification.request
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertTrue(any(entry["code"] == "FORM_COMPONENT_PLAN_PROPERTIES_INVALID"
                            for entry in result["diagnostics"]))
        self.assertEqual(len(run.calls), 2)
        self.assertFalse(run.delivered)

    async def test_student_creation_rehomes_only_menu_declared_field_slots(self):
        options = [{"label": "选项一", "value": "1"}, {"label": "选项二", "value": "2"}]
        definitions = [("姓名", "Input"), ("年龄", "NumberPicker"), ("性别", "Radio.Group"),
                       ("兴趣", "CheckboxGroup"), ("班级", "SelectSingle")]
        works, responses = [], []
        for label, component in definitions:
            values = {"label": label, "required": False}
            if component in {"Radio.Group", "CheckboxGroup", "SelectSingle"}:
                values["options"] = options
            works.append(item(label=label, component=component, properties=list(values)))
            responses.append(fragment("form.field.define", component_name=component, properties=values))
        original = deepcopy(responses)
        run = self.runner(plan(*works, intent="form_creation"), responses)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         [label for label, _ in definitions])
        self.assertEqual(responses, original)
        self.assertEqual(len(run.calls), 6)
        self.assertEqual(len(run.delivered), 1)
        run.step.clarification.request.assert_not_awaited()

    async def test_misplaced_semantic_slot_keeps_value_and_does_not_expand_current_group(self):
        run = self.runner(plan(item(component="Rating", properties=["count"],
            confirmed=[{"property": "count", "value": 5}]), intent="form_creation"),
            [fragment("form.field.define", component_name="Rating", label="姓名", count=5, required=False)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["count"], 5)
        for extra in ({"count": 11}, {"size": "large"}, {"private-slot": "PRIVATE_VALUE"},
                      {"client_ref": "invented"}, {"name": "invented"}):
            with self.subTest(extra=extra):
                run = self.runner(plan(item(component="Rating", properties=["count"]), intent="form_creation"),
                    [creation(component="Rating", **extra)])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)

    async def test_identical_creation_slots_are_merged_without_changing_values(self):
        for response in (
            creation(required=True, properties={"required": True}),
            creation(required=False, props={"label": "姓名"}),
            creation(required=False, properties={"title": "姓名"}),
        ):
            with self.subTest(response=response):
                run = self.runner(plan(item(properties=["label", "required"]), intent="form_creation"), [response])
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                action, = proposal["actions"]
                self.assertEqual(action["payload"]["props"]["label"], "姓名")
                self.assertEqual(len(run.delivered), 1)

    async def test_conflicting_creation_slots_and_option_arrays_are_not_merged(self):
        for response in (
            creation(required=True, properties={"required": False}),
            creation(required=True, properties={"required": 1}),
            creation(props={"label": "其他姓名"}),
            creation(properties={"title": "其他姓名"}),
            creation(component="Radio.Group", options=[{"label": "甲"}],
                     properties={"options": [{"value": "1"}]}),
        ):
            with self.subTest(response=response):
                component = response["plan_items"][0]["slots"]["component_name"]
                run = self.runner(plan(item(component=component, properties=["label", "required", "options"]),
                    intent="form_creation"), [response])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)

    async def test_creation_alignment_can_merge_identical_sources_and_reuse_frozen_names(self):
        run = self.runner(plan(item(component="Rating", properties=["starLimit", "starsTotal"],
            confirmed=[{"property": "starLimit", "value": 5}, {"property": "starsTotal", "value": 5}]),
            intent="form_creation"), [
                {"capability": "form.work.resolve_properties", "slots": {"mappings": [
                    {"source": "starLimit", "property": "count"}, {"source": "starsTotal", "property": "count"}]}},
                creation(component="Rating", required=False, starLimit=5, props={"starsTotal": 5})])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["count"], 5)
        self.assertNotIn("starsTotal", json.dumps(proposal))
        self.assertNotIn("starLimit", json.dumps(proposal))
        self.assertEqual(len(run.calls), 3)
        run.step.clarification.request.assert_not_awaited()

    async def test_creation_alignment_reassembles_only_real_compound_members_without_new_values(self):
        expected = {"min": {"value": 0, "message": "不能小于0"}, "max": {"value": 100, "message": "不能大于100"}}
        work = item(label="预算", component="NumberPicker", properties=["numericRange", "upper", "upperHint"],
            confirmed=[{"property": "numericRange", "value": {"min": expected["min"]}},
                       {"property": "upper", "value": 100}, {"property": "upperHint", "value": "不能大于100"}])
        original = deepcopy(work)
        def align(request):
            rules = request["input_data"]["property_index"]["properties"]["numericRange"]
            self.assertIn(["max", "value"], rules["memberPaths"])
            self.assertIn(["max", "message"], rules["memberPaths"])
            self.assertEqual(rules["valueSchema"]["additionalProperties"], False)
            return {"capability": "form.work.resolve_properties", "slots": {"mappings": [
                {"source": "upper", "property": "numericRange", "path": ["max", "value"]},
                {"source": "upperHint", "property": "numericRange", "path": ["max", "message"]}]}}
        run = self.runner(plan(work, intent="form_creation"), [align,
            creation("预算", "NumberPicker", required=False, properties={"numericRange": {"min": expected["min"]}},
                     upper=100, upperHint="不能大于100")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["numericRange"], expected)
        self.assertEqual(work, original)
        self.assertEqual(len(run.delivered), 1)

    async def test_creation_alignment_rejects_unregistered_paths_and_conflicting_compound_values(self):
        for case in ("unknown", "prototype", "conflict", "unauthorized", "new_value"):
            with self.subTest(case=case):
                context = host()
                if case == "unauthorized":
                    restrict(context, {"components": {"NumberPicker": {"create": {
                        "properties": {"numericRange": {"operations": []}}}}}})
                work = item(component="NumberPicker", properties=["numericRange", "upper"],
                    confirmed=[{"property": "numericRange", "value": {"max": {"value": 50}}},
                               {"property": "upper", "value": 100}])
                path = ["__proto__"] if case == "prototype" else ["max", "missing"] if case == "unknown" else ["max", "value"]
                mapping = {"source": "upper", "property": "numericRange", "path": path}
                if case == "new_value":
                    mapping["value"] = 50
                run = self.runner(plan(work, intent="form_creation"),
                    [{"capability": "form.work.resolve_properties", "slots": {"mappings": [mapping]}}], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(result["error_code"], "component_creation_property_alignment_invalid")
                diagnostic = next(entry for entry in result["diagnostics"]
                                  if entry["code"] == "FORM_COMPONENT_PLAN_PROPERTIES_INVALID")
                self.assertEqual(diagnostic["reason"], "conflicting_values" if case == "conflict" else "invalid_mapping")
                self.assertNotIn("upper", json.dumps(diagnostic))
                self.assertFalse(run.delivered)
                self.assertEqual(len(run.calls), 2)

    async def test_undeclared_slot_diagnostics_distinguish_plan_from_fragment_without_values(self):
        unknown = "private-slot"
        invalid_plan = plan(item(), intent="form_creation")
        invalid_plan["slots"]["items"][0][unknown] = "PRIVATE_VALUE"
        run = self.runner(invalid_plan, [])
        planned = await self.finish(run)
        self.assertEqual(planned["status"], "failed", planned)
        diagnostic = next(entry for entry in planned["diagnostics"]
                          if entry["code"] == "FORM_COMPONENT_IR_SLOTS_INVALID")
        self.assertEqual(diagnostic["source"], "component_work_plan_invalid")
        self.assertEqual(diagnostic["path"], "$.items[0]")
        run = self.runner(plan(item(), intent="form_creation"), [creation(**{unknown: "PRIVATE_VALUE"})])
        generated = await self.finish(run)
        self.assertEqual(generated["status"], "failed", generated)
        diagnostic = next(entry for entry in generated["diagnostics"]
                          if entry["code"] == "FORM_COMPONENT_IR_SLOTS_INVALID")
        self.assertEqual(diagnostic["source"], "component_fragment_scope_mismatch")
        self.assertEqual(diagnostic["itemId"], "component_01")
        self.assertEqual(diagnostic["componentName"], "Input")
        self.assertEqual(diagnostic["groupIndex"], 0)
        self.assertEqual(diagnostic["path"], "$")
        self.assertEqual(diagnostic["unknownSlotCount"], 1)
        for result in (planned, generated):
            self.assertNotIn(unknown, json.dumps(result))
            self.assertNotIn("PRIVATE_VALUE", json.dumps(result))

    async def test_undeclared_plan_slots_keep_safe_summary_and_payload_relative_diagnostic_paths(self):
        for path, key, expected in (
            ((), "result_kind", "$.result_kind"),
            (("items", 0), "target", "$.items[0].target"),
            (("items", 0, "confirmed", 0), "operation", "$.items[0].confirmed[0].operation"),
            (("items", 0, "confirmed", 0), "PRIVATE_KEY", "$.items[0].confirmed[0]"),
        ):
            with self.subTest(path=path, key=key):
                ir = plan(item(properties=["label"], confirmed=[{"property": "label", "value": "学生姓名"}]))
                parent = ir["slots"]
                for segment in path:
                    parent = parent[segment]
                parent[key] = "PRIVATE_VALUE"
                run = self.runner(ir, [])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                diagnostic = next(entry for entry in result["diagnostics"]
                                  if entry["code"] == "FORM_COMPONENT_IR_SLOTS_INVALID")
                self.assertEqual(diagnostic["source"], "component_work_plan_invalid")
                self.assertEqual(diagnostic["path"], expected)
                self.assertIn("form.work.plan.slots", result["summary"])
                self.assertNotIn("PRIVATE_KEY", json.dumps(result))
                self.assertNotIn("PRIVATE_VALUE", json.dumps(result))
                self.assertFalse(run.delivered)

    async def test_component_type_not_promoted_for_existing_property_writes(self):
        work = item("property_changes", "姓名", "Input", "existing", ["component_name"])
        run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
            property="component_name", operation="set", value="NumberPicker")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)

    async def test_creation_gap_does_not_expand_missing_host_authorization(self):
        context = host()
        restrict(context, {"components": {"Input": {"create": {"writableProps": ["label", "name"]}}}})
        run = self.runner(plan(item(properties=["label", "required"]), intent="form_creation"), [creation()], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)
        run.step.clarification.request.assert_not_awaited()

    async def test_creation_confirmed_values_can_change_but_invalid_values_remain_rejected(self):
        work = item(properties=["required"], confirmed=[{"property": "required", "value": True}])
        run = self.runner(plan(work, intent="form_creation"), [creation(required=False)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertFalse(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])

        for work, response in (
            (item(properties=["required"], confirmed=[{"property": "required", "value": True}]),
                creation(required=1)),
            (item(properties=["size"], confirmed=[{"property": "size", "value": "invalid"}]),
                fragment("form.field.define")),
            (item(properties=["unregisteredSetting"], confirmed=[{"property": "unregisteredSetting", "value": True}]),
                fragment("form.field.define")),
        ):
            with self.subTest(work=work, response=response):
                run = self.runner(plan(work, intent="form_creation"), [response])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)

    async def test_base_creation_slots_count_toward_requested_semantic_keys(self):
        run = self.runner(plan(item(properties=["label", "required", "placeholder"])),
            [creation(required=True, placeholder="请输入姓名")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertTrue(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])

    async def test_read_only_description_and_query_preserve_their_own_paths(self):
        for work, response, kind in (
            (item("component_description", "单行文本", "Input"), fragment("form.component.describe", component_name="Input"), "component_description"),
            (item("property_query", "原姓名", "Input", "existing", ["placeholder"]), fragment("form.property.query", node_id="existing", property="placeholder"), "component_property_query"),
        ):
            with self.subTest(kind=kind):
                run = self.runner(plan(work, intent="other"), [response])
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                if kind == "component_description":
                    self.assertEqual(proposal["status"], "no_change", proposal)
                    self.assertIn("单行文本", proposal["summary"])
                    self.assertGreater(len(proposal["summary"]), 4000)
                else:
                    self.assertEqual(proposal["status"], "unsupported", proposal)
                    self.assertEqual(proposal["diagnostics"][0]["code"], "QUERY_UNSUPPORTED")
                self.assertNotIn("actions", proposal)
                self.assertEqual(len(run.calls), 1)

    async def test_container_config_stays_one_action_and_does_not_write_fields(self):
        run = self.runner(plan(item("form_config", "表单", None, properties=["backgroundColor"]), intent="other"),
            [fragment("form.update_form_config", payload={"changes": {"backgroundColor": "#eef6ff"}})])
        original = deepcopy(run.step.context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["action"], "form.update_form_config")
        self.assertEqual(proposal["actionVersion"], "form_change_actions.v3")
        self.assertEqual(run.step.context, original)

    async def test_form_config_clarification_answer_returns_a_scoped_config_action(self):
        run = self.runner(
            plan(item("form_config", "表单", None, properties=["backgroundColor"]), intent="other"),
            [fragment("proposal.needs_clarification", summary="需要确认表单背景",
                      question="希望设置什么背景颜色？", clarification_kind="other"),
             fragment("form.update_form_config", payload={"changes": {"backgroundColor": "#eef6ff"}})],
            answers=[{"kind": "text", "text": "设置为浅蓝色"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["action"], "form.update_form_config")
        self.assertEqual(proposal["actions"][0]["payload"]["changes"], {"backgroundColor": "#eef6ff"})
        self.assertEqual(run.step.clarification.request.await_count, 1)
        answer_call = run.calls[-1]
        self.assertIn("plan_items", " ".join(answer_call["prompt_rules"]))
        self.assertIn("表单容器全局配置", " ".join(answer_call["prompt_rules"]))
        self.assertEqual(answer_call["input_data"]["clarification_answer"]["text"], "设置为浅蓝色")

    async def test_form_config_generation_schema_limits_changes_to_authorized_values(self):
        run = self.runner(
            plan(item("form_config", "表单", None, properties=["backgroundColor"]), intent="other"),
            [fragment("form.update_form_config", payload={"changes": {"backgroundColor": "#ff0000"}})])
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        result = await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(result["status"], "completed", result)
        action = next(entry for entry in run.calls[-1]["allowed_capabilities"]
                      if entry["capability"] == "form.update_form_config")
        changes = action["slots_schema"]["properties"]["payload"]["properties"]["changes"]
        self.assertEqual(set(changes["properties"]), {"backgroundColor"})
        self.assertEqual(set(changes["properties"]["backgroundColor"]), {"description"})
        self.assertTrue(changes["additionalProperties"] is False)
        self.assertEqual((changes["minProperties"], changes["maxProperties"]), (1, 1))

    async def test_unclear_background_color_asks_for_supported_value_and_uses_answer(self):
        run = self.runner(
            plan(item("form_config", "表单", None, properties=["backgroundColor"],
                      confirmed=[{"property": "backgroundColor", "value": "红色"}]), intent="other"),
            [fragment("form.update_form_config", payload={"changes": {"backgroundColor": "红色"}})],
            answers=[{"kind": "text", "text": "#FF0000"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["changes"], {"backgroundColor": "#FF0000"})
        self.assertEqual(run.step.clarification.request.await_count, 1)
        question = run.step.clarification.request.await_args.kwargs["question"]
        self.assertIn("#FF0000", question)

    async def test_invalid_border_candidate_uses_native_clarification_and_preserves_other_settings(self):
        context = host()
        context["currentSchema"]["props"] = {"styles": {
            "borderWidth": 1, "borderStyle": "solid", "borderColor": "#111111", "borderRadius": 4}}
        run = self.runner(
            plan(item("form_config", "表单", None, properties=["border"],
                      requirements="只把全局边框颜色改为#002fa7，其他设置保持当前。"), intent="other"),
            [fragment("form.update_form_config", payload={"changes": {"border": {"color": "#002fa7"}}}),
             fragment("form.update_form_config", payload={"changes": {"border": {
                 "width": 1, "style": "solid", "color": "#002fa7", "radius": 4}}})],
            context=context,
            answers=[{"kind": "selected", "selected_option_id": "choice-1"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["payload"]["changes"], {"border": {
            "width": 1, "style": "solid", "color": "#002fa7", "radius": 4}})
        self.assertEqual(run.step.clarification.request.await_count, 1)
        question = run.step.clarification.request.await_args.kwargs["question"]
        self.assertIn("#002fa7", question)
        self.assertIn("沿用当前值", question)
        answer_call = run.calls[2]
        self.assertIn("form_config_issue", answer_call["input_data"])

    async def test_invalid_border_reinterpretation_reasks_instead_of_aborting(self):
        context = host()
        context["currentSchema"]["props"] = {"styles": {
            "borderWidth": 1, "borderStyle": "solid", "borderColor": "#111111", "borderRadius": 4}}
        run = self.runner(
            plan(item("form_config", "表单", None, properties=["border"],
                      requirements="只把全局边框颜色改为#002fa7，其他设置保持当前。"), intent="other"),
            [fragment("form.update_form_config", payload={"changes": {"border": {"color": "#002fa7"}}}),
             fragment("form.update_form_config", payload={"changes": {"border": {"color": "#002fa7"}}}),
             fragment("form.update_form_config", payload={"changes": {"border": {
                 "width": 1, "style": "solid", "color": "#002fa7", "radius": 4}}})],
            context=context,
            answers=[{"kind": "selected", "selected_option_id": "choice-1"},
                     {"kind": "text", "text": "线宽1px、实线、颜色#002fa7、圆角4px"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        self.assertEqual(run.step.clarification.request.await_count, 2)

    async def test_form_config_rejects_non_object_changes_without_type_error(self):
        run = self.runner(
            plan(item("form_config", "表单", None, properties=["backgroundColor"]), intent="other"),
            [fragment("form.update_form_config",
                      payload={"changes": [{"backgroundColor": "#ff0000"}]})])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertNotIn("unhashable type", result["summary"])

    async def test_form_config_uses_frozen_value_instead_of_failing_on_model_mismatch(self):
        run = self.runner(
            plan(item("form_config", "表单", None, properties=["backgroundColor"],
                      confirmed=[{"property": "backgroundColor", "value": "#FF0000"}]), intent="other"),
            [fragment("form.update_form_config", payload={"changes": {"backgroundColor": "#f00"}})])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["changes"], {"backgroundColor": "#FF0000"})

    def person_description_run(self, planned="平铺", generated="text", *, component="PersonSelect", saved=True):
        context = host()
        context["currentSchema"]["fields"][0].update(
            componentName=component, saved=saved,
            props={"label": "人员选择", "name": "person", "extraType": "icon"})
        if saved:
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-person"
        context["nodePolicies"]["existing"] = {**policy(component), "saved": saved}
        work = item("property_changes", "人员选择", component, "existing", ["descriptionDisplay"],
                    confirmed=[{"property": "descriptionDisplay", "value": planned}])
        run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
            property="descriptionDisplay", operation="set", value=generated)], context=context)
        run.step.inputs = "描述显示方式改为平铺"
        return run

    async def test_saved_person_description_display_accepts_confirmed_panel_label(self):
        for component in ("PersonSelect", "DepartmentSelect", "CorrespondenceUnit", "Input"):
            for planned, generated, expected in (("平铺", "text", "text"), ("text", "平铺", "text"),
                                                  ("平铺", "平铺", "text"), ("问号", "icon", "icon")):
                with self.subTest(component=component, planned=planned, generated=generated):
                    run = self.person_description_run(planned, generated, component=component)
                    stored = "text" if expected == "icon" else "icon"
                    run.step.context["currentSchema"]["fields"][0]["props"]["extraType"] = stored
                    run.step.context["currentSchema"]["props"] = {"extraType": "icon"}
                    before = deepcopy(run.step.context)
                    result = await self.finish(run)
                    self.assertEqual(result["status"], "completed", result)
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "ready", proposal)
                    self.assertEqual(len(proposal["actions"]), 1)
                    action = proposal["actions"][0]
                    self.assertEqual(action["payload"], {
                        "nodeId": "existing", "componentName": component, "property": "descriptionDisplay",
                        "operation": "set", "value": expected})
                    self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": stored})
                    self.assertEqual(run.calls[-1]["input_data"]["component_work"]["confirmed"],
                                     [{"property": "descriptionDisplay", "value": expected}])
                    self.assertEqual(run.step.context, before)
                    run.step.clarification.request.assert_not_awaited()

    async def test_description_display_normalization_preserves_guards(self):
        for case in ("wrong_option", "unknown_label", "locked", "unauthorized", "invalid", "wrong_type", "frozen_reset", "reset"):
            with self.subTest(case=case):
                run = self.person_description_run("icon" if case == "unknown_label" else "平铺",
                    "icon" if case == "wrong_option" else "悬浮" if case == "unknown_label" else "text")
                if case == "locked":
                    run.step.context["nodePolicies"]["existing"]["lockedProperties"] = ["descriptionDisplay"]
                elif case == "unauthorized":
                    run.step.context["nodePolicies"]["existing"]["allowedProperties"].remove("descriptionDisplay")
                elif case == "frozen_reset":
                    work = item("property_changes", "人员选择", "PersonSelect", "existing", ["descriptionDisplay"],
                        confirmed=[{"property": "descriptionDisplay", "value": "平铺"}])
                    run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
                        property="descriptionDisplay", operation="reset")], context=run.step.context)
                elif case in {"invalid", "wrong_type", "reset"}:
                    invalid = fragment("form.property.change", node_id="existing", property="descriptionDisplay",
                        operation="reset") if case == "reset" else fragment("form.property.change", node_id="existing",
                        property="descriptionDisplay", operation="set", value=True if case == "wrong_type" else "invalid")
                    run = self.runner(plan(item("property_changes", "人员选择", "PersonSelect", "existing",
                        ["descriptionDisplay"])), [invalid], context=run.step.context)
                result = await self.finish(run)
                if case in {"locked", "unauthorized", "invalid", "wrong_type"}:
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "unsupported", result)
                    self.assertNotIn("actions", proposal)
                elif case == "reset":
                    self.assertEqual(result["output"]["form_proposal"]["status"], "no_change", result)
                else:
                    self.assertEqual(result["status"], "failed", result)
                    self.assertIn("冻结", result["summary"])
                    self.assertFalse(run.delivered)

    def test_description_display_label_normalization_covers_pending_fragment(self):
        run = self.person_description_run()
        work = item("property_changes", "人员选择", "PersonSelect", "existing",
            ["descriptionDisplay"], confirmed=[{"property": "descriptionDisplay", "value": "平铺"}])
        host_context = workflow.normalize_host_context(run.step)
        entries = fragment("form.property.change", node_id="existing", property="descriptionDisplay",
                           operation="set", value="text")["plan_items"]
        pending = workflow._make_pending(work, 0, 0, entries, host_context)
        self.assertEqual(work["confirmed"], [{"property": "descriptionDisplay", "value": "text"}])
        self.assertEqual(pending["entries"], entries)

    async def test_existing_panel_option_values_use_shared_metadata_without_string_coercion(self):
        for prop, planned, generated, expected in (("size", "大", "large", "large"),
                ("readOnlyDisplay", "显示文本", True, True), ("titlePosition", "上下", "top", "top")):
            with self.subTest(property=prop):
                context = self.person_description_run().step.context
                work = item("property_changes", "人员选择", "PersonSelect", "existing", [prop],
                            confirmed=[{"property": prop, "value": planned}])
                run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
                    property=prop, operation="set", value=generated)], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                value = proposal["actions"][0]["payload"]["value"]
                self.assertEqual(value, expected)
                self.assertIs(type(value), type(expected))

    def test_description_display_confirmed_aliases_do_not_hide_real_conflicts(self):
        work = item("property_changes", "人员选择", "PersonSelect", "existing", ["descriptionDisplay"],
                    confirmed=[{"property": "extraType", "value": "平铺"},
                               {"property": "descriptionDisplay", "value": "text"}])
        self.assertEqual(workflow._known_values(work), {"descriptionDisplay": "text"})
        work["confirmed"][1]["value"] = "icon"
        with self.assertRaisesRegex(ValueError, "冲突"):
            workflow._known_values(work)
        for value in (True, 1, ["平铺"], {"value": "平铺"}, "TEXT", " 平铺 ", "悬浮"):
            with self.subTest(value=value):
                self.assertEqual(workflow._property_option_value(work, "descriptionDisplay", value), value)
        metadata = {"options": [{"label": "冲突", "value": "text"}, {"label": "冲突", "value": "icon"}]}
        rules = SimpleNamespace(property_metadata=lambda prop: metadata)
        with patch.object(workflow, "get_component_rules", return_value=rules):
            self.assertEqual(workflow._property_option_value(work, "descriptionDisplay", "冲突"), "冲突")
        metadata["options"] = [{"label": "text", "value": "icon"}, {"label": "平铺", "value": "text"}]
        with patch.object(workflow, "get_component_rules", return_value=rules):
            self.assertEqual(workflow._property_option_value(work, "descriptionDisplay", "text"), "text")

    async def test_unsaved_field_confirmed_property_can_be_changed(self):
        context = host()
        work = item("property_changes", "原姓名", "Input", "existing", ["placeholder"],
                    confirmed=[{"property": "placeholder", "value": "确认的提示"}])
        run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
            property="placeholder", operation="set", value="调整后的提示")], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["value"], "调整后的提示")

    async def test_legacy_saved_flags_do_not_freeze_unbound_field_confirmed_property(self):
        for props in ({}, {"sourceFieldId": None}, {"sourceFieldId": " \t"}, {"sourceFieldId": 0}):
            with self.subTest(props=props):
                context = host()
                field = context["currentSchema"]["fields"][0]
                flags = {"saved": True, "isSaved": True, "persisted": True,
                         "disabledName": True, "bindingState": "persisted"}
                field.update(flags, sourceFieldId="node-id", meta={**flags, "sourceFieldId": "meta-id"})
                field["props"].update(flags, **props)
                context["nodePolicies"]["existing"].update(flags, sourceFieldId="policy-id")
                work = item("property_changes", "原姓名", "Input", "existing", ["placeholder"],
                            confirmed=[{"property": "placeholder", "value": "确认的提示"}])
                run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
                    property="placeholder", operation="set", value="调整后的提示")], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["actions"][0]["payload"]["value"], "调整后的提示")

    async def test_saved_field_confirmed_property_remains_frozen(self):
        context = host()
        context["currentSchema"]["fields"][0]["saved"] = True
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-name"
        context["nodePolicies"]["existing"]["saved"] = True
        work = item("property_changes", "原姓名", "Input", "existing", ["placeholder"],
                    confirmed=[{"property": "placeholder", "value": "确认的提示"}])
        run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
            property="placeholder", operation="set", value="调整后的提示")], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("已保存字段中冻结", result["summary"])
        self.assertFalse(run.delivered)

    async def test_frozen_full_choice_state_matches_existing_option_patch(self):
        context = host()
        node = context["currentSchema"]["fields"][0]
        node.update(componentName="SelectSingle", props={
            "label": "性别", "name": "gender", "options": {"dataSource": [
                {"primaryKey": "pk-male", "value": "1", "label": "男", "disabled": False, "activeKey": False},
                {"primaryKey": "pk-female", "value": "2", "label": "女", "disabled": False, "activeKey": False},
            ], "isColor": False, "nextValueSeed": 3}})
        context["nodePolicies"]["existing"] = policy("SelectSingle")
        expected = [
            {"primaryKey": "pk-male", "value": "1", "label": "男性", "disabled": False, "activeKey": False},
            {"primaryKey": "pk-female", "value": "2", "label": "女性", "disabled": False, "activeKey": False},
        ]
        work = item("property_changes", "性别", "SelectSingle", "existing", ["options"],
                    confirmed=[{"property": "options", "value": expected}])
        run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
            property="options", operation="set", value=[{"primaryKey": "pk-male", "label": "男性"},
                {"primaryKey": "pk-female", "label": "女性"}])], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["value"], [
            {"primaryKey": "pk-male", "label": "男性"},
            {"primaryKey": "pk-female", "label": "女性"},
        ])

    async def test_frozen_choice_state_rejects_unrequested_option_additions(self):
        context = host()
        node = context["currentSchema"]["fields"][0]
        node.update(componentName="SelectSingle", props={
            "label": "性别", "name": "gender", "options": {"dataSource": [
                {"primaryKey": "pk-male", "value": "1", "label": "男", "disabled": False, "activeKey": False},
                {"primaryKey": "pk-female", "value": "2", "label": "女", "disabled": False, "activeKey": False},
            ], "isColor": False, "nextValueSeed": 3}})
        context["nodePolicies"]["existing"] = policy("SelectSingle")
        expected = [
            {"primaryKey": "pk-male", "value": "1", "label": "男性", "disabled": False, "activeKey": False},
            {"primaryKey": "pk-female", "value": "2", "label": "女性", "disabled": False, "activeKey": False},
            {"primaryKey": "pk-other", "value": "3", "label": "其他", "disabled": False, "activeKey": False},
        ]
        work = item("property_changes", "性别", "SelectSingle", "existing", ["options"],
                    confirmed=[{"property": "options", "value": expected}])
        run = self.runner(plan(work), [fragment("form.property.change", node_id="existing",
            property="options", operation="set", value=[{"primaryKey": "pk-male", "label": "男性"},
                {"primaryKey": "pk-female", "label": "女性"}])], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "component_fragment_scope_mismatch")
        self.assertFalse(run.delivered)

    async def test_20_components_complete_without_clipping_or_early_delivery(self):
        run = self.runner(plan(*(item(label=f"字段{index}") for index in range(1, 21))),
            [creation(f"字段{index}") for index in range(1, 21)])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 20)
        self.assertEqual([action["payload"]["clientRef"] for action in proposal["actions"]],
                         [f"component_{index:02d}" for index in range(1, 21)])
        self.assertEqual(len(run.calls), 21)

    async def test_unknown_type_question_precedes_model_and_explicit_name_is_frozen(self):
        run = self.runner(plan(item(component=None, name="applicant_name")), [creation(required=True)])
        async def group(**kwargs):
            question = kwargs["questions"][0]
            return {"kind": "group", "answers": {question["id"]: {"kind": "selected", "selected_option_id": "component:Input"}}}
        run.step.clarification.request_group = AsyncMock(side_effect=group)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["name"], "applicant_name")
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(run.calls[1]["input_data"]["component_work"]["component_name"], "Input")
        question = run.step.clarification.request_group.await_args.kwargs["questions"][0]["question"]
        self.assertEqual(question, "姓名用什么类型？")
        run.step.clarification.request.assert_not_awaited()

    async def test_multi_group_creation_merges_into_one_component_and_preserves_base(self):
        values = {"enableCustomTitle": True, "customTitle": "补充说明", "description": "完整说明",
                  "descriptionDisplay": "text", "rows": 6, "size": "large", "enableQuickCopy": True}
        def response(kwargs):
            group = kwargs["input_data"]["component_work"]["properties"]
            slots = {"properties": {prop: values[prop] for prop in group}}
            if kwargs["input_data"]["component_work"]["completed_fragments"] == [] and "enableCustomTitle" in group:
                slots.update(label="说明", component_name="Input.TextArea", required=True)
            return fragment("form.field.define", **slots)
        groups = workflow._groups("Input.TextArea", list(values))
        run = self.runner(plan(item(label="说明", component="Input.TextArea", properties=values)),
            [response] * len(groups))
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        props = proposal["actions"][0]["payload"]["props"]
        self.assertTrue(props["required"])
        self.assertEqual(props["rows"], 6)
        self.assertEqual(props["customTitle"], "补充说明")
        self.assertEqual(run.calls[2]["input_data"]["component_work"]["completed_field"]["label"], "说明")
        self.assertEqual(len(run.calls), len(groups) + 1)

    async def test_empty_real_options_are_asked_instead_of_becoming_a_run_failure(self):
        run = self.runner(plan(item(label="性别", component="SelectSingle")),
            [creation("性别", "SelectSingle", options=[], required=True)],
            answers=[{"kind": "text", "text": "男、女"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertTrue(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_component_question_answer_model_is_separate_and_keeps_other_components(self):
        run = self.runner(plan(item(), item(label="性别", component="SelectSingle")),
            [creation(required=True), fragment("proposal.needs_clarification", summary="需要性别范围",
                question="性别有哪些选项？", clarification_kind="other"),
             creation("性别", "SelectSingle", options=[{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])],
            answers=[{"kind": "text", "text": "男、女"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.calls), 4)
        self.assertIn("冻结业务回答", run.calls[-1]["task"])
        self.assertTrue(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["required"])
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_copy_reads_only_frozen_real_source_and_never_changes_source(self):
        context = host()
        context["currentSchema"]["fields"].append({"id": "source", "componentName": "Input",
            "props": {"name": "copy_source", "label": "真实来源", "placeholder": "复制这一段"}})
        context["nodePolicies"]["source"] = policy("Input")
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing", ["placeholder"],
            references=[{"node_id": "source", "property": "placeholder"}])),
            [fragment("form.property.change", node_id="existing", property="placeholder", operation="copy",
                      source_node_id="source", source_property="placeholder")], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertEqual(proposal["diagnostics"][0]["code"], "OPERATION_UNSUPPORTED")
        self.assertNotIn("actions", proposal)
        self.assertEqual({node["id"] for node in run.calls[1]["input_data"]["host_context"]["currentSchema"]["fields"]},
                         {"existing", "source"})
        self.assertEqual(run.step.context, context)

    async def test_final_dependency_conflict_refuses_all_actions(self):
        run = self.runner(plan(item("property_changes", "原姓名", "Input", "existing",
            ["enableCustomTitle", "customTitle"])), [{"plan_items": [
                {"capability": "form.property.change", "slots": {"node_id": "existing",
                 "property": "enableCustomTitle", "operation": "set", "value": False}},
                {"capability": "form.property.change", "slots": {"node_id": "existing",
                 "property": "customTitle", "operation": "set", "value": "不能在关闭时设置"}}]}],
            answers=[{"kind": "selected", "selected_option_id": "workflow:pause"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "needs_clarification", result)
        self.assertIn("冲突", result["output"]["form_proposal"]["question"])
        self.assertIn("componentWork", result["output"]["form_proposal"])
        self.assertNotIn("actions", result["output"]["form_proposal"])

    async def test_model_cannot_skip_requested_component_or_smuggle_other_group_props(self):
        for response in (fragment("proposal.no_change", summary="就这样"),
                         creation(props={"rows": 6})):
            with self.subTest(response=response):
                run = self.runner(plan(item()), [response])
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)

    async def test_xlsx_source_uses_real_extraction_preserves_order_and_no_extra_model(self):
        from test_excel_requirements import import_template_source
        source = import_template_source()
        run = self.runner(plan(item(), intent="form_creation", excel_source=source), [])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(run.calls), 1)
        self.assertEqual([action["payload"]["props"]["label"] for action in proposal["actions"]],
                         ["示例：姓名", "性别", "工作内容", "公司名称", "示例：确认"])
        self.assertEqual(proposal["actions"][1]["payload"]["props"]["options"],
                         [{"label": "男", "value": "0"}, {"label": "女", "value": "1"}])
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["name"], "xm")
        self.assertNotIn("name", proposal["actions"][-1]["payload"]["props"])

    async def test_xlsx_samples_do_not_invent_required_options_or_defaults(self):
        from test_excel_requirements import data_source
        run = self.runner(plan(item(), intent="form_creation", excel_source=data_source()), [])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        for action in result["output"]["form_proposal"]["actions"]:
            for key in ("required", "options", "defaultValue"):
                self.assertNotIn(key, action["payload"]["props"])

    async def test_xlsx_missing_material_or_omission_never_produces_partial_ready(self):
        from test_excel_requirements import source
        run = self.runner(plan(item(), excel_source=source(status="needs_clarification", question="缺少完整材料")), [],
            answers=[{"kind": "selected", "selected_option_id": "workflow:pause"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "needs_clarification", result)
        self.assertNotIn("actions", result["output"]["form_proposal"])
        run = self.runner(plan(item()), [creation()])
        run.step.inputs = {"excel_source": source()}
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "failed", result)

    async def test_conversion_plan_loads_target_rules_and_keeps_requested_configuration(self):
        from test_conversion_guidance import conversion_context
        for component, target, limit in (
                ("Input", "Input.TextArea", "textLengthLimit"),
                ("Input.TextArea", None, "显示计数器")):
            with self.subTest(planned_component=component):
                context = conversion_context()
                context["currentSchema"]["fields"][0].update(saved=True, disabledName=True)
                context["nodePolicies"]["existing"].update(saved=True, bindingState="persisted")
                original = deepcopy(context)
                work = item("form_actions", "申请说明", component, "existing",
                    [limit, "rows"], capability="form.convert_component",
                    confirmed=[{"property": limit, "value": 100}, {"property": "rows", "value": 6}],
                    **({"target_component_name": target} if target else {}))
                run = self.runner(plan(work), [fragment("form.convert_component", payload={
                    "nodeId": "existing", "componentName": "Input.TextArea", "props": {}})], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(proposal["actions"]), 1)
                action = proposal["actions"][0]
                self.assertEqual(action["action"], "form.convert_component")
                self.assertEqual(action["payload"]["props"]["textLengthLimit"], 100)
                self.assertEqual(action["payload"]["props"]["rows"], 6)
                self.assertNotIn("name", action["payload"]["props"])
                index = run.calls[0]["input_data"]["host_index"]
                self.assertIn("form.convert_component", index["capabilityIndex"]["actions"])
                self.assertEqual(index["nodes"][0]["bindingState"], "unbound")
                self.assertTrue(index["nodes"][0]["policy"]["canConvert"])
                generated = run.calls[1]["input_data"]
                self.assertEqual(generated["component_work"]["component_name"], "Input")
                self.assertEqual(generated["component_work"]["target_component_name"], "Input.TextArea")
                target_rules = generated["host_context"]["capabilities"]["components"]["Input.TextArea"]["properties"]
                self.assertIn("textLengthLimit", target_rules)
                self.assertNotIn("defaultValue", target_rules)
                self.assertEqual(run.step.clarification.request.await_count, 0)
                self.assertEqual(context, original)

    async def test_conversion_target_survives_business_replanning(self):
        from test_conversion_guidance import conversion_context
        initial = item("form_actions", "申请说明", "Input", "existing",
            ["textLengthLimit", "rows"], capability="form.convert_component",
            target_component_name="Input.TextArea", confirmed=[
                {"property": "textLengthLimit", "value": 100}, {"property": "rows", "value": 4}])
        answered = item("form_actions", "申请说明", "Input", "existing",
            ["descriptionDisplay"], capability="form.convert_component",
            confirmed=[{"property": "descriptionDisplay", "value": "icon"}])
        run = self.runner(plan(initial, question="描述信息用什么方式显示？"),
            [plan(answered), fragment("form.convert_component", payload={
                "nodeId": "existing", "componentName": "Input.TextArea", "props": {}})],
            context=conversion_context(), answers=[{"kind": "text", "text": "问号"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        props = proposal["actions"][0]["payload"]["props"]
        self.assertEqual(props["textLengthLimit"], 100)
        self.assertEqual(props["rows"], 4)
        self.assertEqual(props["descriptionDisplay"], "icon")
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_conversion_target_preserves_native_optional_rows_question(self):
        from test_conversion_guidance import conversion_context
        run = self.runner(plan(item("form_actions", "申请说明", "Input", "existing",
            ["textLengthLimit"], capability="form.convert_component", target_component_name="Input.TextArea",
            confirmed=[{"property": "textLengthLimit", "value": 100}])),
            [fragment("form.convert_component", payload={
                "nodeId": "existing", "componentName": "Input.TextArea", "props": {}})],
            context=conversion_context(), answers=[{"kind": "text", "text": "4"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["rows"], 4)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["textLengthLimit"], 100)
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_conversion_target_and_requested_properties_cannot_be_silently_changed(self):
        from test_conversion_guidance import conversion_context
        for target, props in (("NumberPicker", {}), ("Input.TextArea", {"rows": 4})):
            with self.subTest(target=target):
                run = self.runner(plan(item("form_actions", "申请说明", "Input", "existing",
                    ["textLengthLimit"], capability="form.convert_component", target_component_name="Input.TextArea")),
                    [fragment("form.convert_component", payload={
                        "nodeId": "existing", "componentName": target, "props": props})],
                    context=conversion_context())
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)
                if target == "Input.TextArea":
                    diagnostic = result["diagnostics"][0]
                    self.assertEqual(diagnostic["componentName"], "Input.TextArea")
                    self.assertEqual(diagnostic["missingProperties"], ["textLengthLimit"])

    async def test_conversion_plan_still_checks_binding_and_node_authorization(self):
        from test_conversion_guidance import conversion_context
        for state, allowed in (("stored-field", True), (False, True), (None, False)):
            with self.subTest(source_field_id=state, can_convert=allowed):
                context = conversion_context()
                context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = state
                context["nodePolicies"]["existing"]["canConvert"] = allowed
                run = self.runner(plan(item("form_actions", "申请说明", "Input", "existing",
                    capability="form.convert_component", target_component_name="Input.TextArea")),
                    [fragment("form.convert_component", payload={
                        "nodeId": "existing", "componentName": "Input.TextArea", "props": {"rows": 4}})],
                    context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)
                run.step.clarification.request.assert_not_awaited()

    async def test_conversion_rows_native_question_preserved_in_final_batch(self):
        from test_conversion_guidance import conversion_context
        context = conversion_context()
        run = self.runner(plan(item("form_actions", "申请说明", "Input", "existing",
            capability="form.convert_component")), [fragment("form.convert_component", payload={
                "nodeId": "existing", "componentName": "Input.TextArea", "props": {}})],
            context=context, answers=[{"kind": "text", "text": "6"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["rows"], 6)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_choice_conversion_confirmation_is_remapped_after_another_component(self):
        from test_conversion_guidance import conversion_context
        context = conversion_context("Radio.Group")
        context["currentSchema"]["fields"][0]["props"].update(options=[
            {"primaryKey": "a", "label": "甲", "value": "1"}, {"primaryKey": "b", "label": "乙", "value": "2"}])
        context["currentSchema"]["fields"].append({"id": "other", "componentName": "Input",
            "props": {"name": "other_field", "label": "其他"}})
        context["nodePolicies"]["other"] = policy("Input")
        run = self.runner(plan(item("property_changes", "其他", "Input", "other", ["label"]),
            item("form_actions", "申请说明", "Radio.Group", "existing", capability="form.convert_component")),
            [fragment("form.property.change", node_id="other", property="label", operation="set", value="其他标题"),
             fragment("form.convert_component", payload={
                "nodeId": "existing", "componentName": "SelectSingle", "props": {}})], context=context,
            answers=[{"kind": "selected", "selected_option_id": "continue"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["action"] for action in proposal["actions"]],
                         ["form.apply_property_change", "form.convert_component"])
        self.assertEqual(run.step.clarification.request.await_count, 1)

    async def test_planning_cannot_adopt_a_new_revision_after_model_work(self):
        run = self.runner(plan(item()), [])
        response = plan(item())
        def changed(_kwargs):
            run.step.context["target"]["revision"] = "r2"
            return response
        async def mutate(**kwargs):
            kwargs_copy = deepcopy(response)
            changed(kwargs)
            return kwargs["compiler"](kwargs_copy, None)
        run.step.native_capability.generate.side_effect = mutate
        result = await self.run_step(run, workflow.WORK_PLAN_STEP)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)

    async def test_capability_and_final_snapshot_changes_invalidate_checkpoint(self):
        run = self.runner(plan(item()), [creation()])
        for key in run.keys[:-1]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        restrict(run.step.context, {"actions": []})
        result = await self.run_step(run, run.keys[-1])
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)


if __name__ == "__main__":
    unittest.main()
