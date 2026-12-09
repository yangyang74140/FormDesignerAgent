"""Conversion answers remain bound to the complete snapshot and the entire batch."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from compiler_package import load_compiler_module
from test_capability_profile import host, policy, raw_ir, restrict, compile_proposal

guidance = load_compiler_module("guidance")


def conversion_context(component="Input"):
    context = host()
    node = context["currentSchema"]["fields"][0]
    node["componentName"] = component
    node["props"] = {"label": "申请说明", "name": "application_note"}
    context["nodePolicies"]["existing"] = {**policy(component), "canConvert": True, "bindingState": "temporary"}
    return context


def conversion_ir(component="Input.TextArea", props=None):
    return raw_ir("form.convert_component", {"nodeId": "existing", "componentName": component,
                                            "props": props or {}})


class ConversionGuidanceTests(unittest.IsolatedAsyncioTestCase):
    async def finish(self, host_context, ir, *answers):
        context = SimpleNamespace(context=host_context, inputs={
            "proposal": compile_proposal(host_context, ir), "original_input": "转换字段"},
            clarification=SimpleNamespace(request=AsyncMock(side_effect=list(answers))))
        before = deepcopy(context.inputs)
        result = await guidance.collect_guidance(context)
        self.assertEqual(context.inputs, before)
        self.assertEqual(result["status"], "completed", result)
        return result["output"]["proposal"], context

    async def test_text_conversion_migrates_shared_semantics_and_asks_rows(self):
        context = conversion_context()
        node = context["currentSchema"]["fields"][0]
        node["props"].update(extra="说明文字", extraType="text", size="large",
            enableCustomTitle=True, customTitle="补充说明", hideTitle=False, enableQuickCopy=True,
            access={"required": True, "editable": True, "visible": True, "forbidManualInput": False},
            showLimitHint=True, textMaxLength=80, defaultValueConfig="custom", defaultValue="已有默认内容")
        original = deepcopy(context)
        ir = conversion_ir()
        initial = compile_proposal(context, ir)
        self.assertEqual(initial["status"], "needs_clarification", initial)
        self.assertNotIn("actions", initial)
        self.assertIn("“申请说明”将转换为多行文本。", initial["question"])
        self.assertIn("输入框显示多少行", initial["question"])
        result, step = await self.finish(context, ir, {"kind": "selected", "selected_option_id": "conversion:1:rows:o1"})
        self.assertEqual(result["status"], "ready", result)
        props = result["actions"][0]["payload"]["props"]
        self.assertEqual(props["rows"], 4)
        self.assertEqual(props["description"], "说明文字")
        self.assertEqual(props["descriptionDisplay"], "text")
        self.assertEqual(props["defaultValue"], {"mode": "custom", "value": "已有默认内容"})
        self.assertEqual(props["textLengthLimit"], 80)
        self.assertTrue(props["required"])
        self.assertTrue(props["enableQuickCopy"])
        self.assertEqual(props["customTitle"], "补充说明")
        self.assertNotIn("name", props)
        self.assertEqual(context, original)
        self.assertEqual([item["label"] for item in step.clarification.request.await_args.kwargs["options"]],
                         ["3", "4", "6", "稍后手动更新", "暂停并保留草稿", "取消本次转换"])

    async def test_optional_rows_can_be_deferred_without_setting_a_default(self):
        context = conversion_context()
        result, _ = await self.finish(context, conversion_ir(), {"kind": "selected", "selected_option_id": "later"})
        self.assertEqual(result["status"], "ready", result)
        action = result["actions"][0]
        self.assertNotIn("rows", action["payload"]["props"])
        self.assertTrue(any("稍后手动更新：行数" in effect for effect in action["display"]["effects"]))
        self.assertNotIn("conversionGuidance", result)

    async def test_choice_pairs_always_confirm_and_preserve_real_options_and_defaults(self):
        for source, target, default in (
            ("Radio.Group", "SelectSingle", "a"), ("SelectSingle", "Radio.Group", "a"),
            ("CheckboxGroup", "SelectMulti", ["a", "b"]), ("SelectMulti", "CheckboxGroup", ["a", "b"]),
        ):
            with self.subTest(source=source, target=target):
                context = conversion_context(source)
                context["currentSchema"]["fields"][0]["props"].update(
                    options={"dataSource": [
                        {"primaryKey": "pk-a", "label": "选项甲", "value": "a", "activeKey": True, "disabled": False, "color": None},
                        {"primaryKey": "pk-b", "label": "选项乙", "value": "b", "activeKey": isinstance(default, list), "disabled": False, "color": None},
                    ], "isColor": False, "nextValueSeed": 9}, defaultValue=default)
                ir = conversion_ir(target)
                initial = compile_proposal(context, ir)
                self.assertEqual(initial["status"], "needs_clarification", initial)
                self.assertEqual(initial["conversionGuidance"]["pending"]["property"], "confirm")
                self.assertNotIn("actions", initial)
                result, step = await self.finish(context, ir, {"kind": "selected", "selected_option_id": "continue"})
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(len(result["actions"]), 1)
                props = result["actions"][0]["payload"]["props"]
                self.assertEqual(props["defaultValue"], ["9", "10"] if isinstance(default, list) else "9")
                self.assertEqual(props["options"], [{"label": "选项甲", "value": "9"}, {"label": "选项乙", "value": "10"}])
                self.assertFalse(step.clarification.request.await_args.kwargs["allow_free_text"])

    async def test_conversion_catalog_survives_mixed_compilation_and_confirmation(self):
        for kind in ("form_actions", "form_changes"):
            for with_addition in (False, True):
                with self.subTest(kind=kind, with_addition=with_addition):
                    context = conversion_context("CheckboxGroup")
                    context["currentSchema"]["fields"][0]["props"].update(
                        label="爱好", defaultValue=[], options=[
                            {"primaryKey": "sing", "label": "唱歌", "value": "唱歌"},
                            {"primaryKey": "dance", "label": "跳舞", "value": "跳舞"},
                        ])
                    before = deepcopy(context)
                    options = [{"label": value, "value": value} for value in ("唱歌", "跳舞", "运动")]
                    ir = conversion_ir("SelectMulti", {"options": options, "supportReverseSelect": True})
                    ir["plan_items"][0]["slots"]["result_kind"] = kind
                    if with_addition:
                        ir["plan_items"].append({"capability": "form.add_component", "slots": {"payload": {
                            "clientRef": "extra", "componentName": "Input",
                            "props": {"label": "备注", "name": "extra"}, "target": {"kind": "root"}}}})
                    initial = compile_proposal(context, ir)
                    self.assertEqual(initial["status"], "needs_clarification", initial)
                    self.assertNotIn("actions", initial)
                    result, _ = await self.finish(
                        context, ir, {"kind": "selected", "selected_option_id": "continue"})
                    self.assertEqual(result["status"], "ready", result)
                    catalog = load_compiler_module("proposal").normalize_host_context(context)["capabilities"]["catalogVersion"]
                    self.assertEqual(result.get("catalogVersion"), catalog)
                    self.assertEqual(result["actionVersion"], "form_change_actions.v1")
                    self.assertEqual(result["presentation"]["kind"], "shared.form-change-confirm")
                    self.assertEqual([action["action"] for action in result["actions"]],
                                     ["form.convert_component"] + (["form.add_component"] if with_addition else []))
                    props = result["actions"][0]["payload"]["props"]
                    self.assertEqual(props["options"], [
                        {"label": item["label"], "value": str(index)} for index, item in enumerate(options, 1)])
                    self.assertEqual(props["defaultValue"], [])
                    self.assertTrue(props["supportReverseSelect"])
                    self.assertEqual(context, before)

    async def test_missing_options_are_completed_then_conversion_is_confirmed(self):
        ir, context = conversion_ir("Radio.Group"), conversion_context()
        initial = compile_proposal(context, ir)
        self.assertNotIn("actions", initial)
        result, step = await self.finish(context, ir, {"kind": "text", "text": "同意、拒绝"},
                                       {"kind": "selected", "selected_option_id": "continue"})
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["props"]["options"],
                         [{"label": "同意", "value": "1"}, {"label": "拒绝", "value": "2"}])
        self.assertEqual(step.clarification.request.await_count, 2)
        for call in step.clarification.request.await_args_list[:1]:
            self.assertNotIn("later", [option["id"] for option in call.kwargs["options"]])

    async def test_cancel_pause_missing_sdk_stale_snapshot_and_replay(self):
        for answer, status in (({"kind": "cancelled"}, "no_change"),
                               ({"kind": "selected", "selected_option_id": "pause"}, "needs_clarification"),
                               ({"kind": "exhausted"}, "needs_clarification")):
            result, _ = await self.finish(conversion_context(), conversion_ir(), answer)
            self.assertEqual(result["status"], status)
            self.assertNotIn("actions", result)
            if status == "no_change":
                self.assertNotIn("conversionGuidance", result)
        context = conversion_context()
        step = SimpleNamespace(context=context, inputs={"proposal": compile_proposal(context, conversion_ir())})
        held = await guidance.collect_guidance(step)
        self.assertEqual(held["output"]["proposal"]["status"], "needs_clarification")
        step.clarification = SimpleNamespace(request=AsyncMock(return_value={"kind": "selected", "selected_option_id": "later"}))
        first = await guidance.collect_guidance(step)
        replay = await guidance.collect_guidance(step)
        self.assertEqual(first, replay)
        self.assertEqual(*step.clarification.request.await_args_list)
        step.context["target"]["revision"] = "r2"
        stale = await guidance.collect_guidance(step)
        self.assertEqual(stale["status"], "failed")
        self.assertEqual(stale["error_code"], "component_conversion_guidance_invalid")

    def test_explicit_values_win_and_permissions_cannot_be_deferred(self):
        context = conversion_context()
        context["currentSchema"]["fields"][0]["props"]["size"] = "large"
        result = compile_proposal(context, conversion_ir(props={"rows": 6, "size": "small"}))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["props"]["size"], "small")
        denied = restrict(context, {"components": {"Input.TextArea": {"properties": {"size": None}}}})
        result = compile_proposal(denied, conversion_ir(props={"rows": 6}))
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)
        for name in ("name", "数据库字段名称"):
            result = compile_proposal(conversion_context(), conversion_ir(props={name: "new_name"}))
            self.assertEqual(result["status"], "unsupported", result)
            self.assertEqual(result["diagnostics"][0]["code"], "FORBIDDEN_PROPERTY")
        context = conversion_context()
        context["currentSchema"]["fields"][0]["props"]["customTitle"] = "保留的标题"
        restrict(context, {"components": {"Input.TextArea": {"properties": {"enableCustomTitle": None}}}})
        result = compile_proposal(context, conversion_ir(props={"rows": 4}))
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("conversionGuidance", result)

    def test_model_sees_profile_conversion_contract_and_runtime_restrictions(self):
        model = load_compiler_module("model_context")
        scope = {"components": ["CheckboxGroup", "SelectMulti"], "properties": [], "node_ids": ["existing"]}
        for atomic in (True, False):
            with self.subTest(atomic=atomic):
                context = conversion_context("CheckboxGroup")
                context["currentSchema"]["fields"][0]["props"]["options"] = [
                    {"primaryKey": "a", "label": "唱歌", "value": "sing"}]
                if not atomic:
                    restrict(context, {"componentConversion": {"atomic": False}})
                before = deepcopy(context)
                view = model.model_host_context(context, scope)
                self.assertEqual(view["capabilities"]["componentConversion"],
                                 {"contractVersion": "component_replacement.v1", "atomic": atomic})
                self.assertTrue(view["nodePolicies"]["existing"]["canConvert"])
                result = compile_proposal(context, conversion_ir("SelectMulti"))
                if atomic:
                    self.assertEqual(result["status"], "needs_clarification", result)
                    self.assertEqual(result["conversionGuidance"]["pending"]["property"], "confirm")
                else:
                    self.assertEqual(result["status"], "unsupported", result)
                    self.assertEqual(result["diagnostics"][0]["code"], "CONVERSION_UNSUPPORTED")
                view["capabilities"]["componentConversion"]["atomic"] = not atomic
                self.assertEqual(context, before)

    async def test_invalid_rows_repeat_and_never_escape_target_constraints(self):
        result, step = await self.finish(conversion_context(), conversion_ir(),
                                       {"kind": "text", "text": "2"}, {"kind": "text", "text": "5"})
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["props"]["rows"], 5)
        self.assertEqual(step.clarification.request.await_count, 2)

    async def test_mixed_batch_is_kept_while_waiting_and_recompiled_as_a_whole(self):
        context, ir = conversion_context(), conversion_ir()
        ir["plan_items"].append({"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "extra", "componentName": "Input", "props": {"label": "附加字段", "name": "extra"},
            "target": {"kind": "root"}}}})
        initial = compile_proposal(context, ir)
        self.assertNotIn("actions", initial)
        result, _ = await self.finish(context, ir, {"kind": "selected", "selected_option_id": "later"})
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual([action["action"] for action in result["actions"]], ["form.convert_component", "form.add_component"])

    async def test_incompatible_shared_default_requires_answer_or_explicit_deferral(self):
        for answer, expected in (({"kind": "text", "text": "a"}, "1"),
                                 ({"kind": "selected", "selected_option_id": "later"}, None)):
            with self.subTest(answer=answer):
                context = conversion_context("CheckboxGroup")
                context["currentSchema"]["fields"][0]["props"].update(
                    options=[{"primaryKey": "pk-a", "label": "甲", "value": "a"},
                             {"primaryKey": "pk-b", "label": "乙", "value": "b"}],
                    defaultValue=["a", "b"])
                initial = compile_proposal(context, conversion_ir("Radio.Group"))
                self.assertEqual(initial["conversionGuidance"]["pending"]["property"], "defaultValue")
                result, _ = await self.finish(context, conversion_ir("Radio.Group"), answer,
                                             {"kind": "selected", "selected_option_id": "continue"})
                self.assertEqual(result["status"], "ready", result)
                props = result["actions"][0]["payload"]["props"]
                if expected is None:
                    self.assertNotIn("defaultValue", props)
                else:
                    self.assertEqual(props["defaultValue"], expected)

    def test_inactive_equivalent_defaults_do_not_require_business_answers(self):
        context = conversion_context()
        context["currentSchema"]["fields"][0]["props"].update(
            enableCustomTitle=False, customTitle="", showLimitHint=False, textMaxLength=200,
            access={"required": False, "editable": False, "visible": False, "forbidManualInput": False})
        result = compile_proposal(context, conversion_ir(props={"rows": 4}))
        self.assertEqual(result["status"], "ready", result)
        props = result["actions"][0]["payload"]["props"]
        self.assertFalse(props["enableCustomTitle"])
        self.assertFalse(props["required"])
        self.assertFalse(props["edit"])
        self.assertFalse(props["display"])
        self.assertNotIn("customTitle", props)
        self.assertNotIn("textLengthLimit", props)

    async def test_prerequisite_can_be_confirmed_or_explicitly_deferred_with_its_content(self):
        for answer in ({"kind": "text", "text": "开启"},
                       {"kind": "selected", "selected_option_id": "later"}):
            with self.subTest(answer=answer):
                context = conversion_context()
                context["currentSchema"]["fields"][0]["props"].update(
                    enableCustomTitle=False, customTitle="保留的自定义标题")
                ir = conversion_ir(props={"rows": 4})
                initial = compile_proposal(context, ir)
                self.assertEqual(initial["conversionGuidance"]["pending"]["property"], "enableCustomTitle")
                self.assertIn("保留自定义标题文字需要开启自定义标题", initial["question"])
                result, step = await self.finish(context, ir, answer)
                self.assertEqual(result["status"], "ready", result)
                props = result["actions"][0]["payload"]["props"]
                if answer["kind"] == "text":
                    self.assertTrue(props["enableCustomTitle"])
                    self.assertEqual(props["customTitle"], "保留的自定义标题")
                else:
                    self.assertNotIn("enableCustomTitle", props)
                    self.assertNotIn("customTitle", props)
                    option = next(option for option in step.clarification.request.await_args.kwargs["options"]
                                  if option["id"] == "later")
                    self.assertIn("自定义标题文字", option["description"])
                    self.assertTrue(any("自定义标题文字" in effect
                                        for effect in result["actions"][0]["display"]["effects"]))

    async def test_choice_defaults_stored_only_as_active_flags_are_preserved(self):
        for source, target, expected in (("Radio.Group", "SelectSingle", "1"),
                                         ("SelectMulti", "CheckboxGroup", ["1"])):
            with self.subTest(source=source):
                context = conversion_context(source)
                context["currentSchema"]["fields"][0]["props"]["options"] = [
                    {"primaryKey": "old-a", "label": "甲", "value": "a", "activeKey": True},
                    {"primaryKey": "old-b", "label": "乙", "value": "b", "activeKey": False}]
                result, _ = await self.finish(context, conversion_ir(target),
                                             {"kind": "selected", "selected_option_id": "continue"})
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["actions"][0]["payload"]["props"]["defaultValue"], expected)

    def test_unrepresentable_option_metadata_or_formula_defaults_are_not_dropped(self):
        for patch in ({"disabled": True}, {"color": "#112233"}, {"children": []},
                      {"unknown": {}}, {"parentValue": "parent"}):
            with self.subTest(patch=patch):
                context = conversion_context("Radio.Group")
                context["currentSchema"]["fields"][0]["props"]["options"] = [
                    {"primaryKey": "old-a", "label": "甲", "value": "a", **patch}]
                result = compile_proposal(context, conversion_ir("SelectSingle"))
                self.assertEqual(result["status"], "unsupported", result)
                self.assertEqual(result["diagnostics"][0]["code"], "CONVERSION_OPTION_METADATA_UNSUPPORTED")
                self.assertNotIn("actions", result)
        context = conversion_context("Radio.Group")
        context["currentSchema"]["fields"][0]["props"].update(
            options={"dataSource": [{"label": "甲", "value": "a"}], "remoteSource": {}},
            defaultValueConfig="formula")
        result = compile_proposal(context, conversion_ir("SelectSingle"))
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)

    async def test_each_conversion_is_confirmed_and_snapshot_changes_during_answer_abort(self):
        context, ir = conversion_context("Radio.Group"), conversion_ir("SelectSingle")
        first = context["currentSchema"]["fields"][0]
        first["props"]["options"] = [{"primaryKey": "old", "label": "甲", "value": "a"}]
        second = deepcopy(first)
        second.update(id="second")
        second["props"].update(label="第二字段", name="second_name")
        context["currentSchema"]["fields"].append(second)
        context["nodePolicies"]["second"] = deepcopy(context["nodePolicies"]["existing"])
        action = deepcopy(ir["plan_items"][1])
        action["slots"]["payload"]["nodeId"] = "second"
        ir["plan_items"].append(action)
        result, step = await self.finish(context, ir,
            {"kind": "selected", "selected_option_id": "continue"},
            {"kind": "selected", "selected_option_id": "continue"})
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(len(result["actions"]), 2)
        self.assertEqual(step.clarification.request.await_count, 2)
        self.assertIn("第二字段", step.clarification.request.await_args.kwargs["question"])

        async def change_snapshot(**kwargs):
            context["target"]["revision"] = "changed"
            return {"kind": "selected", "selected_option_id": "continue"}

        step.inputs = {"proposal": compile_proposal(context, ir)}
        step.clarification.request = AsyncMock(side_effect=change_snapshot)
        rejected = await guidance.collect_guidance(step)
        self.assertEqual(rejected["status"], "failed", rejected)
        self.assertEqual(rejected["error_code"], "component_conversion_guidance_invalid")


class ConversionEntryTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        from test_output_preview import OutputPreviewTests
        OutputPreviewTests.setUpClass.__func__(cls)

    def setUp(self):
        analyzer = patch.object(self.agent, "analyze_requirements", AsyncMock(return_value={
            "status": "completed", "output": {"requirement_scope": {
                "components": ["Input", "Input.TextArea"], "node_ids": ["existing"],
                "properties": [{"component_name": "Input.TextArea", "property": "rows"}]}}}))
        analyzer.start()
        self.addCleanup(analyzer.stop)

    def context(self, ir, *answers):
        context = SimpleNamespace(context=conversion_context(), inputs="把申请说明转换为多行文本",
            clarification=SimpleNamespace(request=AsyncMock(side_effect=list(answers))), event_publisher=AsyncMock())

        async def generate(**kwargs):
            self.assertEqual(kwargs["input_data"]["host_context"]["capabilities"]["componentConversion"],
                             {"contractVersion": "component_replacement.v1", "atomic": True})
            return kwargs["compiler"](ir, None)
        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        return context

    async def test_pipeline_waits_without_regeneration_and_only_publishes_final_proposal(self):
        context = self.context(conversion_ir(), {"kind": "selected", "selected_option_id": "later"})
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        self.assertEqual(prepared["output"]["proposal"]["clarificationKind"], "component_conversion")
        context.event_publisher.assert_not_awaited()
        context.inputs = prepared["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        context.inputs = (await self.agent.prepare_confirmed_requirement(context))["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertNotIn("rows", result["output"]["form_proposal"]["actions"][0]["payload"]["props"])
        context.native_capability.generate.assert_awaited_once()
        context.event_publisher.assert_awaited_once()
        context.clarification.request.assert_awaited_once()

    async def test_direct_and_post_answer_generation_both_collect_conversion_questions(self):
        for post_answer in (False, True):
            with self.subTest(post_answer=post_answer):
                context = self.context(conversion_ir(), {"kind": "text", "text": "6"})
                if post_answer:
                    context.inputs = {"original_input": context.inputs, "proposal": {"status": "needs_clarification"},
                                      "answer": {"question": "转换哪个字段？", "text": "申请说明"}}
                    prepared = await self.agent.prepare_confirmed_requirement(context)
                    self.assertEqual(prepared["status"], "completed", prepared)
                    self.assertTrue(prepared["output"]["completionPending"])
                    context.inputs = prepared["output"]
                    result = await self.agent.generate_confirmed_proposal(context)
                else:
                    result = await self.agent.generate_form_proposal(context)
                self.assertEqual(result["status"], "completed", result)
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
                self.assertEqual(result["output"]["form_proposal"]["actions"][0]["payload"]["props"]["rows"], 6)
                context.native_capability.generate.assert_awaited_once()
                context.clarification.request.assert_awaited_once()
                context.event_publisher.assert_awaited_once()
