"""User-facing clarification must remain readable and preserve compiler boundaries."""

from copy import deepcopy
import unittest

import test_field_guidance as fixtures
from test_field_guidance import choose, field_ir, guidance, slots


def answer_form(questions, title="邮箱", component="Input"):
    return {"kind": "group", "answers": {question["id"]: (
        {"kind": "text", "text": title} if question["id"].endswith(":title") else
        {"kind": "selected", "selected_option_id": next(
            option["id"] for option in question["options"] if option["id"].endswith(":component:" + component))})
        for question in questions}}


class FieldQuestionTests(unittest.IsolatedAsyncioTestCase):
    def context(self, ir=None):
        return fixtures.FieldGuidanceTests().context(ir)

    def assert_business_questions(self, context):
        for mock in (context.clarification.request_group, context.clarification.request):
            for call in mock.await_args_list:
                questions = call.kwargs.get("questions", [call.kwargs])
                for question in questions:
                    text = question["question"]
                    for internal in ("JSON", "client_ref", "component_name", '"label"', '"name"', "patch", "槽位", "整体复验"):
                        self.assertNotIn(internal, text)

    async def test_questions_hide_internal_prefill_and_reasons(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        ir["slots"]["question"] = '请填写 {"component_name":"Input"} JSON'
        draft["prefill"] = '预填字段 {"component_name":"Input"}'
        draft["groups"][0]["reason"] = '{"label":"联系人"} JSON'
        context = self.context(ir)
        self.assertNotIn("component_name", context.inputs["proposal"]["question"])
        self.assertNotIn("JSON", context.inputs["proposal"]["question"])
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        question = context.clarification.request_group.await_args.kwargs["questions"][0]["question"]
        self.assertEqual(context.inputs["proposal"]["question"], "选择字段")
        self.assertEqual(question, "第1个字段选什么？")
        review = context.clarification.request.await_args.kwargs["question"]
        self.assertIn("紧急联系人", review)
        self.assertIn("单行文本", review)
        self.assertIn("填写联系人姓名", review)
        self.assertIn("备注", review)
        self.assertIn("保留原要求", review)
        self.assertIn("确认应用", review)
        self.assert_business_questions(context)

    async def test_direct_business_text_answers_do_not_need_json(self):
        context = self.context()
        context.clarification.request_group.side_effect = lambda **kw: {"kind": "group", "answers": {
            q["id"]: {"kind": "text", "text": text} for q, text in zip(kw["questions"], ("家属联系人", "请输入家属姓名"))}}
        before = deepcopy(context.inputs)
        result = await guidance.collect_guidance(context)
        field = result["output"]["fieldSelection"]["fields"][0]
        self.assertEqual(field["label"], "家属联系人")
        self.assertEqual(field["placeholder"], "请输入家属姓名")
        self.assertEqual(field["name"], "contact")
        self.assertNotIn("required", field)
        self.assertEqual(context.inputs, before)
        context.clarification.request_group.assert_awaited_once()
        self.assert_business_questions(context)

    def full_semantics(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        draft["fields"] = draft["fields"][:1]
        draft["groups"] = [{"field": 0, "slot": "semantics", "reason": "字段名称和类型待确认", "options": [
            {"label": "联系人", "patch": {"label": "联系人", "name": "contact", "component_name": "Input"}}]}]
        return ir

    async def test_custom_title_and_type_share_one_replayable_form(self):
        context = self.context(self.full_semantics())
        async def answer(**kw):
            if ":custom:form:" in kw["key"]:
                self.assertEqual([q["question"] for q in kw["questions"]], ["字段标题", "字段类型"])
                self.assertEqual([q["allow_free_text"] for q in kw["questions"]], [True, False])
                self.assertEqual(kw["questions"][0]["options"], [])
                self.assertTrue(kw["questions"][1]["options"])
                return answer_form(kw["questions"])
            return choose(kw["questions"], "custom")
        context.clarification.request_group.side_effect = answer
        before = deepcopy(context.inputs)
        first = await guidance.collect_guidance(context)
        calls = [deepcopy(call.kwargs) for call in context.clarification.request_group.await_args_list]
        context.clarification.request_group.reset_mock()
        replay = await guidance.collect_guidance(context)
        self.assertEqual(first, replay)
        self.assertEqual([call.kwargs for call in context.clarification.request_group.await_args_list], calls)
        self.assertEqual(context.inputs, before)
        field = first["output"]["fieldSelection"]["fields"][0]
        self.assertEqual((field["label"], field["component_name"]), ("邮箱", "Input"))
        self.assertNotIn("required", field)
        self.assertEqual(len(calls), 2)
        self.assert_business_questions(context)

    async def test_titles_remain_short_for_multiple_fields_and_long_field_names(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        draft["fields"][0]["label"] = "需要收集的非常详细的紧急联系人姓名"
        draft["groups"] = [{"field": 0, "slot": slot, "reason": "待确认", "options": []}
                           for slot in ("control", "validation", "data_source", "properties")]
        context = self.context(ir)
        frozen = context.inputs["proposal"]["fieldGuidance"]
        questions, _ = slots._questions(frozen, frozen["fields"], set(), 1, 0)
        self.assertEqual(context.inputs["proposal"]["question"], "选择字段")
        for question in questions:
            self.assertLessEqual(len(question["question"]), 16)
            self.assertNotIn("\n", question["question"])
            self.assertNotIn("目前建议", question["question"])

    async def test_custom_type_choices_are_the_current_creation_catalog_intersection(self):
        from test_form_field_list import COMPONENT_CATALOG
        context = self.context(self.full_semantics())
        catalog = deepcopy(COMPONENT_CATALOG)
        catalog["Upload"] = {"writableProps": ["name", "label"]}
        catalog["PersonSelect"] = {"create": {"writableProps": ["name", "label"]}}
        catalog["DatePicker"]["devices"] = ["mobile"]
        catalog["TimePicker"]["create"] = {"devices": ["mobile"], "writableProps": ["name", "label"]}
        catalog["NumberPicker"]["writableProps"] = ["label"]
        catalog["Switch"]["supported"] = False
        catalog["SelectMulti"]["create"] = {"supported": False}
        catalog["Input.TextArea"]["properties"] = {"name": {"supported": False}}
        context.context["capabilities"]["components"] = catalog
        context.inputs["proposal"] = fixtures.compile_items([self.full_semantics()], context)
        async def answer(**kw):
            if ":custom:form:" in kw["key"]:
                types = kw["questions"][1]["options"]
                self.assertEqual({option["label"] for option in types},
                                 {"单行文本", "单选框", "下拉单选", "复选框", "附件", "人员选择"})
                self.assertEqual(len({option["id"] for option in types}), len(types))
                return answer_form(kw["questions"])
            return choose(kw["questions"], "custom")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        self.assert_business_questions(context)

    async def test_multiple_custom_fields_compile_from_their_own_title_and_type(self):
        ir = self.full_semantics()
        draft = ir["slots"]["field_draft"]
        draft["fields"].append({"label": "备注", "name": "memo", "client_ref": "memo", "component_name": "Input"})
        draft["groups"].append({"field": 1, "slot": "semantics", "reason": "字段待确认", "options": []})
        context = self.context(ir)
        async def answer(**kw):
            if ":custom:form:" in kw["key"]:
                self.assertEqual(len(kw["questions"]), 4)
                first = answer_form(kw["questions"][:2], "邮箱", "Input")
                second = answer_form(kw["questions"][2:], "人员类别", "SelectSingle")
                first["answers"].update(second["answers"])
                return first
            if ":custom:options:" in kw["key"]:
                return {"kind": "group", "answers": {q["id"]: {
                    "kind": "text", "text": "员工=staff\n访客=guest"} for q in kw["questions"]}}
            return choose(kw["questions"], "custom")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        fields = result["output"]["fieldSelection"]["fields"]
        proposal = slots.compile_draft(context.inputs["proposal"]["fieldGuidance"], fields, context)
        actions = proposal["actions"]
        self.assertEqual([action["payload"]["props"]["label"] for action in actions], ["邮箱", "人员类别"])
        self.assertEqual([action["payload"]["componentName"] for action in actions], ["Input", "SelectSingle"])
        self.assertEqual([action["payload"]["target"]["index"] for action in actions], [1, 2])
        self.assertNotIn("required", fields[0])
        self.assertEqual(fields[1]["options"], [{"label": "员工", "value": "staff"}, {"label": "访客", "value": "guest"}])
        self.assertEqual(len({action["payload"]["props"]["name"] for action in actions}), 2)
        self.assert_business_questions(context)

    async def test_custom_form_requires_all_answers_and_a_frozen_selected_type(self):
        for invalid in ("missing-title", "stale-type", "text-type"):
            with self.subTest(invalid=invalid):
                context = self.context(self.full_semantics())
                async def answer(**kw):
                    if ":custom:form:" not in kw["key"]:
                        return choose(kw["questions"], "custom")
                    result = answer_form(kw["questions"])
                    title, component = kw["questions"]
                    if invalid == "missing-title":
                        result["answers"].pop(title["id"])
                    elif invalid == "stale-type":
                        result["answers"][component["id"]]["selected_option_id"] = "old:component:Input"
                    else:
                        result["answers"][component["id"]] = {"kind": "text", "text": "单行文本"}
                    return result
                context.clarification.request_group.side_effect = answer
                result = await guidance.collect_guidance(context)
                self.assertEqual(result["status"], "failed")
                context.clarification.request.assert_not_awaited()

    async def test_custom_form_reasks_an_ambiguous_title_without_defaulting(self):
        context = self.context(self.full_semantics())
        async def answer(**kw):
            if ":custom:form:" in kw["key"]:
                return answer_form(kw["questions"], "随便" if kw["key"].endswith(":r1") else "邮箱")
            return choose(kw["questions"], "custom")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        calls = context.clarification.request_group.await_args_list
        self.assertEqual(len(calls), 3)
        self.assertNotEqual(calls[1].kwargs["key"], calls[2].kwargs["key"])
        self.assertIn("请填写明确名称", calls[2].kwargs["questions"][0]["question"])
        self.assert_business_questions(context)

    async def test_custom_choice_collects_real_options_as_business_text(self):
        context = self.context(self.full_semantics())
        async def answer(**kw):
            if ":custom:form:" in kw["key"]:
                return answer_form(kw["questions"], "人员类别", "SelectSingle")
            if ":custom:options:" in kw["key"]:
                return {"kind": "group", "answers": {q["id"]: {
                    "kind": "text", "text": "工作人员=staff\n访客=guest"} for q in kw["questions"]}}
            return choose(kw["questions"], "custom")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        fields = result["output"]["fieldSelection"]["fields"]
        self.assertEqual(fields[0]["component_name"], "SelectSingle")
        self.assertEqual(fields[0]["options"], [{"label": "工作人员", "value": "staff"}, {"label": "访客", "value": "guest"}])
        proposal = slots.compile_draft(context.inputs["proposal"]["fieldGuidance"], fields, context)
        self.assertEqual(proposal["status"], "ready")
        review = context.clarification.request.await_args.kwargs["question"]
        self.assertIn("工作人员（保存值：staff）", review)
        self.assert_business_questions(context)

    async def test_ambiguous_component_is_asked_again_without_guessing(self):
        context = self.context(self.full_semantics())
        async def answer(**kw):
            if ":custom:component:" in kw["key"]:
                text = "随便" if kw["key"].endswith(":r1") else "单行文本"
            else:
                text = "邮箱"
            return {"kind": "group", "answers": {q["id"]: {"kind": "text", "text": text} for q in kw["questions"]}}
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(context.clarification.request_group.await_count, 3)
        self.assertIn("明确", context.clarification.request_group.await_args.kwargs["questions"][0]["question"])
        self.assert_business_questions(context)

    async def test_cancel_during_custom_question_produces_no_actions(self):
        context = self.context(self.full_semantics())
        context.clarification.request_group.side_effect = lambda **kw: (
            {"kind": "cancelled"} if ":custom:" in kw["key"] else choose(kw["questions"], "custom"))
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["output"]["proposal"]["status"], "no_change")
        self.assertNotIn("fieldGuidance", result["output"]["proposal"])
        self.assertNotIn("actions", result["output"]["proposal"])
        context.clarification.request.assert_not_awaited()

    async def test_custom_component_removes_options_only_after_explicit_confirmation(self):
        ir = self.full_semantics()
        draft = ir["slots"]["field_draft"]
        draft["fields"][0].update(component_name="SelectSingle", options=[{"label": "员工", "value": "employee"}])
        draft["groups"] = [{"field": 0, "slot": "control", "reason": "类型待确认", "options": []}]
        for remove in (True, False):
            with self.subTest(remove=remove):
                context = self.context(ir)
                context.clarification.request_group.side_effect = lambda **kw: {
                    "kind": "group", "answers": {q["id"]: {"kind": "text", "text": "单行文本"} for q in kw["questions"]}}
                context.clarification.request.side_effect = lambda **kw: {"kind": "selected", "selected_option_id": (
                    kw["key"] + (":remove" if remove else ":keep")) if kw["key"].endswith(":remove-options") else kw["options"][0]["id"]}
                result = await guidance.collect_guidance(context)
                self.assertEqual(result["status"], "completed", result)
                field = result["output"]["fieldSelection"]["fields"][0]
                self.assertEqual(field["component_name"], "Input" if remove else "SelectSingle")
                self.assertEqual("options" in field, not remove)
                self.assertEqual(context.clarification.request.await_count, 2)
                self.assert_business_questions(context)

    async def test_custom_placeholder_can_be_cleared_without_internal_keys(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        draft["fields"][0]["placeholder"] = "请输入联系人姓名"
        draft["groups"] = [{"field": 0, "slot": "properties", "reason": "占位提示待确认", "options": []}]
        context = self.context(ir)
        context.clarification.request_group.side_effect = lambda **kw: {
            "kind": "group", "answers": {q["id"]: {"kind": "selected", "selected_option_id": (
                q["options"][0]["id"] if ":custom:" in kw["key"] else q["id"] + ":custom")} for q in kw["questions"]}}
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        fields = result["output"]["fieldSelection"]["fields"]
        self.assertNotIn("placeholder", fields[0])
        self.assertEqual(fields[1]["placeholder"], "保留原要求")
        self.assert_business_questions(context)

    async def test_cleared_placeholder_can_be_kept_when_changing_recommendations(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        draft["fields"][0]["placeholder"] = "请输入姓名"
        draft["groups"] = [{"field": 0, "slot": "properties", "reason": "提示待确认", "options": []}]
        context = self.context(ir)
        controls = iter(("regenerate", "confirm"))
        context.clarification.request.side_effect = lambda **kw: {"kind": "selected", "selected_option_id": (
            kw["key"].removesuffix(":review") + ":" + next(controls))}
        async def answer(**kw):
            if ":v1" in kw["key"]:
                return {"kind": "group", "answers": {q["id"]: {"kind": "text", "text": "清除占位提示"} for q in kw["questions"]}}
            return choose(kw["questions"], "keep")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        self.assertNotIn("placeholder", result["output"]["fieldSelection"]["fields"][0])
        self.assert_business_questions(context)

    async def test_custom_component_and_options_combine_across_independent_groups(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        draft["groups"] = [
            {"field": 0, "slot": "control", "reason": "组件待确认", "options": []},
            {"field": 0, "slot": "data_source", "reason": "选项待确认", "options": []},
        ]
        context = self.context(ir)
        context.clarification.request_group.side_effect = lambda **kw: {"kind": "group", "answers": {
            q["id"]: {"kind": "text", "text": value} for q, value in zip(kw["questions"], ("下拉单选", "员工=employee"))}}
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        field = result["output"]["fieldSelection"]["fields"][0]
        self.assertEqual(field["component_name"], "SelectSingle")
        self.assertEqual(field["options"], [{"label": "员工", "value": "employee"}])
        context.clarification.request_group.assert_awaited_once()
        self.assert_business_questions(context)

    async def test_host_change_during_custom_question_blocks_review(self):
        context = self.context(self.full_semantics())
        async def answer(**kw):
            if ":custom:form:" in kw["key"]:
                context.context["target"]["revision"] = "changed"
                return answer_form(kw["questions"])
            return choose(kw["questions"], "custom")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "failed")
        context.clarification.request.assert_not_awaited()

    async def test_custom_validation_does_not_accept_unsupported_rules(self):
        ir = field_ir()
        ir["slots"]["field_draft"]["groups"] = [{"field": 0, "slot": "validation", "reason": "是否必填待确认", "options": []}]
        for text, expected in (("非必填", "completed"), ("11位手机号校验", "failed")):
            with self.subTest(text=text):
                context = self.context(ir)
                context.clarification.request_group.side_effect = lambda **kw: {"kind": "group", "answers": {
                    q["id"]: {"kind": "text", "text": text} for q in kw["questions"]}}
                result = await guidance.collect_guidance(context)
                self.assertEqual(result["status"], expected, result)
                if expected == "completed":
                    self.assertIs(result["output"]["fieldSelection"]["fields"][0]["required"], False)
                else:
                    context.clarification.request.assert_not_awaited()
                self.assert_business_questions(context)
