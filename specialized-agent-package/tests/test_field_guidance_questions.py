"""User-facing clarification must remain readable and preserve compiler boundaries."""

from copy import deepcopy
import json
import unittest

import test_field_guidance as fixtures
from test_field_guidance import answer_inline, choose, field_ir, guidance, named_field_ir, slots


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

    async def test_custom_title_and_type_submit_in_the_first_replayable_group(self):
        context = self.context(self.full_semantics())
        async def answer(**kw):
            self.assertTrue(kw["key"].endswith(":inline"))
            self.assertEqual(len(kw["questions"]), 1)
            question = kw["questions"][0]
            self.assertEqual((question["options_mode"], question["selection_mode"]), ("tree", "single"))
            self.assertTrue(question["allow_free_text"])
            return answer_inline(kw["questions"])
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
        self.assertEqual(len(calls), 1)
        self.assert_business_questions(context)

    async def test_titles_remain_short_for_multiple_fields_and_long_field_names(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        draft["fields"][0]["label"] = "需要收集的非常详细的紧急联系人姓名"
        draft["groups"] = [{"field": 0, "slot": slot, "reason": "待确认", "options": []}
                           for slot in ("control", "validation", "data_source", "properties")]
        context = self.context(ir)
        frozen = context.inputs["proposal"]["fieldGuidance"]
        questions, _ = slots._questions(frozen, frozen["fields"], set(), 1, 0, [])
        self.assertEqual(context.inputs["proposal"]["question"], "选择字段")
        for question, group in zip(questions, frozen["groups"]):
            if group["slot"] == "control":
                self.assertEqual(question["question"], draft["fields"][0]["label"] + "用什么类型？")
            else:
                self.assertLessEqual(len(question["question"]), 16)
            self.assertNotIn("\n", question["question"])
            self.assertNotIn("目前建议", question["question"])

    async def test_named_fields_ask_types_by_name_and_preserve_field_order(self):
        ir = named_field_ir()
        context = self.context()
        context.context["capabilities"]["components"].update({
            component: {"create": {"writableProps": ["name", "label"]}}
            for component in ("Input.TextArea", "NumberPicker")})
        context.inputs["proposal"] = fixtures.compile_items([ir], context)
        self.assertEqual(context.inputs["proposal"]["question"], "选择字段类型")
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        request = context.clarification.request_group.await_args.kwargs
        self.assertTrue(request["key"].endswith(":v1:types"))
        labels = ["采购事项", "采购物品", "数量", "预算金额", "申请说明"]
        self.assertEqual([q["question"] for q in request["questions"]], [label + "用什么类型？" for label in labels])
        self.assertTrue(all("children" not in q["options"][-1] for q in request["questions"]))
        selected = result["output"]["fieldSelection"]["fields"]
        proposal = slots.compile_draft(context.inputs["proposal"]["fieldGuidance"], selected, context)
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]], labels)
        self.assertEqual([a["payload"]["props"]["name"] for a in proposal["actions"]],
                         [field["name"] for field in ir["slots"]["field_draft"]["fields"]])
        self.assertEqual([a["payload"]["target"]["index"] for a in proposal["actions"]], [1, 2, 3, 4, 5])
        context.clarification.request_group.assert_awaited_once()
        self.assert_business_questions(context)

    async def test_mixed_group_names_known_fields_without_naming_ambiguous_fields(self):
        ir = field_ir()
        draft = ir["slots"]["field_draft"]
        draft["fields"][0]["label"] = "采购事项"
        draft["groups"] = [
            {"field": 0, "slot": "control", "reason": "类型待选", "options": [
                {"label": "单行文本", "patch": {"component_name": "Input"}}]},
            {"field": 1, "slot": "semantics", "reason": "名称待定", "options": [
                {"label": "备注", "patch": {"label": "备注"}}]},
        ]
        context = self.context(ir)
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        request = context.clarification.request_group.await_args.kwargs
        self.assertTrue(request["key"].endswith(":inline"))
        self.assertEqual([q["question"] for q in request["questions"]],
                         ["采购事项用什么类型？", "第2个字段选什么？"])
        self.assertEqual(context.inputs["proposal"]["question"], "选择字段")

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
        catalog["Input.TextArea"]["create"] = {"writableProps": ["label"]}
        context.context["capabilities"]["components"] = catalog
        context.inputs["proposal"] = fixtures.compile_items([self.full_semantics()], context)
        async def answer(**kw):
            types = kw["questions"][0]["options"][-1]["children"]
            self.assertEqual({option["label"] for option in types},
                             {"单行文本", "单选框", "下拉单选", "复选框", "附件", "人员选择"})
            self.assertEqual(len({option["id"] for option in types}), len(types))
            return answer_inline(kw["questions"], "审批人", "PersonSelect")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"]["fieldSelection"]["fields"][0]["component_name"], "PersonSelect")
        context.clarification.request_group.assert_awaited_once()
        self.assert_business_questions(context)

    async def test_multiple_custom_fields_compile_from_their_own_title_and_type(self):
        ir = self.full_semantics()
        draft = ir["slots"]["field_draft"]
        draft["fields"].append({"label": "备注", "name": "memo", "client_ref": "memo", "component_name": "Input"})
        draft["groups"].append({"field": 1, "slot": "semantics", "reason": "字段待确认", "options": []})
        context = self.context(ir)
        async def answer(**kw):
            if kw["key"].endswith(":inline"):
                self.assertEqual(len(kw["questions"]), 2)
                first = answer_inline(kw["questions"][:1], "邮箱", "Input")
                second = answer_inline(kw["questions"][1:], "人员类别", "SelectSingle")
                first["answers"].update(second["answers"])
                return first
            if ":custom:options:" in kw["key"]:
                return {"kind": "group", "answers": {q["id"]: {
                    "kind": "text", "text": "员工=staff\n访客=guest"} for q in kw["questions"]}}
            self.fail("不应再提问字段标题和字段类型")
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
        self.assertEqual(context.clarification.request_group.await_count, 2)
        self.assert_business_questions(context)

    async def test_inline_custom_requires_complete_answers_and_a_frozen_type(self):
        for invalid in ("missing-answer", "missing-title", "stale-type", "wrong-schema", "extra-prop", "malformed"):
            with self.subTest(invalid=invalid):
                context = self.context(self.full_semantics())
                async def answer(**kw):
                    result = answer_inline(kw["questions"])
                    question_id = kw["questions"][0]["id"]
                    item = result["answers"][question_id]
                    value = json.loads(item["text"])
                    if invalid == "missing-answer":
                        result["answers"].pop(question_id)
                    elif invalid == "missing-title":
                        value.pop("title")
                    elif invalid == "stale-type":
                        value["typeOptionId"] = "old:component:Input"
                    elif invalid == "wrong-schema":
                        value["schema"] = "other"
                    elif invalid == "extra-prop":
                        value["required"] = True
                    else:
                        item["text"] = "{"
                        return result
                    item["text"] = json.dumps(value)
                    return result
                context.clarification.request_group.side_effect = answer
                result = await guidance.collect_guidance(context)
                self.assertEqual(result["status"], "failed")
                context.clarification.request.assert_not_awaited()

    async def test_inline_custom_reasks_only_an_ambiguous_title_and_preserves_type(self):
        context = self.context(self.full_semantics())
        context.context["capabilities"]["components"]["NumberPicker"] = {
            "create": {"writableProps": ["name", "label"]}}
        context.inputs["proposal"] = fixtures.compile_items([self.full_semantics()], context)
        async def answer(**kw):
            if kw["key"].endswith(":inline"):
                return answer_inline(kw["questions"], "随便", "NumberPicker")
            self.assertIn(":custom:value:", kw["key"])
            self.assertEqual(len(kw["questions"]), 1)
            return {"kind": "group", "answers": {
                q["id"]: {"kind": "text", "text": "金额"} for q in kw["questions"]}}
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        calls = context.clarification.request_group.await_args_list
        self.assertEqual(len(calls), 2)
        field = result["output"]["fieldSelection"]["fields"][0]
        self.assertEqual((field["label"], field["component_name"]), ("金额", "NumberPicker"))
        self.assert_business_questions(context)

    async def test_recommendation_and_custom_fields_share_one_submission(self):
        ir = self.full_semantics()
        draft = ir["slots"]["field_draft"]
        draft["fields"].append({"label": "备注", "name": "memo", "client_ref": "memo", "component_name": "Input"})
        draft["groups"].append({"field": 1, "slot": "semantics", "reason": "字段待确认", "options": []})
        context = self.context(ir)
        async def answer(**kw):
            questions = kw["questions"]
            result = choose(questions[:1])
            result["answers"].update(answer_inline(questions[1:])["answers"])
            return result
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        fields = result["output"]["fieldSelection"]["fields"]
        self.assertEqual([field["label"] for field in fields], ["联系人", "邮箱"])
        self.assertEqual([field["client_ref"] for field in fields], ["contact", "memo"])
        self.assertEqual(fields[0]["name"], "contact")
        self.assertRegex(fields[1]["name"], r"^yx_[a-z0-9]{4}$")
        context.clarification.request_group.assert_awaited_once()
        context.clarification.request.assert_not_awaited()

    async def test_inline_custom_rejects_branch_only_and_cross_question_type_ids(self):
        for invalid in ("branch-only", "type-only", "cross-question"):
            with self.subTest(invalid=invalid):
                context = self.context(self.full_semantics())
                async def answer(**kw):
                    questions = kw["questions"]
                    if invalid == "branch-only":
                        return choose(questions, "custom")
                    if invalid == "type-only":
                        return choose(questions, "custom:component:Input")
                    result = answer_inline(questions)
                    item = result["answers"][questions[0]["id"]]
                    value = json.loads(item["text"])
                    value["typeOptionId"] = value["typeOptionId"].replace(":g0:", ":g1:")
                    item["text"] = json.dumps(value)
                    return result
                context.clarification.request_group.side_effect = answer
                result = await guidance.collect_guidance(context)
                self.assertEqual(result["status"], "failed", result)
                context.clarification.request.assert_not_awaited()

    async def test_custom_choice_collects_real_options_as_business_text(self):
        context = self.context(self.full_semantics())
        async def answer(**kw):
            if kw["key"].endswith(":inline"):
                return answer_inline(kw["questions"], "人员类别", "SelectSingle")
            if ":custom:options:" in kw["key"]:
                return {"kind": "group", "answers": {q["id"]: {
                    "kind": "text", "text": "工作人员=staff\n访客=guest"} for q in kw["questions"]}}
            self.fail("不应再提问字段标题和字段类型")
        context.clarification.request_group.side_effect = answer
        result = await guidance.collect_guidance(context)
        self.assertEqual(result["status"], "completed", result)
        fields = result["output"]["fieldSelection"]["fields"]
        self.assertEqual(fields[0]["component_name"], "SelectSingle")
        self.assertEqual(fields[0]["options"], [{"label": "工作人员", "value": "staff"}, {"label": "访客", "value": "guest"}])
        proposal = slots.compile_draft(context.inputs["proposal"]["fieldGuidance"], fields, context)
        self.assertEqual(proposal["status"], "ready")
        self.assertRegex(fields[0]["name"], r"^rylb_[a-z0-9]{4}$")
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["options"],
                         [{"label": "工作人员", "value": "1"}, {"label": "访客", "value": "2"}])
        context.clarification.request.assert_not_awaited()
        self.assertEqual(context.clarification.request_group.await_count, 2)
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
            {"kind": "cancelled"} if ":custom:options:" in kw["key"] else
            answer_inline(kw["questions"], "类别", "SelectSingle"))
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
            context.context["target"]["revision"] = "changed"
            return answer_inline(kw["questions"])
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
