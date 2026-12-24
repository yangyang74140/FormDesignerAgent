"""Default representations through the registered workflow and real host profile."""
from copy import deepcopy
import unittest

from compiler_package import load_compiler_module
from test_capability_profile import host, policy, restrict, saved_dropdown_context
from workflow_fixtures import WorkflowTestCase, creation, fragment, item, plan

components = load_compiler_module("components")
model = load_compiler_module("model_context")
proposal = load_compiler_module("proposal")


class ComponentDefaultTests(WorkflowTestCase):
    def context(self, component, **props):
        context = host()
        context["currentSchema"]["fields"][0].update(componentName=component, props={
            "label": "原字段", "name": "original_field", "sourceFieldId": "stored-field", **props})
        context["nodePolicies"]["existing"] = policy(component)
        return context

    async def run_default(self, component, planned, generated, *, direct=False, context=None):
        run = self.runner(plan(item("property_changes", "原字段", component, "existing", ["defaultValue"],
            confirmed=[{"property": "defaultValue", "value": deepcopy(planned)}],
            configuration_complete=direct)), [fragment("form.property.change", node_id="existing",
                property="defaultValue", operation="set", value=deepcopy(generated))],
            context=context or self.context(component))
        result = await self.finish(run)
        return result, run

    def ready_default(self, result, run, expected, *, clarified=False):
        self.assertEqual(result["status"], "completed", result)
        proposed = result["output"]["form_proposal"]
        self.assertEqual(proposed["status"], "ready", proposed)
        self.assertEqual(len(proposed["actions"]), 1, proposed)
        action = proposed["actions"][0]
        self.assertEqual(action["payload"]["nodeId"], "existing")
        self.assertEqual(action["payload"]["value"], expected)
        self.assertIs(type(action["payload"]["value"]), type(expected))
        self.assertEqual(len(run.delivered), 1)
        if clarified:
            run.step.clarification.request.assert_awaited()
        else:
            run.step.clarification.request.assert_not_awaited()
        return action

    async def test_saved_text_24_properties_normalize_before_freezing_same_original_target(self):
        values = {
            "label": "业务编码", "enableCustomTitle": True, "customTitle": "业务编码（属性测试）",
            "description": "用于登记业务编码，请填写字母和数字组成的内容。", "descriptionDisplay": "text",
            "placeholder": "请输入业务编码，例如 Test2026", "defaultValue": "Test2026", "allowClear": True,
            "textLengthLimit": 200, "enableQuickCopy": True, "enableLinkParser": True, "required": True,
            "requiredMessage": "请填写业务编码", "edit": True, "display": True, "disableManualEdit": False,
            "titleHidden": False, "readOnlyDisplay": True, "titleAlign": "right", "titlePosition": "top",
            "size": "large", "isUnique": True, "uniqueMessage": "该业务编码已存在，请更换",
            "formatValidation": {"format": "letter_num", "message": "请输入字母和数字组成的业务编码"},
        }
        expected = {**values, "defaultValue": {"mode": "custom", "value": "Test2026"}}
        context = self.context("Input", textMaxLength=200, otherConfiguration={"keep": True})

        def response(kwargs):
            work = kwargs["input_data"]["component_work"]
            self.assertEqual(work["node_id"], "existing")
            self.assertEqual(next(entry["value"] for entry in work["confirmed"]
                                  if entry["property"] == "defaultValue"), expected["defaultValue"])
            return {"plan_items": [{"capability": "form.property.change", "slots": {
                "node_id": "existing", "property": prop, "operation": "set", "value": expected[prop]}}
                for prop in work["properties"]]}

        run = self.runner(plan(item("property_changes", "原字段", "Input", "existing", values,
            confirmed=[{"property": prop, "value": value} for prop, value in values.items()])),
            [response] * 8, context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposed = result["output"]["form_proposal"]
        self.assertEqual(proposed["status"], "ready", proposed)
        self.assertEqual({action["payload"]["nodeId"] for action in proposed["actions"]}, {"existing"})
        self.assertEqual({action["payload"]["property"]: action["payload"]["value"]
                          for action in proposed["actions"]}, expected)
        self.assertEqual(run.step.context, context)
        self.assertEqual(len(run.delivered), 1)

    async def test_modeled_content_normalizes_in_model_and_direct_paths_without_casting(self):
        cases = (("Input", "Test2026"), ("Input.TextArea", "第一行\n第二行"), ("Input", ""),
                 ("Input", "undefined"), ("Input", "systemDate"), ("NumberPicker", 0), ("NumberPicker", -1.25), ("DatePicker", "2026-12-24"),
                 ("TimePicker", "15:20:00"), ("RangePicker", ["2026-12-24", "2026-12-25"]))
        for component, content in cases:
            for direct in (False, True):
                for generated in (content, {"mode": "custom", "value": content}):
                    with self.subTest(component=component, content=content, direct=direct, generated=generated):
                        result, run = await self.run_default(component, content, generated, direct=direct)
                        self.ready_default(result, run, {"mode": "custom", "value": content})
                        self.assertEqual(len(run.calls), 1 if direct else 2)

    async def test_explicit_modes_stay_modes_and_system_defaults_do_not_read_clock(self):
        cases = (("Input", "undefined"), ("NumberPicker", "undefined"),
                 ("DatePicker", "systemDate"), ("RangePicker", "systemDate"),
                 ("TimePicker", "systemTime"))
        for component, mode in cases:
            with self.subTest(component=component, mode=mode):
                expected = {"mode": mode}
                result, run = await self.run_default(component, expected, expected, direct=True)
                self.ready_default(result, run, expected)

    async def test_direct_defaults_do_not_acquire_mode_wrappers(self):
        cases = (("Switch", False), ("Rating", 0), ("CustomProgress", 0),
                 ("RichText", "<p>业务编码</p>"), ("SelectMulti", []), ("CheckboxGroup", []),
                 ("RepeatCycle", {"type": "none"}), ("CustomDatasourceCascader", {"value": []}))
        for component, value in cases:
            with self.subTest(component=component):
                context = saved_dropdown_context(component) if component in ("SelectMulti", "CheckboxGroup") else None
                result, run = await self.run_default(component, value, value, direct=True, context=context)
                self.ready_default(result, run, value)

    async def test_choice_defaults_keep_real_zero_and_leading_zero_values(self):
        for component in ("SelectSingle", "Radio.Group", "SelectMulti", "CheckboxGroup"):
            for value in ("0", "02"):
                with self.subTest(component=component, value=value):
                    context = saved_dropdown_context(component)
                    options = context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"]
                    options[1].update(label="待办理", value=value)
                    expected = [value] if component in ("SelectMulti", "CheckboxGroup") else value
                    planned = ["待办理"] if isinstance(expected, list) else "待办理"
                    result, run = await self.run_default(component, planned, expected, context=context)
                    self.ready_default(result, run, expected)

    async def test_default_changes_cannot_rewrite_frozen_content_or_mode(self):
        for component, planned, generated in (
            ("Input", "Test2026", {"mode": "custom", "value": "Other2026"}),
            ("NumberPicker", 0, {"mode": "custom", "value": 1}),
            ("NumberPicker", {"mode": "custom", "value": False}, {"mode": "custom", "value": 0}),
            ("DatePicker", {"mode": "systemDate"}, {"mode": "custom", "value": "2026-12-24"}),
            ("Input", "", {"mode": "undefined"}),
        ):
            with self.subTest(component=component, planned=planned):
                result, run = await self.run_default(component, planned, generated)
                self.assertEqual(result["status"], "failed", result)
                self.assertIn("冻结", result["summary"])
                self.assertFalse(run.delivered)

    async def test_illegal_types_modes_and_deferred_defaults_remain_rejected(self):
        cases = (("NumberPicker", True), ("NumberPicker", "0"), ("Input", None),
                 ("NumberPicker", {"mode": "custom", "value": False}), ("Input", {"mode": "custom", "value": 0}),
                 ("Input", {"mode": "undefined", "value": "x"}), ("DatePicker", {"mode": "systemDate", "value": "2026-12-24"}),
                 ("Input", {"mode": "custom"}), ("Input", {"mode": "custom", "value": "x", "extra": True}),
                 ("DatePicker", {"mode": "systemTime"}), ("TimePicker", {"mode": "systemDate"}),
                 ("RangePicker", ["2026-12-24"]), ("DatePicker", "2026-02-30"),
                 ("Input", {"mode": "formula", "value": "x"}), ("Switch", {"mode": "custom", "value": False}),
                 ("Rating", "0"), ("RichText", '<script>alert(1)</script>'),
                 ("PersonSelect", []), ("DepartmentSelect", []), ("CorrespondenceUnit", []),
                 ("Upload", ["guessed-file"]), ("AssociateForm", ["guessed-record"]))
        for component, value in cases:
            with self.subTest(component=component, value=value):
                result, run = await self.run_default(component, value, value, direct=True)
                if result["status"] == "completed":
                    self.assertNotEqual(result["output"]["form_proposal"]["status"], "ready", result)
                    self.assertNotIn("actions", result["output"]["form_proposal"])
                else:
                    self.assertFalse(run.delivered)

    async def test_clear_and_reset_keep_component_specific_operations(self):
        for component, props in (("Input", {"defaultValueConfig": "custom", "defaultValue": "旧内容"}),
                                 ("CascaderSelect", {"defaultValue": [["p", "c"]], "multiple": True,
                                     "options": {"dataSource": [{"label": "省", "value": "p", "children": [
                                         {"label": "市", "value": "c"}]}]}})):
            for operation in ("clear", "reset"):
                with self.subTest(component=component, operation=operation):
                    context = self.context(component, **props)
                    run = self.runner(plan(item("property_changes", "原字段", component, "existing", ["defaultValue"])),
                        [fragment("form.property.change", node_id="existing", property="defaultValue", operation=operation)],
                        context=context)
                    result = await self.finish(run)
                    self.assertEqual(result["status"], "completed", result)
                    proposed = result["output"]["form_proposal"]
                    self.assertEqual(proposed["status"], "ready", proposed)
                    action = proposed["actions"][0]
                    self.assertEqual(action["payload"]["operation"], operation)
                    self.assertNotIn("value", action["payload"])
                    self.assertEqual(run.step.context, context)
        for component, clear, reset in (("CascaderSelect", None, []), ("SelectSingle", "", ""),
                                        ("Radio.Group", None, None), ("SelectMulti", [], []), ("CheckboxGroup", [], []),
                                        ("Switch", False, False), ("RichText", "", ""),
                                        ("Input", {"mode": "undefined"}, {"mode": "undefined"}),
                                        ("NumberPicker", {"mode": "undefined"}, {"mode": "undefined"}),
                                        ("RangePicker", {"mode": "undefined"}, {"mode": "undefined"})):
            with self.subTest(component=component):
                rules = components.get_component_rules(component)
                node = {"componentName": component, "props": {}}
                for operation, value in (("clear", clear), ("reset", reset)):
                    expected = {"exists": False} if component == "Radio.Group" else {"exists": True, "value": value}
                    self.assertEqual(rules.after(node, "defaultValue", operation, {}, {}), expected)
        context = self.context("Switch", defaultValue=True)
        run = self.runner(plan(item("property_changes", "原字段", "Switch", "existing", ["defaultValue"])),
            [fragment("form.property.change", node_id="existing", property="defaultValue", operation="clear")],
            context=context)
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
        self.assertNotIn("actions", result["output"]["form_proposal"])

    async def test_normalization_does_not_bypass_node_lock_or_final_constraints(self):
        for case in ("locked", "readonly", "length", "range", "mobile", "grid", "unauthorized", "operation"):
            with self.subTest(case=case):
                component = "NumberPicker" if case == "range" else "Input"
                context = self.context(component)
                if case == "locked":
                    context["nodePolicies"]["existing"]["lockedProperties"] = ["defaultValue"]
                if case == "readonly":
                    context["nodePolicies"]["existing"]["canModify"] = False
                if case == "length":
                    context["currentSchema"]["fields"][0]["props"].update(showLimitHint=True, textMaxLength=1)
                if case == "range":
                    context["currentSchema"]["fields"][0]["props"].update(minEnable=True, min=10)
                if case in ("unauthorized", "operation"):
                    grant = None if case == "unauthorized" else {"operations": ["reset"]}
                    restrict(context, {"components": {"Input": {"properties": {"defaultValue": grant}}}})
                if case in ("mobile", "grid"):
                    context["canvas"]["deviceMode" if case == "mobile" else "layoutMode"] = case
                value = 0 if case == "range" else "Test2026"
                result, _ = await self.run_default(component, value, value, direct=True, context=context)
                if result["status"] == "completed":
                    self.assertNotIn("actions", result["output"]["form_proposal"])
                else:
                    self.assertEqual(result["status"], "failed", result)

    async def test_answer_interpretation_replay_normalizes_before_frozen_operation_comparison(self):
        class Waiting(Exception):
            pass

        context = self.context("Input")
        partial = {"plan_items": [
            {"capability": "proposal.needs_clarification", "slots": {
                "summary": "需补充用途", "question": "这个业务编码用于哪种登记？", "clarification_kind": "other"}},
            {"capability": "form.property.change", "slots": {"node_id": "existing", "property": "defaultValue",
                "operation": "set", "value": "Test2026"}},
        ]}
        run = self.runner(plan(item("property_changes", "原字段", "Input", "existing", ["defaultValue"],
            confirmed=[{"property": "defaultValue", "value": "Test2026"}])),
            [partial, fragment("form.property.change", node_id="existing", property="defaultValue",
                operation="set", value={"mode": "custom", "value": "Test2026"})], context=context)
        await self.run_step(run, run.keys[0])
        run.step.clarification.request.side_effect = Waiting()
        with self.assertRaises(Waiting):
            await self.run_step(run, run.keys[1])
        prompt = deepcopy(run.step.clarification.request.await_args.kwargs)
        calls = len(run.calls)
        run.step.resume_metadata = {"clarification_key": prompt["key"]}
        with self.assertRaises(Waiting):
            await self.run_step(run, run.keys[1])
        self.assertEqual(run.step.clarification.request.await_args.kwargs, prompt)
        self.assertEqual(len(run.calls), calls)
        run.step.clarification.request.side_effect = [{"kind": "text", "text": "用于业务登记"}]
        for key in run.keys[1:]:
            result = await self.run_step(run, key)
            self.assertEqual(result["status"], "completed", result)
        self.ready_default(result, run, {"mode": "custom", "value": "Test2026"}, clarified=True)
        self.assertIn("clarification_answer", run.calls[-1]["input_data"])
        for call in run.calls:
            self.assertIn("rawContentSchema", "".join(call["prompt_rules"]))
        self.assertEqual(len(run.calls), calls + 1)
        self.assertEqual(run.step.context, context)

    async def test_creation_normalization_preserves_independent_create_grant(self):
        for direct, granted in ((False, True), (True, True), (True, False)):
            with self.subTest(direct=direct, granted=granted):
                context = host()
                if not granted:
                    restrict(context, {"components": {"Input": {"create": {"properties": {"defaultValue": None}}}}})
                current = item(label="业务编码", properties=["defaultValue"],
                    confirmed=[{"property": "defaultValue", "value": "Test2026"}], configuration_complete=direct)
                run = self.runner(plan(current), [creation("业务编码", properties={"defaultValue": "Test2026"})],
                    context=context)
                result = await self.finish(run)
                if granted:
                    self.assertEqual(result["status"], "completed", result)
                    proposed = result["output"]["form_proposal"]
                    self.assertEqual(proposed["status"], "ready", proposed)
                    props = proposed["actions"][0]["payload"]["props"]
                    self.assertEqual(props["defaultValue"], {"mode": "custom", "value": "Test2026"})
                    self.assertNotIn("defaultValueConfig", props)
                    self.assertEqual(len(run.calls), 1 if direct else 2)
                elif result["status"] == "completed":
                    self.assertNotIn("actions", result["output"]["form_proposal"])
                else:
                    self.assertFalse(run.delivered)
                self.assertEqual(run.step.context, context)

    async def test_conversion_uses_target_default_rule_without_changing_source_binding_rules(self):
        from test_conversion_guidance import conversion_context
        for persisted in (False, True):
            with self.subTest(persisted=persisted):
                context = conversion_context("Input")
                if persisted:
                    context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-field"
                current = item("form_actions", "申请说明", "Input", "existing", ["rows", "defaultValue"],
                    capability="form.convert_component", target_component_name="Input.TextArea",
                    confirmed=[{"property": "rows", "value": 3}, {"property": "defaultValue", "value": "第一行\n第二行"}])
                run = self.runner(plan(current), [fragment("form.convert_component", payload={
                    "nodeId": "existing", "componentName": "Input.TextArea",
                    "props": {"rows": 3, "defaultValue": "第一行\n第二行"}})], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                proposed = result["output"]["form_proposal"]
                if persisted:
                    self.assertEqual(proposed["status"], "unsupported", proposed)
                    self.assertNotIn("actions", proposed)
                else:
                    self.assertEqual(proposed["status"], "ready", proposed)
                    payload = proposed["actions"][0]["payload"]
                    self.assertEqual(payload["nodeId"], "existing")
                    self.assertEqual(payload["componentName"], "Input.TextArea")
                    self.assertEqual(payload["props"]["defaultValue"], {"mode": "custom", "value": "第一行\n第二行"})
                self.assertEqual(run.step.context, context)

    def test_requirement_normalization_is_detached_idempotent_and_not_an_execution_bypass(self):
        for component, raw in (("Input", ""), ("NumberPicker", 0),
                               ("RangePicker", ["2026-12-24", "2026-12-25"])):
            with self.subTest(component=component):
                rules = components.get_component_rules(component)
                original = deepcopy(raw)
                normalized = rules.normalize_requirement_value("defaultValue", raw)
                self.assertEqual(normalized, {"mode": "custom", "value": original})
                again = rules.normalize_requirement_value("defaultValue", normalized)
                self.assertEqual(again, normalized)
                again["mode"] = "undefined"
                self.assertEqual(normalized["mode"], "custom")
                self.assertEqual(raw, original)
                ir = {"plan_items": [
                    {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "summary": "修改默认值"}},
                    {"capability": "form.property.change", "slots": {"node_id": "existing", "property": "defaultValue",
                        "operation": "set", "value": raw}},
                ]}
                proposed = proposal.compile_form_proposal(ir, self.context(component))["output"]["form_proposal"]
                self.assertNotIn("actions", proposed)
        rules = components.get_component_rules("Input")
        invalid = {"mode": "custom", "value": "x", "extra": True}
        self.assertEqual(rules.normalize_requirement_value("defaultValue", invalid), invalid)
        button = components.get_component_rules("CustomButton")
        self.assertIsNone(button.default_content_schema())
        self.assertEqual(button.normalize_requirement_value("defaultValue", "x"), "x")

    def test_planner_receives_component_default_contract_without_whole_property_catalog(self):
        index = model.requirement_context(proposal.normalize_host_context(host()))
        entry = next(entry for entry in index["components"] if entry["componentName"] == "Input")
        default = entry["defaultValueRule"]
        self.assertEqual(default["rawContentSchema"], {"type": "string"})
        self.assertEqual(default["operations"], ["set", "clear", "reset"])
        self.assertIn("valueSchema", default)
        self.assertNotIn("properties", entry)
        for component in ("Switch", "SelectSingle", "RichText", "RepeatCycle"):
            with self.subTest(component=component):
                current = next(entry for entry in model.requirement_context(self.context(component))["components"]
                               if entry["componentName"] == component)
                self.assertNotIn("rawContentSchema", current["defaultValueRule"])
        for grant in (None, {"operations": ["reset"]}):
            with self.subTest(grant=grant):
                context = restrict(host(), {"components": {"Input": {"properties": {"defaultValue": grant}}}})
                current = next(entry for entry in model.requirement_context(context)["components"]
                               if entry["componentName"] == "Input")
                default = current["defaultValueRule"]
                if grant is None:
                    self.assertFalse(default["supported"])
                    self.assertNotIn("valueSchema", default)
                else:
                    self.assertEqual(default["operations"], ["reset"])


if __name__ == "__main__":
    unittest.main()
