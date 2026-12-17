"""Missing business information must be collected before any confirmation draft."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview
from test_form_field_list import blank_context, assert_non_executable, assert_action_draft
from test_form_proposal import compile_items, host_context
from compiler_package import load_compiler_module

completion = load_compiler_module("completion")


def fields_ir(component="SelectSingle", options=None, mode="replace_empty_form"):
    field = {"client_ref": "gender", "name": "gender", "label": "性别", "component_name": component}
    if options is not None:
        field["options"] = options
    return {"plan_items": [
        {"capability": "proposal.begin", "slots": {"summary": "创建学生信息表单。", "title": "学生信息",
            "request_intent": "form_creation", "result_kind": "form_fields", "mode": mode}},
        {"capability": "form.field.define", "slots": {"client_ref": "student_name", "name": "student_name", "label": "姓名", "component_name": "Input", "required": True}},
        {"capability": "form.field.define", "slots": field},
    ]}


class ProposalCompletionTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    def context(self, ir, *answers, host=None):
        context = SimpleNamespace(inputs="生成学生信息表单，包含姓名和性别", context=deepcopy(host or blank_context()),
            clarification=SimpleNamespace(request=AsyncMock(side_effect=list(answers))), event_publisher=AsyncMock())
        async def generate(**kwargs):
            return kwargs["compiler"](ir, None)
        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        return context

    async def finish(self, context):
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        context.inputs = prepared["output"]
        waiting = await self.agent.collect_guidance(context)
        self.assertEqual(waiting["status"], "completed", waiting)
        context.inputs = waiting["output"]
        validated = await self.agent.prepare_confirmed_requirement(context)
        self.assertEqual(validated["status"], "completed", validated)
        context.inputs = validated["output"]
        return await self.agent.generate_confirmed_proposal(context)

    async def test_complete_form_passes_directly_without_questions(self):
        ir = fields_ir(options=[{"label": "未说明", "value": "unspecified"}])
        context = self.context(ir)
        result = await self.finish(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready")
        assert_action_draft(self, proposal)
        context.clarification.request.assert_not_awaited()
        context.native_capability.generate.assert_awaited_once()
        context.event_publisher.assert_awaited_once()

    async def test_known_options_default_type_at_three_four_boundary_without_questions(self):
        for mode in ("replace_empty_form", "append"):
            for count, expected in ((1, "Radio.Group"), (3, "Radio.Group"), (4, "SelectSingle"), (5, "SelectSingle")):
                with self.subTest(mode=mode, count=count):
                    options = [{"label": f"类型{i}", "value": str(i)} for i in range(1, count + 1)]
                    ir = fields_ir(options=options, mode=mode)
                    field = ir["plan_items"][2]["slots"]
                    field["label"] = "业务类型"
                    field.pop("component_name")
                    before = deepcopy(ir)
                    host = blank_context()
                    if mode == "append":
                        host["currentSchema"]["fields"] = deepcopy(host_context().context["currentSchema"]["fields"])
                        host["canvas"]["isBlank"] = False
                    context = self.context(ir, host=host)
                    result = await self.finish(context)
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(proposal["status"], "ready", result)
                    payload = proposal["actions"][1]["payload"]
                    self.assertEqual(payload["componentName"], expected)
                    self.assertEqual(payload["props"]["options"], options)
                    self.assertEqual(ir, before)
                    context.clarification.request.assert_not_awaited()

    async def test_explicit_choice_type_is_not_overridden_by_option_count(self):
        for component, count in (("SelectSingle", 3), ("Radio.Group", 4), ("SelectMulti", 3), ("CheckboxGroup", 5)):
            with self.subTest(component=component):
                options = [{"label": f"类型{i}", "value": str(i)} for i in range(1, count + 1)]
                context = self.context(fields_ir(component, options))
                result = await self.finish(context)
                payload = result["output"]["form_proposal"]["actions"][1]["payload"]
                self.assertEqual(payload["componentName"], component)
                self.assertEqual(payload["props"]["options"], options)
                context.clarification.request.assert_not_awaited()

    async def test_empty_options_enter_wait_before_card_and_preserve_all_fields(self):
        for component in ("SelectSingle", "SelectMulti", "CheckboxGroup"):
            with self.subTest(component=component):
                ir = fields_ir(component, [])
                before = deepcopy(ir)
                context = self.context(ir, {"kind": "text", "text": "男=male\n女=female"})
                host = deepcopy(context.context)
                prepared = await self.agent.prepare_form_requirement(context)
                self.assertEqual(prepared["status"], "completed", prepared)
                proposal = prepared["output"]["proposal"]
                self.assertEqual(proposal["status"], "needs_clarification")
                self.assertEqual(proposal["clarificationKind"], "form_completion")
                assert_non_executable(self, proposal)
                self.assertIn("性别", proposal["question"])
                context.event_publisher.assert_not_awaited()
                context.inputs = prepared["output"]
                first = await self.agent.collect_guidance(context)
                context.inputs = first["output"]
                result = await self.agent.generate_confirmed_proposal(context)
                final = result["output"]["form_proposal"]
                self.assertEqual(final["status"], "ready")
                self.assertEqual([a["payload"]["props"]["label"] for a in final["actions"]], ["姓名", "性别"])
                self.assertTrue(final["actions"][0]["payload"]["props"]["required"])
                self.assertEqual(final["actions"][1]["payload"]["props"]["options"], [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])
                self.assertNotIn("formCompletion", final)
                self.assertEqual(context.context, host)
                self.assertEqual(ir, before)
                context.native_capability.generate.assert_awaited_once()
                context.clarification.request.assert_awaited_once()
                context.event_publisher.assert_awaited_once()

    async def test_invalid_answers_repeat_and_never_guess_option_values(self):
        ir = fields_ir(options=[{"label": "男", "value": "male"}, {"label": "女", "value": "male"}])
        context = self.context(ir, {"kind": "text", "text": "不确定"},
            {"kind": "text", "text": "男=same\n女=same"}, {"kind": "text", "text": "男=male\n女=female"})
        result = await self.finish(context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        calls = context.clarification.request.await_args_list
        self.assertEqual(len(calls), 3)
        self.assertEqual(len({c.kwargs["key"] for c in calls}), 3)
        self.assertIn("当前选项", calls[0].kwargs["question"])
        self.assertIn("明确", calls[1].kwargs["question"])
        self.assertIn("不能重复", calls[2].kwargs["question"])

    async def test_append_preserves_target_and_existing_nodes(self):
        ir = fields_ir(options=[], mode="append")
        ir["plan_items"][0]["slots"]["target"] = {"kind": "relative", "anchorNodeId": "reason", "position": "after"}
        context = self.context(ir, {"kind": "text", "text": "未知=unknown"}, host=host_context().context)
        result = await self.finish(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready")
        self.assertEqual(proposal["contractVersion"], "form_change_proposal.v1")
        self.assertEqual([a["payload"]["target"]["index"] for a in proposal["actions"]], [1, 2])

    async def test_partial_names_and_types_are_collected_one_at_a_time(self):
        ir = fields_ir()
        field = ir["plan_items"][2]["slots"]
        field.pop("label")
        field.pop("component_name")
        context = self.context(ir, {"kind": "text", "text": "下拉单选"}, {"kind": "text", "text": "性别"},
                               {"kind": "text", "text": "未说明=unspecified"})
        result = await self.finish(context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        calls = context.clarification.request.await_args_list
        self.assertIn("组件", calls[0].kwargs["question"])
        self.assertIn("名称", calls[1].kwargs["question"])
        self.assertIn("选项", calls[2].kwargs["question"])

    async def test_static_props_options_are_completed_without_exposing_internal_data(self):
        from test_component_creation import context_for

        ir = fields_ir()
        field = ir["plan_items"][2]["slots"]
        field["label"] = "任职状态"
        field["props"] = {"options": [], "placeholder": "请选择任职状态"}
        original = deepcopy(ir)
        context = self.context(ir, {"kind": "text", "text": "在职=employee\n离职=former"},
                               host=context_for("SelectSingle"))
        result = await self.finish(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready")
        props = proposal["actions"][1]["payload"]["props"]
        self.assertEqual(props["options"], [{"label": "在职", "value": "1"},
                                           {"label": "离职", "value": "2"}])
        self.assertEqual(props["placeholder"], "请选择任职状态")
        question = context.clarification.request.await_args.kwargs["question"]
        self.assertIn("任职状态", question)
        for internal in ("JSON", "label/value", "对象数组"):
            self.assertNotIn(internal, question)
        self.assertEqual(ir, original)
        context.clarification.request.assert_awaited_once()
        context.native_capability.generate.assert_awaited_once()

    async def test_static_props_gender_completion_keeps_same_text_and_existing_code_rules(self):
        from test_component_creation import context_for

        for options in ([], [{"label": "男", "value": "male"}, {"label": "女", "value": "male"}]):
            with self.subTest(options=options):
                ir = fields_ir()
                ir["plan_items"][2]["slots"]["props"] = {"options": options}
                context = self.context(ir, {"kind": "text", "text": "男、女"},
                                       {"kind": "text", "text": "男=male\n女=female"},
                                       host=context_for("SelectSingle"))
                result = await self.finish(context)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready")
                expected = [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}]
                self.assertEqual(proposal["actions"][1]["payload"]["props"]["options"], expected)
                self.assertEqual(context.clarification.request.await_count, 1)

    async def test_component_completion_keeps_extended_candidates_and_standard_aliases(self):
        from test_component_creation import context_for

        for label, component in (("评分", "Rating"), ("单行文本", "Input"), ("多行文本", "Input.TextArea")):
            with self.subTest(label=label):
                ir = fields_ir()
                field = ir["plan_items"][2]["slots"]
                field.pop("component_name")
                field["label"] = "补充信息"
                context = self.context(ir, {"kind": "text", "text": label}, host=context_for("Rating"))
                result = await self.finish(context)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready")
                self.assertEqual(proposal["actions"][1]["payload"]["componentName"], component)
                options = context.clarification.request.await_args.kwargs["options"]
                self.assertIn({"id": "component:Rating", "label": "评分"}, options)
                context.clarification.request.assert_awaited_once()

    async def test_no_fields_asks_name_then_type_without_defaulting_to_input(self):
        ir = fields_ir()
        ir["plan_items"] = ir["plan_items"][:1]
        context = self.context(ir, {"kind": "text", "text": "学号"}, {"kind": "selected", "selected_option_id": "component:Input"})
        result = await self.finish(context)
        final = result["output"]["form_proposal"]
        self.assertEqual(final["status"], "ready")
        self.assertEqual(len(final["actions"]), 1)
        self.assertEqual(final["actions"][0]["payload"]["props"]["label"], "学号")
        self.assertEqual(context.clarification.request.await_count, 2)

    async def test_cancel_pause_missing_sdk_and_exhaustion_have_no_actions(self):
        for answer in ({"kind": "cancelled"}, {"kind": "selected", "selected_option_id": "cancel"},
                       {"kind": "selected", "selected_option_id": "pause"}, {"kind": "exhausted"}, None):
            with self.subTest(answer=answer):
                context = self.context(fields_ir(), answer)
                if answer is None:
                    del context.clarification
                result = await self.finish(context)
                proposal = result["output"]["form_proposal"]
                self.assertIn(proposal["status"], {"no_change", "needs_clarification"})
                assert_non_executable(self, proposal)
                if proposal["status"] == "no_change":
                    self.assertNotIn("formCompletion", proposal)

    async def test_snapshot_change_and_unknown_option_fail_without_artifact(self):
        for stale in (True, False):
            context = self.context(fields_ir())
            prepared = await self.agent.prepare_form_requirement(context)
            context.inputs = prepared["output"]
            if stale:
                context.context["target"]["revision"] = "new"
            else:
                context.clarification.request.side_effect = None
                context.clarification.request.return_value = {"kind": "selected", "selected_option_id": "old-choice"}
            result = await self.agent.collect_guidance(context)
            self.assertEqual(result["status"], "failed")
            context.event_publisher.assert_not_awaited()

    async def test_wait_replay_uses_same_keys_and_never_regenerates(self):
        context = self.context(fields_ir(), {"kind": "text", "text": "未知=unknown"}, {"kind": "text", "text": "未知=unknown"})
        prepared = await self.agent.prepare_form_requirement(context)
        context.inputs = prepared["output"]
        before = deepcopy(context.inputs)
        first = await self.agent.collect_guidance(context)
        replay = await self.agent.collect_guidance(context)
        self.assertEqual(first, replay)
        self.assertEqual(context.inputs, before)
        self.assertEqual(*context.clarification.request.await_args_list)
        context.native_capability.generate.assert_awaited_once()

    async def test_incomplete_final_generation_after_scenario_answer_still_waits(self):
        context = self.context(fields_ir(), {"kind": "text", "text": "未知=unknown"})
        context.inputs = {"original_input": "生成学生表", "proposal": {"status": "needs_clarification"},
                          "answer": {"question": "哪些字段？", "text": "姓名和性别"}}
        result = await self.agent.generate_confirmed_proposal(context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        context.clarification.request.assert_awaited_once()
        context.native_capability.generate.assert_awaited_once()
        context.event_publisher.assert_awaited_once()

    def test_malformed_options_and_raw_actions_cannot_bypass_completeness(self):
        for invalid in (None, [], [{"label": "男"}], [{"label": "", "value": "male"}], "男", [1]):
            for capability in ("form.add_component", "form.update_component_options", "form.update_component"):
                with self.subTest(invalid=invalid, capability=capability):
                    host = host_context().context
                    payload = ({"clientRef": "new_choice", "componentName": "SelectSingle", "props": {"label": "类型", "name": "new_choice", "options": invalid}, "target": {"kind": "root"}}
                               if capability == "form.add_component" else {"nodeId": "draft-choice", **({"changes": {"options": invalid}} if capability == "form.update_component" else {"options": invalid})})
                    proposal = compile_items([
                        {"capability": "proposal.begin", "slots": {"summary": "调整选项", "result_kind": "form_actions", "mode": "append"}},
                        {"capability": capability, "slots": {"payload": payload}},
                    ], SimpleNamespace(context=host))
                    self.assertEqual(proposal["status"], "needs_clarification")
                    assert_non_executable(self, proposal)

    def test_raw_add_missing_options_requires_creation_authorization_before_business_question(self):
        host = host_context().context
        writable = host["capabilities"]["components"]["SelectSingle"]["writableProps"]
        writable.remove("options")
        proposal = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "新增分类", "result_kind": "form_actions", "mode": "append"}},
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "new_choice", "componentName": "SelectSingle",
                "props": {"label": "分类", "name": "new_choice", "options": []},
                "target": {"kind": "root"}}}},
        ], SimpleNamespace(context=host))
        self.assertEqual(proposal["status"], "unsupported")
        self.assertEqual(proposal["diagnostics"][0]["code"], "UNSUPPORTED_PROPERTY")
        assert_non_executable(self, proposal)

    async def test_normal_clarification_answer_can_trigger_structural_followup(self):
        from test_guidance import scenario
        context = self.context(fields_ir(), {"kind": "text", "text": "学生信息登记"},
                               {"kind": "text", "text": "未说明=unspecified"})
        calls = 0
        async def generate(**kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                item = scenario()
                item["slots"]["request_intent"] = "form_creation"
                return kwargs["compiler"]({"plan_items": [item]}, None)
            return kwargs["compiler"](fields_ir(), None)
        context.native_capability.generate.side_effect = generate
        result = await self.finish(context)
        final = result["output"]["form_proposal"]
        self.assertEqual(final["status"], "ready")
        self.assertEqual(context.native_capability.generate.await_count, 2)
        self.assertEqual(context.clarification.request.await_count, 2)
        self.assertEqual(final["actions"][1]["payload"]["props"]["options"], [{"label": "未说明", "value": "1"}])
        context.event_publisher.assert_awaited_once()
        checkpoint = deepcopy(context.inputs)
        context.clarification.request.side_effect = None
        context.clarification.request.return_value = {"kind": "text", "text": "未说明=unspecified"}
        replay = await self.agent.generate_confirmed_proposal(context)
        self.assertEqual(replay, result)
        self.assertEqual(context.inputs, checkpoint)
        self.assertEqual(context.native_capability.generate.await_count, 2)
        calls = context.clarification.request.await_args_list
        self.assertEqual(calls[-2], calls[-1])

    async def test_multiple_incomplete_fields_are_collected_and_replayed(self):
        ir = fields_ir(options=[])
        ir["plan_items"][1]["slots"]["component_name"] = "SelectSingle"
        context = self.context(ir)
        context.clarification.request.side_effect = lambda **kw: {"kind": "text", "text": "用户指定=explicit"}
        prepared = await self.agent.prepare_form_requirement(context)
        context.inputs = prepared["output"]
        original = deepcopy(context.inputs)
        first = await self.agent.collect_guidance(context)
        replay = await self.agent.collect_guidance(context)
        self.assertEqual(first, replay)
        self.assertEqual(context.inputs, original)
        calls = context.clarification.request.await_args_list
        self.assertEqual(calls[:2], calls[2:])
        self.assertNotEqual(calls[0].kwargs["key"], calls[1].kwargs["key"])
        final = first["output"]["proposal"]
        self.assertEqual(final["status"], "ready")
        self.assertTrue(all(a["payload"]["props"]["options"] for a in final["actions"]))
        context.native_capability.generate.assert_awaited_once()

    async def test_raw_option_completion_and_mixed_removal_preserve_original_order(self):
        for action in ("form.add_component", "form.update_component_options", "form.update_component"):
            with self.subTest(action=action):
                payload = ({"clientRef": "new_choice", "componentName": "SelectSingle", "props": {"label": "分类", "name": "new_choice", "options": []}, "target": {"kind": "root", "index": 1}}
                    if action == "form.add_component" else {"nodeId": "draft-choice", **({"options": []} if action == "form.update_component_options" else {"changes": {"options": []}})})
                ir = {"plan_items": [
                    {"capability": "proposal.begin", "slots": {"summary": "调整选项", "result_kind": "form_actions", "mode": "append"}},
                    {"capability": action, "slots": {"payload": payload}},
                ]}
                context = self.context(ir, {"kind": "text", "text": "自选=custom"}, host=host_context().context)
                result = await self.finish(context)
                final = result["output"]["form_proposal"]
                self.assertEqual(final["status"], "ready")
                self.assertEqual(final["actions"][0]["action"], action)
        ir = fields_ir(options=[], mode="append")
        ir["plan_items"][0]["slots"]["result_kind"] = "form_changes"
        ir["plan_items"].insert(1, {"capability": "form.remove_component", "slots": {"payload": {"nodeId": "reason"}}})
        transient = host_context().context
        transient["currentSchema"]["fields"][0]["isSaved"] = False
        transient["currentSchema"]["fields"][0]["props"].pop("sourceFieldId")
        context = self.context(ir, {"kind": "text", "text": "自选=custom"}, host=transient)
        result = await self.finish(context)
        final = result["output"]["form_proposal"]
        self.assertEqual(final["status"], "ready")
        self.assertEqual([a["action"] for a in final["actions"]], ["form.remove_component", "form.add_component", "form.add_component"])
        self.assertIn(final["actions"][0]["actionId"], final["actions"][1]["dependsOn"])

    def test_malformed_option_shapes_and_host_limit_never_produce_ready(self):
        for options in (None, [], "男、女", ["男"], [{"label": "男"}], [{"label": "", "value": "m"}],
                        [{"label": "男", "value": 1}], [{"label": "男", "value": "m"}, {"label": "女", "value": "m"}]):
            with self.subTest(options=options):
                proposal = compile_items(fields_ir(options=options)["plan_items"], SimpleNamespace(context=blank_context()))
                self.assertEqual(proposal["status"], "needs_clarification")
                assert_non_executable(self, proposal)
        host = deepcopy(blank_context())
        host["capabilities"]["optionRules"]["maxOptions"] = 1
        proposal = compile_items(fields_ir(options=[{"label": "男", "value": "m"}, {"label": "女", "value": "f"}])["plan_items"], SimpleNamespace(context=host))
        self.assertEqual(proposal["status"], "needs_clarification")
        self.assertIn("数量超过", proposal["question"])

    def test_option_questions_use_business_descriptions_instead_of_json(self):
        ir = fields_ir(options=[{"label": "男", "value": "male"}, {"label": "女", "value": "male"}])
        result = compile_items(ir["plan_items"], SimpleNamespace(context=blank_context()))
        question = result["question"]
        self.assertIn("男（保存值：male）", question)
        self.assertIn("女（保存值：male）", question)
        self.assertIn("选项名称=数字编码", question)
        for internal in ("JSON", "label/value", '"label"', '"value"', "option.value", "对象数组"):
            self.assertNotIn(internal, question)

    async def test_explicit_option_labels_use_numeric_values_for_all_choice_fields(self):
        cases = (
            ("SelectSingle", "性别", [], True),
            ("SelectSingle", "称谓", [], False),
            ("CheckboxGroup", "性别", [], False),
            ("SelectSingle", "性别", [{"label": "男", "value": "male"}, {"label": "女", "value": "male"}], False),
        )
        for component, label, options, binary_allowed in cases:
            with self.subTest(component=component, label=label, options=options):
                ir = fields_ir(component, options)
                ir["plan_items"][2]["slots"]["label"] = label
                context = self.context(ir, {"kind": "text", "text": "男、女"},
                                       {"kind": "text", "text": "男=male\n女=female"})
                result = await self.finish(context)
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
                actual = result["output"]["form_proposal"]["actions"][1]["payload"]["props"]["options"]
                expected = [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}]
                self.assertEqual(actual, expected)
                self.assertEqual(context.clarification.request.await_count, 1)

        ir = {"plan_items": [
            {"capability": "proposal.begin", "slots": {"summary": "修改选项", "mode": "append", "result_kind": "form_actions"}},
            {"capability": "form.update_component", "slots": {"payload": {
                "nodeId": "draft-choice", "changes": {"label": "性别", "options": []}}}},
        ]}
        context = self.context(ir, {"kind": "text", "text": "男、女"},
                               {"kind": "text", "text": "男=male\n女=female"}, host=host_context().context)
        result = await self.finish(context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
        self.assertEqual(context.clarification.request.await_count, 1)

    async def test_host_change_during_answer_cannot_deliver_a_confirmation(self):
        context = self.context(fields_ir())
        prepared = await self.agent.prepare_form_requirement(context)
        context.inputs = prepared["output"]
        async def answer(**kwargs):
            context.context["target"]["revision"] = "changed-while-waiting"
            return {"kind": "text", "text": "未说明=unspecified"}
        context.clarification.request.side_effect = answer
        result = await self.agent.collect_guidance(context)
        self.assertEqual(result["status"], "failed")
        context.event_publisher.assert_not_awaited()

    def test_capability_failure_is_unsupported_not_a_business_question(self):
        host = deepcopy(blank_context())
        host["capabilities"]["components"]["SelectSingle"]["writableProps"].remove("options")
        result = compile_items(fields_ir()["plan_items"], SimpleNamespace(context=host))
        self.assertEqual(result["status"], "unsupported")
        self.assertNotIn("formCompletion", result)
        assert_non_executable(self, result)
