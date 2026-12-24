"""Counter intents through the registered workflow and real property compiler."""
from copy import deepcopy
import unittest

from test_capability_profile import change, compile_proposal, host, policy, property_ir, restrict
from workflow_fixtures import WorkflowTestCase, fragment, item, plan, workflow


class CounterCompilerTests(unittest.TestCase):
    def test_storage_leaves_and_boolean_threshold_never_become_executable_actions(self):
        for component in ("Input", "Input.TextArea"):
            context = host()
            context["currentSchema"]["fields"][0]["componentName"] = component
            context["nodePolicies"]["existing"] = policy(component)
            for prop, value, code in (("showLimitHint", True, "UNSUPPORTED_PROPERTY"),
                                      ("textMaxLength", 200, "UNSUPPORTED_PROPERTY"),
                                      ("textLengthLimit", True, "INVALID_VALUE")):
                with self.subTest(component=component, property=prop):
                    proposed = compile_proposal(context, property_ir(change(prop, value)))
                    self.assertEqual(proposed["status"], "unsupported", proposed)
                    self.assertEqual(proposed["diagnostics"][0]["code"], code)
                    self.assertNotIn("actions", proposed)
            valid = compile_proposal(context, property_ir(change("textLengthLimit", 200)))
            self.assertEqual(valid["status"], "ready", valid)
            self.assertEqual(valid["actions"][0]["payload"]["value"], 200)


class CounterWorkflowTests(WorkflowTestCase):
    def context(self, component="Input", **props):
        context = host()
        context["currentSchema"]["fields"][0].update(componentName=component, props={
            "label": "说明", "name": "description_field", "sourceFieldId": "stored-field", **props})
        context["nodePolicies"]["existing"] = policy(component)
        return context

    def counter_plan(self, component="Input", **extra):
        return plan(item("property_changes", "说明", component, "existing", ["showLimitHint"],
            confirmed=[{"property": "showLimitHint", "value": True}],
            configuration_complete=True, **extra))

    def ready_counter(self, result, run, maximum):
        self.assertEqual(result["status"], "completed", result)
        proposed = result["output"]["form_proposal"]
        self.assertEqual(proposed["status"], "ready", proposed)
        counters = [action for action in proposed["actions"]
                    if action["payload"].get("property") == "textLengthLimit"]
        self.assertEqual(len(counters), 1, proposed)
        self.assertEqual(counters[0]["payload"]["nodeId"], "existing")
        self.assertEqual(counters[0]["payload"]["value"], maximum)
        self.assertIs(type(counters[0]["payload"]["value"]), int)
        self.assertEqual(len(run.delivered), 1)
        self.assertNotIn("showLimitHint", [action["payload"].get("property") for action in proposed["actions"]])
        return proposed

    async def test_enabling_counter_reuses_explicit_valid_snapshot_limit(self):
        context = self.context(textMaxLength=500, showLimitHint=False)
        original = deepcopy(context)
        run = self.runner(self.counter_plan(), [], context=context)
        result = await self.finish(run)
        self.ready_counter(result, run, 500)
        self.assertEqual(len(run.calls), 1)
        run.step.clarification.request.assert_not_awaited()
        self.assertEqual(run.step.context, original)

    async def test_missing_limit_asks_default_before_constructing_composite_action(self):
        run = self.runner(self.counter_plan(), [], context=self.context(), answers=[{
            "kind": "selected", "selected_option_id": "component_01:counter-limit:o0"}])
        result = await self.finish(run)
        self.ready_counter(result, run, 200)
        self.assertEqual(len(run.calls), 1)
        run.step.clarification.request.assert_awaited_once()
        question = run.step.clarification.request.call_args.kwargs
        self.assertIn("限制输入长度", question["question"])
        self.assertEqual([option["label"] for option in question["options"]],
                         ["使用默认200字", "自定义上限"])

    async def test_custom_limit_is_validated_without_reasking_other_configuration(self):
        context = self.context("Input.TextArea")
        run = self.runner(self.counter_plan("Input.TextArea"), [], context=context, answers=[
            {"kind": "selected", "selected_option_id": "component_01:counter-limit:custom"},
            {"kind": "text", "text": "0"}, {"kind": "text", "text": "350"}])
        result = await self.finish(run)
        self.ready_counter(result, run, 350)
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(run.step.clarification.request.await_count, 3)
        self.assertTrue(all("JSON" not in call.kwargs["question"]
                            for call in run.step.clarification.request.call_args_list))

    async def test_explicit_limit_overrides_snapshot_and_disable_uses_clear(self):
        for confirmed, expected in (([{"property": "showLimitHint", "value": True},
                                     {"property": "textMaxLength", "value": 100}], 100),
                                    ([{"property": "showLimitHint", "value": False}], None)):
            with self.subTest(confirmed=confirmed):
                work = item("property_changes", "说明", "Input", "existing", ["showLimitHint"],
                    confirmed=confirmed, configuration_complete=True)
                run = self.runner(plan(work), [], context=self.context(textMaxLength=500))
                result = await self.finish(run)
                if expected:
                    self.ready_counter(result, run, expected)
                else:
                    self.assertEqual(result["status"], "completed", result)
                    proposed = result["output"]["form_proposal"]
                    self.assertEqual(proposed["status"], "ready", proposed)
                    self.assertEqual(proposed["actions"][0]["payload"]["operation"], "clear")
                    self.assertNotIn("value", proposed["actions"][0]["payload"])
                run.step.clarification.request.assert_not_awaited()

    async def test_missing_business_property_gets_one_targeted_repair_and_preserves_supplied_values(self):
        values = {"descriptionDisplay": "text", "placeholder": "请输入说明",
                  "defaultValue": {"mode": "custom", "value": "说明"}, "textLengthLimit": 500}
        work = item("property_changes", "说明", "Input", "existing", list(values))
        first = {"plan_items": [{"capability": "form.property.change", "slots": {
            "node_id": "existing", "property": prop, "operation": "set", "value": values[prop]}}
            for prop in list(values)[:-1]]}

        def repair(kwargs):
            correction = kwargs["input_data"]["fragment_repair"]
            self.assertEqual(correction["missingProperties"], ["textLengthLimit"])
            self.assertNotIn("请输入说明", str(correction))
            return fragment("form.property.change", node_id="existing", property="textLengthLimit",
                            operation="set", value=500)

        run = self.runner(plan(work), [first, repair], context=self.context())
        result = await self.finish(run)
        proposed = self.ready_counter(result, run, 500)
        self.assertEqual(len(proposed["actions"]), 4)
        self.assertEqual(len(run.calls), 3)
        run.step.clarification.request.assert_not_awaited()

    async def test_original_four_property_plan_restores_resolved_counter_as_one_batch(self):
        values = {"descriptionDisplay": "text", "placeholder": "请输入说明",
                  "defaultValue": {"mode": "custom", "value": "说明"}}
        work = item("property_changes", "说明", "Input", "existing", [*values, "showLimitHint"],
                    confirmed=[{"property": "showLimitHint", "value": True}])
        first = {"plan_items": [{"capability": "form.property.change", "slots": {
            "node_id": "existing", "property": prop, "operation": "set", "value": value}}
            for prop, value in values.items()]}
        run = self.runner(plan(work), [first], context=self.context(textMaxLength=500))
        result = await self.finish(run)
        proposed = self.ready_counter(result, run, 500)
        self.assertEqual(len(proposed["actions"]), 4)
        self.assertEqual(run.calls[1]["input_data"]["component_work"]["properties"],
                         [*values, "textLengthLimit"])
        index = next(entry for entry in run.calls[0]["input_data"]["host_index"]["components"]
                     if entry["componentName"] == "Input")["propertyIndex"]
        self.assertNotIn("showLimitHint", index)
        self.assertNotIn("textMaxLength", index)
        self.assertEqual(len(run.calls), 2)

    async def test_second_omission_stops_without_delivering_partial_proposal(self):
        work = item("property_changes", "说明", "Input", "existing", ["label", "placeholder"])
        response = fragment("form.property.change", node_id="existing", property="label",
                            operation="set", value="字段说明")
        run = self.runner(plan(work), [response, response], context=self.context())
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "component_fragment_scope_mismatch")
        self.assertTrue(result["abort_run"])
        self.assertEqual(result["diagnostics"][0]["missingProperties"], ["placeholder"])
        self.assertEqual(len(run.calls), 3)
        self.assertFalse(run.delivered)

    async def test_targeted_repair_does_not_repeat_completed_component(self):
        context = self.context()
        context["currentSchema"]["fields"].append({"id": "second", "componentName": "Input",
            "props": {"label": "备注", "name": "remark", "sourceFieldId": "stored-remark"}})
        context["nodePolicies"]["second"] = policy("Input")
        work_plan = plan(
            item("property_changes", "说明", "Input", "existing", ["label"],
                 confirmed=[{"property": "label", "value": "申请说明"}], configuration_complete=True),
            item("property_changes", "备注", "Input", "second", ["label", "placeholder"]))
        first = fragment("form.property.change", node_id="second", property="label",
                         operation="set", value="其他说明")
        repaired = fragment("form.property.change", node_id="second", property="placeholder",
                            operation="set", value="请输入其他说明")
        run = self.runner(work_plan, [first, repaired], context=context)
        result = await self.finish(run)
        proposed = result["output"]["form_proposal"]
        self.assertEqual(proposed["status"], "ready", proposed)
        self.assertEqual([(action["payload"]["nodeId"], action["payload"]["property"])
                          for action in proposed["actions"]],
                         [("existing", "label"), ("second", "label"), ("second", "placeholder")])
        self.assertEqual(len(run.calls), 3)
        self.assertTrue(all(call["input_data"]["component_work"]["node_id"] == "second"
                            for call in run.calls[1:]))
        self.assertEqual(len(run.delivered), 1)

    async def test_repair_cannot_change_already_valid_property_values(self):
        work = item("property_changes", "说明", "Input", "existing", ["label", "placeholder"])
        first = fragment("form.property.change", node_id="existing", property="label",
                         operation="set", value="字段说明")
        second = {"plan_items": [
            {"capability": "form.property.change", "slots": {"node_id": "existing",
             "property": "label", "operation": "set", "value": "擅自覆盖标题"}},
            {"capability": "form.property.change", "slots": {"node_id": "existing",
             "property": "placeholder", "operation": "set", "value": "请输入"}}]}
        run = self.runner(plan(work), [first, second], context=self.context())
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("不能改写", result["summary"])
        self.assertFalse(run.delivered)

    async def test_successful_native_repair_is_not_retried_for_a_stale_missing_diagnostic(self):
        work = item("property_changes", "说明", "Input", "existing", ["label", "placeholder"])
        response = {"plan_items": [change("label", "字段说明"), change("placeholder", "请输入")]}
        run = self.runner(plan(work), [response], context=self.context())
        generate = run.step.native_capability.generate.side_effect

        async def native_result(**kwargs):
            result = await generate(**kwargs)
            if "component_work" in kwargs.get("input_data", {}) and result["status"] == "completed":
                result["diagnostics"] = [{"code": "FORM_COMPONENT_FRAGMENT_MISSING",
                    "missingProperties": ["placeholder"], "unknownPropertyCount": 0}]
            return result

        run.step.native_capability.generate.side_effect = native_result
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(len(run.delivered), 1)

    async def test_repair_rejects_duplicate_preserved_properties_instead_of_discarding_them(self):
        work = item("property_changes", "说明", "Input", "existing", ["label", "placeholder"])
        first = change("label", "字段说明")
        second = {"plan_items": [change("label", "冲突标题"), deepcopy(first),
                                 change("placeholder", "请输入")]}
        run = self.runner(plan(work), [{"plan_items": [first]}, second], context=self.context())
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertFalse(run.delivered)
        self.assertEqual(len(run.calls), 3)

    async def test_boolean_composite_intent_and_invalid_snapshot_require_real_answer(self):
        for stored in (None, True, 0, -1, "500", 1.5):
            with self.subTest(stored=stored):
                work = item("property_changes", "说明", "Input", "existing", ["textLengthLimit"],
                    confirmed=[{"property": "textLengthLimit", "value": True}], configuration_complete=True)
                run = self.runner(plan(work), [], context=self.context(textMaxLength=stored),
                                  answers=[{"kind": "text", "text": "180"}])
                result = await self.finish(run)
                self.ready_counter(result, run, 180)
                run.step.clarification.request.assert_awaited_once()

    async def test_invalid_explicit_limit_is_not_dropped_or_replaced_with_default(self):
        for maximum in (None, "200", 0, -1, 1.5, {}):
            with self.subTest(maximum=maximum):
                work = item("property_changes", "说明", "Input", "existing", ["textLengthLimit"],
                    confirmed=[{"property": "textLengthLimit", "value": maximum}], configuration_complete=True)
                run = self.runner(plan(work), [], context=self.context(textMaxLength=500))
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                self.assertFalse(run.delivered)
                self.assertEqual(len(run.calls), 1)
                run.step.clarification.request.assert_not_awaited()

    async def test_target_resolution_preserves_counter_intent_and_real_limit(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                work = item("property_changes", "说明", "Input", None, ["showLimitHint"],
                    confirmed=[{"property": "showLimitHint", "value": enabled}], configuration_complete=True)
                run = self.runner(plan(work), [], context=self.context(textMaxLength=500))
                result = await self.finish(run)
                if enabled:
                    self.ready_counter(result, run, 500)
                else:
                    proposed = result["output"]["form_proposal"]
                    self.assertEqual(proposed["status"], "ready", proposed)
                    self.assertEqual(proposed["actions"][0]["payload"]["nodeId"], "existing")
                    self.assertEqual(proposed["actions"][0]["payload"]["operation"], "clear")
                self.assertEqual(len(run.calls), 1)
                run.step.clarification.request.assert_not_awaited()

    async def test_custom_limit_native_wait_resumes_without_replanning_or_reasking_choice(self):
        class Waiting(Exception):
            pass

        run = self.runner(self.counter_plan(), [], context=self.context())
        await self.run_step(run, workflow.WORK_PLAN_STEP)
        initial = deepcopy(run.step.inputs)
        questions = []

        async def wait(**kwargs):
            questions.append(deepcopy(kwargs))
            if len(questions) == 1:
                return {"kind": "selected", "selected_option_id": "component_01:counter-limit:custom"}
            raise Waiting()

        run.step.clarification.request.side_effect = wait
        with self.assertRaises(Waiting):
            await self.run_step(run, workflow.PROCESS_STEP)
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(len(questions), 2)
        run.step.inputs = initial
        run.step.resume_metadata = {"clarification_key": questions[-1]["key"],
                                    "clarification_answer": {"kind": "text", "text": "320"}}

        async def answer(**kwargs):
            self.assertEqual(kwargs, questions[-1])
            return run.step.resume_metadata["clarification_answer"]

        run.step.clarification.request.side_effect = answer
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
        self.ready_counter(result, run, 320)
        self.assertEqual(len(run.calls), 1)

    async def test_counter_cancel_or_pause_never_delivers_partial_actions(self):
        for answer, expected in (({"kind": "cancelled"}, "no_change"),
                                 ({"kind": "selected", "selected_option_id": "workflow:pause"}, "needs_clarification")):
            with self.subTest(expected=expected):
                run = self.runner(self.counter_plan(), [], context=self.context(), answers=[answer])
                result = await self.finish(run)
                proposed = result["output"]["form_proposal"]
                self.assertEqual(proposed["status"], expected, proposed)
                self.assertNotIn("actions", proposed)
                self.assertEqual(len(run.calls), 1)
                run.step.clarification.request.assert_awaited_once()

    async def test_default_counter_does_not_rewrite_overlong_existing_default_text(self):
        context = self.context(defaultValueConfig="custom", defaultValue="字" * 201)
        original = deepcopy(context)
        run = self.runner(self.counter_plan(), [], context=context, answers=[{
            "kind": "selected", "selected_option_id": "component_01:counter-limit:o0"}])
        result = await self.finish(run)
        proposed = result["output"]["form_proposal"]
        self.assertEqual(proposed["status"], "unsupported", proposed)
        self.assertEqual(proposed["diagnostics"][0]["code"], "INVALID_DEFAULT_RANGE")
        self.assertNotIn("actions", proposed)
        self.assertEqual(run.step.context, original)

    async def test_counter_cannot_bypass_missing_semantic_authorization(self):
        context = restrict(self.context(), {"components": {"Input": {"properties": {"textLengthLimit": None}}}})
        run = self.runner(self.counter_plan(), [], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposed = result["output"]["form_proposal"]
        self.assertEqual(proposed["status"], "unsupported", proposed)
        self.assertNotIn("actions", proposed)
        self.assertEqual(len(run.calls), 1)
        run.step.clarification.request.assert_not_awaited()

    async def test_locked_counter_is_rejected_before_business_question_or_generation(self):
        context = self.context()
        context["nodePolicies"]["existing"]["lockedProperties"] = ["textLengthLimit"]
        run = self.runner(self.counter_plan(), [], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposed = result["output"]["form_proposal"]
        self.assertEqual(proposed["status"], "unsupported", proposed)
        self.assertNotIn("actions", proposed)
        self.assertEqual(len(run.calls), 1)
        run.step.clarification.request.assert_not_awaited()
