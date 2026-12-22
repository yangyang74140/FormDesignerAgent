"""Current property groups retain scoped metadata, dependencies and whole-batch validation."""
from copy import deepcopy
import importlib
import json

from compiler_package import load_compiler_module
from workflow_fixtures import WorkflowTestCase, creation, fragment, item, plan
from test_capability_profile import host, policy, property_ir, change, restrict, saved_dropdown_context


def encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


class PropertyGenerationRequestTests(WorkflowTestCase):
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


    async def run_properties(self, context, component, values, *, inspect_request=None):
        def response(request):
            if inspect_request:
                inspect_request(request)
            props = request["input_data"]["component_work"]["properties"]
            return {"plan_items": [change(prop, values[prop]) for prop in props if prop in values]}
        return await self.run_workflow(plan(item("property_changes", label=None, component=component,
            node="existing", properties=list(values))), [response] * (len(values) + 1), context=context)

    async def test_all_23_changes_keep_dependencies_and_per_group_request_budget(self):
        context, scope, ir = self.batch()
        before = deepcopy(context)
        values = {entry["slots"]["property"]: entry["slots"]["value"] for entry in ir["plan_items"][1:]}
        def inspect_request(request):
            menu = request["allowed_capabilities"]
            self.assertNotIn("proposal.begin", {entry["capability"] for entry in menu})
            self.assertNotIn("form.field.define", {entry["capability"] for entry in menu})
            self.assertNotIn("component_reference", request["input_data"])
            self.assertLess(encoded_size({key: value for key, value in request.items() if key != "compiler"}), 65000)
        result, run = await self.run_properties(context, "AssociateProcess", values, inspect_request=inspect_request)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        actions = {a["payload"]["property"]: a for a in proposal["actions"]}
        self.assertEqual(set(actions), set(values))
        self.assertEqual(len(actions), 23)
        self.assertIn(actions["enableCustomTitle"]["actionId"], actions["customTitle"]["dependsOn"])
        self.assertTrue(all("before" in action["preconditions"] for action in actions.values()))
        self.assertEqual(context, before)
        self.assertGreater(len(run.calls), 1)
        self.assertEqual(len(run.delivered), 1)

    async def test_saved_choice_batch_keeps_real_option_identity_and_dependencies(self):
        context = saved_dropdown_context("SelectMulti")
        before = deepcopy(context)
        values = {"options": [{"primaryKey": "pk-a", "label": "办公用品", "color": "#1677FF"},
                              {"primaryKey": "pk-b", "label": "电子设备", "color": "#52C41A"}],
                  "enableColor": True, "defaultValue": ["1", "2"]}
        result, run = await self.run_properties(context, "SelectMulti", values)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        actions = {a["payload"]["property"]: a for a in proposal["actions"]}
        self.assertIn(actions["options"]["actionId"], actions["enableColor"]["dependsOn"])
        self.assertIn(actions["options"]["actionId"], actions["defaultValue"]["dependsOn"])
        self.assertEqual(actions["defaultValue"]["payload"]["value"], ["1", "2"])
        self.assertEqual(context, before)
        prompts = " ".join(run.calls[1]["prompt_rules"])
        for term in ("option-patches.v1", "option-patches.v2", "ASCII数字字符串", "已入库"):
            self.assertIn(term, prompts)

    async def test_missing_grant_and_explicit_lock_reject_without_partial_actions(self):
        for blocked in ("grant", "lock"):
            with self.subTest(blocked=blocked):
                context = host()
                if blocked == "grant":
                    restrict(context, {"components": {"Input": {"properties": {"label": None}}}})
                else:
                    context["nodePolicies"]["existing"]["lockedProperties"] = ["label"]
                result, _ = await self.run_properties(context, "Input", {"label": "新标题", "description": "保留说明"})
                self.assertNotIn("actions", result.get("output", {}).get("form_proposal", {}))
                self.assertNotEqual(result.get("output", {}).get("form_proposal", {}).get("status"), "ready")

    async def test_mixed_creation_and_property_operations_remain_in_one_proposal(self):
        result, _ = await self.run_workflow(plan(item("property_changes", label=None, node="existing", properties=["label"]),
            item(label="联系人")), [fragment("form.property.change", node_id="existing", operation="set", property="label", value="新标题"),
            creation("联系人", required=False)])
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual([a["action"] for a in result["output"]["form_proposal"]["actions"]],
                         ["form.apply_property_change", "form.add_component"])

    async def test_component_metadata_families_reach_real_group_request(self):
        cases = [
            ("ProjectId", "isAuditGroup", True), ("Upload", "buttonText", "上传合同"),
            ("CustomButton", "label", "确认提交"), ("DatePicker", "disabledDays", {"enabled": True, "days": ["1", "2", "3", "4", "5"]}),
            ("RangePicker", "description", "请选择起止日期"), ("ImageUpload", "label", "现场照片"),
            ("PersonSelect", "multiple", True), ("DepartmentSelect", "multiple", True),
            ("RichText", "label", "申请详情"), ("CustomText", "content", "填写说明"),
            ("Rating", "label", "总体满意度"), ("Switch", "label", "是否同意"),
            ("TimePicker", "format", "HH:mm"), ("CustomProgress", "label", "办理进度"),
        ]
        components = load_compiler_module("components")
        for component, prop, value in cases:
            with self.subTest(component=component, property=prop):
                context = host()
                node = context["currentSchema"]["fields"][0]
                node["componentName"] = component
                node["props"] = {"label": "测试组件", "name": "existing"}
                context["nodePolicies"]["existing"] = policy(component)
                label = components.get_component_rules(component).property_metadata(prop)["label"]
                def inspect_request(request):
                    rules = request["input_data"]["host_context"]["capabilities"]["components"][component]["properties"]
                    self.assertEqual(rules[prop]["label"], label)
                    self.assertNotIn("form.field.define", {entry["capability"] for entry in request["allowed_capabilities"]})
                result, run = await self.run_properties(context, component, {prop: value}, inspect_request=inspect_request)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["actions"][0]["payload"]["value"], value)
                run.step.clarification.request.assert_not_awaited()

    async def test_radio_panel_batch_preserves_patch_identity_and_all_dependency_groups(self):
        context = saved_dropdown_context("Radio.Group")
        values = {
            "label": "审批类型", "enableCustomTitle": True, "customTitle": "请选择审批类型",
            "description": "请选择一项审批类型", "descriptionDisplay": "text", "required": True,
            "requiredMessage": "请选择审批类型", "edit": True, "display": True,
            "disableManualEdit": False, "titleHidden": False, "readOnlyDisplay": True,
            "titleAlign": "right", "titlePosition": "left", "size": "large", "direction": "vertical",
            "options": [{"primaryKey": "pk-a", "label": "普通审批", "color": "#1677FF"},
                        {"primaryKey": "pk-b", "label": "加急审批", "color": "#52C41A"}],
            "defaultValue": "2", "enableColor": True,
        }
        before = deepcopy(context)
        result, _ = await self.run_properties(context, "Radio.Group", values)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        actions = {action["payload"]["property"]: action for action in proposal["actions"]}
        self.assertEqual(set(actions), set(values))
        for child, parent in (("customTitle", "enableCustomTitle"), ("requiredMessage", "required"),
                              ("defaultValue", "options"), ("enableColor", "options")):
            self.assertIn(actions[parent]["actionId"], actions[child]["dependsOn"])
        self.assertEqual(actions["options"]["payload"]["value"], values["options"])
        self.assertEqual(actions["options"]["preconditions"]["before"]["value"], before["currentSchema"]["fields"][0]["props"]["options"])
        candidate = deepcopy(context["currentSchema"]["fields"][0])
        rules = load_compiler_module("components").get_component_rules("Radio.Group")
        for action in proposal["actions"]:
            payload = action["payload"]
            rules.simulate(candidate, payload["property"], {"exists": True, "value": payload["value"]})
        options = candidate["props"]["options"]
        self.assertEqual([option["primaryKey"] for option in options["dataSource"]], ["pk-a", "pk-b"])
        self.assertEqual([option["value"] for option in options["dataSource"]], ["1", "2"])
        self.assertEqual([option["activeKey"] for option in options["dataSource"]], [False, True])
        self.assertEqual(options["unknown"], {"keep": True})
        self.assertEqual(options["dataSource"][0]["unknown"], {"keep": True})
        self.assertEqual(options["nextValueSeed"], 9)
        self.assertEqual(context, before)

    def test_group_rules_do_not_reintroduce_old_request_builder(self):
        module = load_compiler_module("property_generation")
        scope = {"properties": [{"property": "numericRange"}]}
        rules = module.property_group_rules(scope, "仅处理表单。")
        self.assertIsInstance(rules, list)
        self.assertIn("component_work.requirements", " ".join(rules))
        self.assertIn("independently_unsupported", " ".join(rules))
        self.assertIn("numericRange", " ".join(rules))
        self.assertFalse(hasattr(module, "property_generation_request"))
