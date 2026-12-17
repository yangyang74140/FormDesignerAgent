"""Exercise demand-scoped property generation through the production handlers."""
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_compact_context as fixtures
from test_capability_profile import host, policy, property_ir, change, restrict, saved_dropdown_context


def encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


class PropertyGenerationRequestTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.RealDemandPipelineTests.setUpClass.__func__(cls)

    def batch(self):
        context = host()
        context["currentSchema"]["fields"][0].update(componentName="AssociateProcess", props={
            "name": "existing_process", "label": "测试关联流程", "multiple": True,
            "associateProcess": {"processDefId": "fixture-process"},
        })
        context["nodePolicies"]["existing"] = policy("AssociateProcess")
        values = {
            "label": "采购审批关联流程", "enableCustomTitle": True, "customTitle": "请选择采购审批流程",
            "description": "关联采购审批流程", "descriptionDisplay": "text",
            "required": True, "requiredMessage": "请选择关联流程", "edit": True, "display": True,
            "disableManualEdit": False, "titleHidden": False, "readOnlyDisplay": True,
            "titleAlign": "right", "titlePosition": "left", "size": "large",
            "multiple": True, "multipleContentDisplay": "wrap", "enableCreate": False,
            "enableDataHyperlink": True, "enableDefaultValue": False, "defaultValue": [],
            "displayColumnConfig": {"columns": [
                {"fieldId": key, "tableName": "", "tableType": ""}
                for key in ("flowName", "flowTitle", "startTime")
            ]},
            "sortConfig": [{"fieldId": "startTime", "sortOrder": 0, "sortOrderBy": "DESC"}],
        }
        scope = {"components": ["AssociateProcess"], "properties": [
            {"component_name": "AssociateProcess", "property": key} for key in values],
            "node_ids": ["existing"], "proposal_kinds": ["property_changes"]}
        return context, scope, property_ir(*(change(key, value) for key, value in values.items()))

    async def run_batch(self, context, scope, ir, inspect_request=None):
        calls = []

        async def generate(**kwargs):
            calls.append(kwargs)
            if kwargs["output_type"] == "internal":
                schema = kwargs["allowed_capabilities"][0]["slots_schema"]["properties"]
                self.assertIn("proposal_kinds", schema)
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            if inspect_request:
                inspect_request(kwargs)
            return kwargs["compiler"](ir, None)

        step = SimpleNamespace(inputs="请一次性修改测试关联流程的全部23项配置，保持同一目标，暂不保存。",
                               context=context, native_capability=SimpleNamespace(generate=generate))
        step.inputs = (await self.agent.analyze_form_requirement(step))["output"]
        result = await self.agent.prepare_form_requirement(step)
        self.assertEqual([call["output_type"] for call in calls], ["internal", "json"])
        return result, calls[-1]

    async def test_compiler_condition_clarification_keeps_its_reason_without_field_repair(self):
        for classified in (False, True):
            with self.subTest(classified=classified):
                context, scope, ir = self.batch()
                if not classified:
                    scope.pop("proposal_kinds")
                context["currentSchema"]["fields"][0]["props"].pop("associateProcess")
                original = deepcopy(context)
                result, _ = await self.run_batch(context, scope, ir)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["proposal"]
                self.assertEqual(proposal["status"], "needs_clarification", proposal)
                self.assertEqual(proposal["clarificationKind"], "property")
                self.assertEqual(proposal["diagnostics"][0]["code"], "PROPERTY_CONDITION_UNMET")
                self.assertIn("已有真实关联流程来源", proposal["question"])
                self.assertNotIn("actions", proposal)
                self.assertNotIn("fieldGuidance", proposal)
                self.assertFalse(any(record.get("reason") == "field_guidance_structure_missing"
                                     for record in result["diagnostics"]))
                self.assertEqual(context, original)
                request = AsyncMock(return_value={"kind": "cancelled"})
                waiting = SimpleNamespace(inputs=result["output"], context=context,
                                          clarification=SimpleNamespace(request=request))
                cancelled = await self.agent.collect_guidance(waiting)
                self.assertEqual(request.await_args.kwargs["question"], proposal["question"])
                self.assertEqual(request.await_args.kwargs["key"], "form_requirement")
                self.assertEqual(cancelled["output"]["proposal"]["status"], "no_change")
                self.assertNotIn("actions", cancelled["output"]["proposal"])

    async def test_compiler_target_ambiguity_asks_about_existing_components_without_repair(self):
        context, scope, _ = self.batch()
        duplicate = deepcopy(context["currentSchema"]["fields"][0])
        duplicate["id"] = "other"
        duplicate["props"]["name"] = "other_process"
        context["currentSchema"]["fields"].append(duplicate)
        context["nodePolicies"]["other"] = policy("AssociateProcess")
        scope["node_ids"].append("other")
        scope.pop("proposal_kinds")
        ir = property_ir(change("label", "新标题"))
        ir["plan_items"][1]["slots"].pop("node_id")
        ir["plan_items"][1]["slots"]["node_label"] = "测试关联流程"
        original = deepcopy(context)
        result, _ = await self.run_batch(context, scope, ir)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "needs_clarification")
        self.assertEqual(proposal["clarificationKind"], "target")
        self.assertEqual(proposal["diagnostics"][0]["code"], "TARGET_REQUIRED")
        self.assertNotIn("actions", proposal)
        self.assertEqual(context, original)

    async def test_all_23_changes_fit_a_scoped_request_without_dropping_validation(self):
        context, scope, ir = self.batch()
        original = deepcopy(context)
        result, request = await self.run_batch(context, scope, ir)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 23)
        self.assertEqual({action["payload"]["property"] for action in proposal["actions"]},
                         {item["property"] for item in scope["properties"]})
        self.assertEqual({action["payload"]["nodeId"] for action in proposal["actions"]}, {"existing"})
        self.assertTrue(all("before" in action["preconditions"] for action in proposal["actions"]))
        actions = {action["payload"]["property"]: action for action in proposal["actions"]}
        self.assertIn(actions["enableCustomTitle"]["actionId"], actions["customTitle"]["dependsOn"])
        self.assertLess(encoded_size({key: value for key, value in request.items() if key != "compiler"}), 42000)
        self.assertLess(encoded_size(request["prompt_rules"]), 10000)
        self.assertEqual({item["capability"] for item in request["allowed_capabilities"]}, {
            "proposal.begin", "proposal.needs_clarification", "proposal.unsupported", "proposal.no_change",
            "form.property.change",
        })
        self.assertNotIn("component_reference", request["input_data"])
        self.assertNotIn("fieldClarificationComponents", request["input_data"]["host_context"])
        self.assertNotIn("create", request["input_data"]["host_context"]["capabilities"]["components"]["AssociateProcess"])
        self.assertEqual(context, original)
        started = next(record for record in result["diagnostics"]
                       if record.get("stage") == "native_generate" and record.get("phase") == "started")
        self.assertEqual(started["generationProfile"], "existing_properties")
        self.assertEqual(started["requestBytes"], encoded_size({
            key: value for key, value in request.items() if key != "compiler"}))

    async def test_mixed_and_unclassified_scopes_keep_the_general_path(self):
        for kinds in (None, ["form_fields", "property_changes"]):
            with self.subTest(kinds=kinds):
                context, scope, ir = self.batch()
                if kinds is None:
                    scope.pop("proposal_kinds")
                else:
                    scope["proposal_kinds"] = kinds
                result, request = await self.run_batch(context, scope, ir)
                self.assertEqual(result["output"]["proposal"]["status"], "ready", result)
                self.assertIn("form.field.define", {item["capability"] for item in request["allowed_capabilities"]})
                self.assertIn("component_reference", request["input_data"])

    async def test_other_operations_cannot_escape_the_property_request_scope(self):
        context, scope, ir = self.batch()
        wrong = deepcopy(ir)
        wrong["plan_items"].append({"capability": "form.remove_component", "slots": {
            "payload": {"nodeId": "existing"}}})

        def inspect_request(request):
            result = request["compiler"](wrong, None)
            self.assertEqual(result["status"], "failed", result)
            self.assertEqual(result["error_code"], "form_requirement_scope_mismatch")
            self.assertTrue(result["abort_run"])

        result, _ = await self.run_batch(context, scope, ir, inspect_request)
        self.assertEqual(len(result["output"]["proposal"]["actions"]), 23)

    async def test_mixed_creation_and_properties_preserve_both_operations(self):
        context, scope, ir = self.batch()
        scope["proposal_kinds"] = ["form_fields", "property_changes"]
        scope["components"].append("Input")
        ir["plan_items"][0]["slots"].update(result_kind="form_changes", mode="append")
        ir["plan_items"].append({"capability": "form.field.define", "slots": {
            "client_ref": "contact", "component_name": "Input", "name": "contact", "label": "联系人"}})
        result, request = await self.run_batch(context, scope, ir)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 24)
        self.assertEqual(proposal["actions"][-1]["action"], "form.add_component")
        self.assertIn("form.field.define", {item["capability"] for item in request["allowed_capabilities"]})

    async def test_saved_choice_batch_preserves_option_ids_values_and_dependencies(self):
        context = saved_dropdown_context("SelectMulti")
        original = deepcopy(context)
        scope = {"components": ["SelectMulti"], "properties": [
            {"component_name": "SelectMulti", "property": prop}
            for prop in ("options", "enableColor", "defaultValue")],
            "node_ids": ["existing"], "proposal_kinds": ["property_changes"]}
        ir = property_ir(
            change("options", [{"primaryKey": "pk-a", "label": "办公用品", "color": "#1677FF"},
                               {"primaryKey": "pk-b", "label": "电子设备", "color": "#52C41A"}]),
            change("enableColor", True), change("defaultValue", ["1", "2"]))
        result, request = await self.run_batch(context, scope, ir)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        actions = {action["payload"]["property"]: action for action in proposal["actions"]}
        self.assertIn(actions["options"]["actionId"], actions["enableColor"]["dependsOn"])
        self.assertIn(actions["options"]["actionId"], actions["defaultValue"]["dependsOn"])
        self.assertEqual(actions["defaultValue"]["payload"]["value"], ["1", "2"])
        prompts = " ".join(request["prompt_rules"])
        for rule in ("option-patches.v1", "option-patches.v2", "ASCII数字字符串", "已入库"):
            self.assertIn(rule, prompts)
        self.assertEqual(context, original)

    def test_component_group_uses_fragment_rules_without_reclassifying_the_complete_request(self):
        from importlib import import_module
        request_builder = import_module(self.agent.__package__ + ".form_generation.property_generation")
        context, scope, _ = self.batch()
        for component_group in (False, True):
            with self.subTest(component_group=component_group):
                request = request_builder.property_generation_request(context, scope,
                    "移动字段并修改标题", self.agent.FORM_DOMAIN_RULE, component_group=component_group)
                prompts = " ".join(request["prompt_rules"])
                names = {entry["capability"] for entry in request["allowed_capabilities"]}
                self.assertEqual("proposal.begin" in names, not component_group)
                self.assertEqual("若原需求还含新增、删除、移动" in prompts, not component_group)
                self.assertEqual("完整变更使用proposal.begin" in prompts, not component_group)
                if component_group:
                    self.assertIn("component_work.requirements", prompts)
                    self.assertIn("independently_unsupported", prompts)
                    self.assertNotIn("必须且只能有一个proposal.*状态项目", prompts)
                    self.assertFalse(any(entry["capability"] == "proposal.begin"
                                         for example in request["examples"]
                                         for entry in example["output"]["plan_items"]))
                self.assertNotIn("form.move_component", names)
                self.assertNotIn("form.remove_component", names)

    def test_blank_form_and_form_config_do_not_use_the_existing_property_shortcut(self):
        from importlib import import_module
        request_builder = import_module(self.agent.__package__ + ".form_generation.property_generation")
        context, scope, _ = self.batch()
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        self.assertIsNone(request_builder.property_generation_request(context, scope, "", self.agent.FORM_DOMAIN_RULE))
        context, scope, _ = self.batch()
        scope["form_properties"] = ["columns"]
        self.assertIsNone(request_builder.property_generation_request(context, scope, "", self.agent.FORM_DOMAIN_RULE))

    def test_invalid_classification_is_rejected_before_generation(self):
        context, scope, _ = self.batch()
        for kinds in ([], ["unknown"], ["property_changes", "property_changes"]):
            with self.subTest(kinds=kinds), self.assertRaises((self.agent.Rejected, ValueError)):
                self.agent.resolve_scope({**scope, "proposal_kinds": kinds}, context)

    async def test_explicit_locks_and_missing_grants_still_reject_the_whole_batch(self):
        for blocked in ("grant", "node_lock"):
            with self.subTest(blocked=blocked):
                context, scope, ir = self.batch()
                if blocked == "grant":
                    restrict(context, {"components": {"AssociateProcess": {"properties": {"label": None}}}})
                else:
                    context["nodePolicies"]["existing"]["lockedProperties"] = ["label"]
                original = deepcopy(context)
                result, _ = await self.run_batch(context, scope, ir)
                proposal = result["output"]["proposal"]
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)
                self.assertEqual(context, original)


if __name__ == "__main__":
    unittest.main()
