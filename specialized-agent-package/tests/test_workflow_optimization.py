"""Avoid duplicate work without bypassing final compilation or native recovery."""
from copy import deepcopy
import json
from unittest.mock import patch

from compiler_package import load_compiler_module
from test_capability_profile import host
from workflow_fixtures import WorkflowTestCase, creation, fragment, item, plan, workflow

proposal = load_compiler_module("proposal")
checkpoints = load_compiler_module("work_checkpoint")


class WorkflowOptimizationTests(WorkflowTestCase):
    async def test_ten_complete_fields_compile_each_component_once_then_the_whole_batch(self):
        run = self.runner(plan(*(item(label=f"字段{i}") for i in range(10))),
            [creation(label=f"字段{i}") for i in range(10)])
        context = deepcopy(run.step.context)
        with patch.object(workflow, "compile_form_proposal", wraps=workflow.compile_form_proposal) as compile_ir:
            result = await self.finish(run)
        output = result["output"]["form_proposal"]
        self.assertEqual(output["status"], "ready", result)
        self.assertEqual(len(output["actions"]), 10)
        self.assertEqual(compile_ir.call_count, 11)
        self.assertEqual(len(compile_ir.call_args_list[-1].args[0]["plan_items"]), 11)
        self.assertEqual(len(run.calls), 11)
        self.assertEqual(len(run.delivered), 1)
        self.assertEqual(run.step.context, context)

    async def test_changed_or_unmarked_component_is_checked_before_batch_delivery(self):
        for change in ("unmarked", "changed"):
            with self.subTest(change=change):
                run = self.runner(plan(item()), [creation()])
                for key in run.keys[:2]:
                    result = await self.run_step(run, key)
                    self.assertEqual(result["status"], "completed", result)
                current = run.step.inputs["items"][0]
                self.assertIn("validatedComponent", current)
                if change == "unmarked":
                    current.pop("validatedComponent")
                else:
                    current["field"]["placeholder"] = "请填写姓名"
                with patch.object(workflow, "_resolve_component", wraps=workflow._resolve_component) as resolve:
                    result = await self.run_step(run, workflow.ASSEMBLE_STEP)
                self.assertEqual(result["status"], "completed", result)
                self.assertEqual(resolve.await_count, 1)
                result = await self.run_step(run, run.keys[-1])
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
                if change == "changed":
                    self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["placeholder"], "请填写姓名")

    async def test_final_batch_still_rejects_cross_component_name_conflicts(self):
        run = self.runner(plan(item(label="姓名", name="same"), item(label="电话", name="same")),
            [creation(name="same"), creation(label="电话", name="same")])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)

    async def test_revision_and_discussion_assemble_only_in_registered_assembly_step(self):
        for discussion in (True, False):
            with self.subTest(discussion=discussion):
                context = host()
                draft = proposal.compile_form_proposal({"plan_items": [
                    {"capability": "proposal.begin", "slots": {"summary": "新增电话", "request_intent": "field_change",
                        "mode": "append", "result_kind": "form_fields"}},
                    {"capability": "form.field.define", "slots": {"label": "电话", "name": "phone",
                        "client_ref": "phone", "component_name": "Input"}},
                ]}, context)["output"]["form_proposal"]
                context["proposalDraft"] = draft
                work = item("no_change", None, None) if discussion else item("property_changes", "电话", "Input", properties=["label"])
                response = (fragment("proposal.no_change", summary="电话使用单行文本。", request_intent="other") if discussion else
                    fragment("proposal.begin", summary="修改电话标题", result_kind="form_changes", mode="append",
                        request_intent="field_change", draft_revision={"proposal_id": draft["proposalId"],
                            "updates": [{"action_id": draft["actions"][0]["actionId"], "payload": {"props": {"label": "联系电话"}}}],
                            "remove_action_ids": []}))
                run = self.runner(plan(work, intent="other" if discussion else "field_change",
                    base_proposal_id=draft["proposalId"]), [response], context=context)
                with patch.object(workflow, "_assemble", wraps=workflow._assemble) as assemble:
                    for key in run.keys[:2]:
                        result = await self.run_step(run, key)
                        self.assertEqual(result["status"], "completed", result)
                    assemble.assert_not_awaited()
                    result = await self.run_step(run, workflow.ASSEMBLE_STEP)
                    self.assertEqual(result["status"], "completed", result)
                    self.assertEqual(assemble.await_count, 1)
                result = await self.run_step(run, run.keys[-1])
                output = result["output"]["form_proposal"]
                self.assertEqual(output["status"], "no_change" if discussion else "ready", result)
                self.assertEqual(len(run.delivered), 1)
                if not discussion:
                    self.assertEqual(output["actions"][0]["payload"]["props"]["label"], "联系电话")

    async def test_serial_stages_initialize_each_checkpoint_once(self):
        run = self.runner(plan(item()), [creation()])
        original = checkpoints.WorkCheckpoint.begin
        calls = []
        def begin(runtime, stage, state):
            calls.append((stage, deepcopy(state)))
            original(runtime, stage, state)
        with patch.object(checkpoints.WorkCheckpoint, "begin", begin):
            result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(calls), 6)
        self.assertTrue(all(left != right for left, right in zip(calls, calls[1:])))

    def test_budget_serializes_once_and_returns_detached_json(self):
        original = {"items": [{"label": "姓名"}]}
        with patch.object(workflow.json, "dumps", wraps=json.dumps) as dumps:
            copied = workflow._budget(original)
        self.assertEqual(dumps.call_count, 1)
        copied["items"][0]["label"] = "新标题"
        self.assertEqual(original["items"][0]["label"], "姓名")
        with self.assertRaises(ValueError):
            workflow._budget({"invalid": float("nan")})
        with self.assertRaisesRegex(ValueError, "4 MiB"):
            workflow._budget({"text": "x" * (4 * 1024 * 1024)})

    async def test_changed_conversion_decision_requires_native_confirmation_again(self):
        from test_conversion_guidance import conversion_context

        context = conversion_context("Radio.Group")
        context["currentSchema"]["fields"][0]["props"]["options"] = [
            {"primaryKey": "a", "label": "甲", "value": "1"}]
        run = self.runner(plan(item("form_actions", "申请说明", "Radio.Group", "existing",
            capability="form.convert_component")), [fragment("form.convert_component", payload={
                "nodeId": "existing", "componentName": "Input.TextArea", "props": {}})], context=context,
            answers=[{"kind": "selected", "selected_option_id": "continue"}, {"kind": "text", "text": "6"},
                     {"kind": "selected", "selected_option_id": "continue"}])
        for key in run.keys[:2]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        current = run.step.inputs["items"][0]
        self.assertIn("validatedComponent", current)
        current["conversionDecisions"]["confirmed"] = []
        for key in run.keys[2:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["rows"], 6)
        self.assertEqual(run.step.clarification.request.await_count, 3)
        self.assertEqual(len(run.calls), 2)

    async def test_revision_native_completion_and_conversion_resume_without_regenerating(self):
        from test_conversion_guidance import conversion_context

        class Waiting(Exception):
            pass

        for conversion in (False, True):
            with self.subTest(conversion=conversion):
                context = conversion_context("Radio.Group") if conversion else host()
                if conversion:
                    context["currentSchema"]["fields"][0]["props"]["options"] = [
                        {"primaryKey": "a", "label": "甲", "value": "1"}]
                draft = proposal.compile_form_proposal({"plan_items": [
                    {"capability": "proposal.begin", "slots": {"summary": "新增电话", "request_intent": "field_change",
                        "mode": "append", "result_kind": "form_fields"}},
                    {"capability": "form.field.define", "slots": {"label": "电话", "name": "phone",
                        "client_ref": "phone", "component_name": "Input"}},
                ]}, context)["output"]["form_proposal"]
                context["proposalDraft"] = deepcopy(draft)
                work = (item("form_actions", "申请说明", "Radio.Group", "existing", capability="form.convert_component",
                             target_component_name="Input.TextArea") if conversion else item(label="性别", component="Radio.Group"))
                extra = (fragment("form.convert_component", payload={"nodeId": "existing",
                         "componentName": "Input.TextArea", "props": {}}) if conversion else
                    fragment("form.add_component", payload={"clientRef": "gender", "componentName": "Radio.Group",
                        "props": {"label": "性别", "name": "gender"}, "target": {"kind": "root"}}))
                response = fragment("proposal.begin", summary="调整待确认方案", result_kind="form_changes",
                    mode="append", request_intent="field_change", draft_revision={"proposal_id": draft["proposalId"],
                        "updates": [], "remove_action_ids": []})
                response["plan_items"].extend(extra["plan_items"])
                run = self.runner(plan(work, base_proposal_id=draft["proposalId"]), [response], context=context)
                for key in run.keys[:2]:
                    result = await self.run_step(run, key)
                    self.assertEqual(result["status"], "completed", result)
                original = deepcopy(run.step.inputs)
                prompts = []
                async def wait(**kwargs):
                    prompts.append(deepcopy(kwargs))
                    if len(prompts) == 1:
                        return ({"kind": "selected", "selected_option_id": "continue"} if conversion else
                                {"kind": "text", "text": "不确定"})
                    raise Waiting()
                run.step.clarification.request.side_effect = wait
                with self.assertRaises(Waiting):
                    await self.run_step(run, workflow.ASSEMBLE_STEP)
                self.assertTrue(prompts[-1]["key"].startswith("form-work.v3."))
                run.step.inputs = original
                run.step.resume_metadata = {"clarification_key": prompts[-1]["key"]}
                async def answer(**kwargs):
                    self.assertEqual(kwargs, prompts[-1])
                    return {"kind": "text", "text": "6" if conversion else "男、女"}
                run.step.clarification.request.side_effect = answer
                result = await self.run_step(run, workflow.ASSEMBLE_STEP)
                self.assertEqual(result["status"], "completed", result)
                result = await self.run_step(run, run.keys[-1])
                output = result["output"]["form_proposal"]
                self.assertEqual(output["status"], "ready", result)
                self.assertEqual(len(output["actions"]), 2)
                self.assertEqual(output["actions"][0], draft["actions"][0])
                self.assertEqual(len(run.calls), 2)
                self.assertEqual(len(run.delivered), 1)
                self.assertEqual(run.step.clarification.request.await_count, 3)
                if conversion:
                    self.assertEqual(output["actions"][1]["payload"]["props"]["rows"], 6)
                else:
                    self.assertEqual(output["actions"][1]["payload"]["props"]["options"],
                                     [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])

    async def test_validated_marker_never_bypasses_a_changed_host_snapshot(self):
        run = self.runner(plan(item()), [creation()])
        for key in run.keys[:2]:
            await self.run_step(run, key)
        self.assertIn("validatedComponent", run.step.inputs["items"][0])
        run.step.context["target"]["revision"] = "changed"
        with patch.object(workflow, "compile_form_proposal", wraps=workflow.compile_form_proposal) as compile_ir:
            result = await self.run_step(run, workflow.ASSEMBLE_STEP)
        self.assertEqual(result["status"], "failed", result)
        compile_ir.assert_not_called()
        self.assertFalse(run.delivered)

    async def test_common_domain_rule_occurs_once_in_property_group_request(self):
        result, run = await self.run_workflow(plan(item("property_changes", "原姓名", "Input", "existing", ["label"])),
            [fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")])
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        request = run.calls[-1]
        self.assertEqual(request["prompt_rules"].count("仅处理表单业务。"), 1)
        self.assertNotIn("仅处理表单业务。", request["task"])
